"""Content / NLP analysis — sentiment, keyword extraction, topic clustering.

Tokenization:
  1. Try fugashi (UniDic) for proper Japanese morphological analysis
  2. Fall back to a naive regex bigram tokenizer for JP if fugashi unavailable
  3. English words are split on word boundaries

Sentiment: VADER (English-tuned but works loosely on Japanese) → oseti / LLM
recommended for production-grade Japanese sentiment.
"""
from __future__ import annotations

import re
from collections import Counter

import numpy as np
import pandas as pd

from common.assumption_checker import check_assumptions
from common.chart_helpers import bar_chart, histogram_chart, pie_chart
from common.plain_language import get_glossary_subset, make_assumption_caveat
from common.schema import AnalysisResult, KPI, PlainExplanation, Recommendation, Table


# Try to load fugashi once at import time; fall back to naive tokenizer if missing.
_FUGASHI_TAGGER = None
try:
    import fugashi  # type: ignore
    _FUGASHI_TAGGER = fugashi.Tagger()
except ImportError:
    _FUGASHI_TAGGER = None
except Exception:
    _FUGASHI_TAGGER = None


# Useful POS for keyword/topic analysis (Japanese)
_KEEP_JP_POS = {"名詞", "動詞", "形容詞", "形容動詞"}


_JP_STOP = {
    "の", "に", "は", "を", "た", "が", "で", "て", "と", "し", "れ", "さ", "ある",
    "いる", "も", "する", "から", "な", "こと", "として", "い", "や", "もの", "など",
    "なる", "へ", "か", "だ", "これ", "それ", "あれ", "この", "その", "あの",
    "ます", "です", "ました", "でした", "ない", "なく", "なし", "ため", "よう", "また",
}
_EN_STOP = {
    "the", "a", "an", "and", "or", "but", "is", "are", "was", "were", "be",
    "been", "being", "have", "has", "had", "do", "does", "did", "will", "would",
    "could", "should", "may", "might", "must", "can", "this", "that", "these", "those",
    "i", "you", "he", "she", "it", "we", "they", "them", "their", "our", "your",
    "to", "of", "in", "on", "at", "for", "with", "as", "by", "from", "about",
    "if", "then", "than", "so", "not", "no", "yes",
}


def _tokenize(text: str) -> list[str]:
    """Tokenize JP/EN mixed text.

    Prefers fugashi (UniDic) for proper Japanese morphological analysis when
    available. Falls back to bigram extraction otherwise. English is always
    split on word boundaries.
    """
    if not isinstance(text, str):
        return []

    tokens: list[str] = []
    # English words (always)
    tokens += [w.lower() for w in re.findall(r"[a-zA-Z]{2,}", text)]

    if _FUGASHI_TAGGER is not None:
        # Proper Japanese morphological tokenization
        try:
            for word in _FUGASHI_TAGGER(text):
                pos = word.feature.pos1 if hasattr(word.feature, "pos1") else ""
                if pos in _KEEP_JP_POS and len(word.surface) >= 2:
                    tokens.append(word.surface)
        except Exception:
            pass
    else:
        # Fallback: bigrams from CJK runs
        jp_runs = re.findall(r"[぀-ゟ゠-ヿ一-鿿]+", text)
        for run in jp_runs:
            if len(run) >= 2:
                for i in range(len(run) - 1):
                    tokens.append(run[i:i + 2])
    return tokens


def _vader_sentiment(texts: list[str]) -> list[float]:
    try:
        from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
        analyzer = SentimentIntensityAnalyzer()
        return [float(analyzer.polarity_scores(t).get("compound", 0.0))
                if isinstance(t, str) else 0.0 for t in texts]
    except ImportError:
        # Fallback: super-simple lexicon-based scoring
        positive = {"good", "great", "excellent", "love", "best", "amazing", "wonderful",
                     "良い", "素晴らし", "最高", "嬉しい", "好き", "便利"}
        negative = {"bad", "poor", "terrible", "hate", "worst", "awful", "horrible",
                     "悪い", "ひどい", "最悪", "残念", "不満", "嫌"}
        scores = []
        for t in texts:
            if not isinstance(t, str):
                scores.append(0.0)
                continue
            tl = t.lower()
            pos = sum(1 for w in positive if w in tl)
            neg = sum(1 for w in negative if w in tl)
            total = pos + neg
            scores.append((pos - neg) / total if total else 0.0)
        return scores


def _extract_keywords(texts: list[str], top_n: int = 30) -> pd.DataFrame:
    counter: Counter = Counter()
    for t in texts:
        for tok in _tokenize(t):
            if len(tok) < 2:
                continue
            if tok in _JP_STOP or tok in _EN_STOP:
                continue
            counter[tok] += 1
    common = counter.most_common(top_n)
    return pd.DataFrame(common, columns=["キーワード", "出現数"])


def _topic_cluster(texts: list[str], n_topics: int = 5) -> pd.DataFrame:
    from sklearn.cluster import KMeans
    from sklearn.feature_extraction.text import TfidfVectorizer

    valid = [t for t in texts if isinstance(t, str) and t.strip()]
    if len(valid) < n_topics * 2:
        return pd.DataFrame()
    try:
        vectorizer = TfidfVectorizer(
            tokenizer=_tokenize, lowercase=False, max_features=500,
            token_pattern=None,
        )
        X = vectorizer.fit_transform(valid)
    except ValueError:
        return pd.DataFrame()
    if X.shape[1] == 0:
        return pd.DataFrame()
    km = KMeans(n_clusters=n_topics, random_state=42, n_init=10).fit(X)
    terms = vectorizer.get_feature_names_out()

    rows = []
    for i in range(n_topics):
        center = km.cluster_centers_[i]
        top_idx = center.argsort()[::-1][:8]
        top_terms = [terms[j] for j in top_idx if center[j] > 0]
        rows.append({"トピック": f"Topic {i + 1}",
                      "代表キーワード": ", ".join(top_terms[:6]),
                      "サイズ": int((km.labels_ == i).sum())})
    return pd.DataFrame(rows)


def run(df: pd.DataFrame, profile, params: dict) -> AnalysisResult:
    report = check_assumptions(df=df, profile=profile, analysis_type="content")
    text_col = profile.detected_keys.get("text_col")
    # If profile didn't pick a text col but there's a 'text' column (e.g. from .txt loader)
    if not text_col and "text" in df.columns:
        text_col = "text"
    if not text_col:
        # Last resort: pick the column with the longest avg string length
        candidates = [c for c in df.columns if df[c].dtype == "object"]
        if candidates:
            text_col = max(
                candidates,
                key=lambda c: df[c].dropna().astype(str).str.len().mean() or 0,
            )
    if not text_col:
        raise ValueError("content requires a text column. Pass a column with longer text strings.")
    texts = df[text_col].astype(str).tolist()
    n_texts = sum(1 for t in texts if isinstance(t, str) and t.strip())
    tokenizer_name = "fugashi (UniDic)" if _FUGASHI_TAGGER is not None else "naive bigram"

    sentiments = _vader_sentiment(texts)
    avg_sentiment = float(np.mean(sentiments)) if sentiments else 0.0
    pos_share = sum(1 for s in sentiments if s > 0.1) / len(sentiments) * 100 if sentiments else 0
    neg_share = sum(1 for s in sentiments if s < -0.1) / len(sentiments) * 100 if sentiments else 0

    keywords = _extract_keywords(texts)
    topics = _topic_cluster(texts)

    headline = KPI(
        name="平均感情スコア",
        value=f"{avg_sentiment:+.3f}",
        change=f"ポジ {pos_share:.0f}% / ネガ {neg_share:.0f}%",
        direction="up" if avg_sentiment > 0.1 else "down" if avg_sentiment < -0.1 else "neutral",
    )

    highlights = [
        f"テキスト総数 {n_texts:,} 件",
        f"感情分布: ポジティブ {pos_share:.1f}% / ネガティブ {neg_share:.1f}% / 中立 {100 - pos_share - neg_share:.1f}%",
        f"頻出キーワード TOP3: {', '.join(keywords['キーワード'].head(3).tolist()) if not keywords.empty else '抽出不可'}",
    ]

    recommendations = []
    if neg_share > 30:
        recommendations.append(Recommendation(
            title="ネガティブ意見の深掘り",
            rationale=f"ネガティブ比率 {neg_share:.1f}% は無視できない水準。代表的不満トピックの個別対応を",
            priority="high",
        ))
    if not topics.empty:
        recommendations.append(Recommendation(
            title="トピック別アクション設計",
            rationale=f"{len(topics)} トピックに自動分類。各トピックに対する個別の打ち手を策定",
            priority="medium",
        ))

    sentiment_dist = pd.DataFrame({
        "区分": ["ポジティブ (>0.1)", "中立 (-0.1〜0.1)", "ネガティブ (<-0.1)"],
        "件数": [
            sum(1 for s in sentiments if s > 0.1),
            sum(1 for s in sentiments if -0.1 <= s <= 0.1),
            sum(1 for s in sentiments if s < -0.1),
        ],
    })

    tables = [
        Table(name="感情分布", df=sentiment_dist,
              description="ポジ/中立/ネガの件数"),
        Table(name="頻出キーワード", df=keywords,
              description="ストップワード除去後の頻出トークン (TOP30)"),
    ]
    if not topics.empty:
        tables.append(Table(name="トピッククラスター", df=topics,
                             description="TF-IDF + K-means によるトピック自動抽出"))

    charts = [
        histogram_chart(
            name="感情スコア分布",
            values=sentiments,
            bins=20,
            description="VADER ベースの感情スコア分布",
            x_label="感情スコア",
        ),
        pie_chart(
            name="感情区分の割合",
            labels=sentiment_dist["区分"].tolist(),
            values=sentiment_dist["件数"].tolist(),
            description="ポジ/中立/ネガの構成比",
        ),
    ]
    if not keywords.empty:
        charts.append(bar_chart(
            name="頻出キーワード TOP15",
            x=keywords["キーワード"].head(15).tolist(),
            y=keywords["出現数"].head(15).tolist(),
            description="頻出キーワード",
            x_label="キーワード", y_label="出現数",
        ))

    plain = PlainExplanation(
        what_we_did=(
            f"テキストデータ {n_texts:,} 件を分析しました。"
            f"トークナイザは『{tokenizer_name}』を使用、"
            "感情分析でポジ/ネガを数値化し、頻出キーワードと『話題のかたまり』(トピック) を自動抽出しています。"
        ),
        what_we_found=(
            f"全体の感情スコアは {avg_sentiment:+.3f} "
            + ("(全体的にポジティブ)" if avg_sentiment > 0.1
               else "(全体的にネガティブ)" if avg_sentiment < -0.1
               else "(中立に近い)")
            + f"。ポジティブ {pos_share:.1f}% / ネガティブ {neg_share:.1f}%。"
            + (f"頻出語TOP3: {', '.join(keywords['キーワード'].head(3).tolist())}。"
                if not keywords.empty else "")
        ),
        what_to_do=(
            "ネガティブ比率が高ければ代表的な不満トピックを深掘りしてください (実テキストの確認が必要)。"
            "頻出キーワードは商品改善・コンテンツ企画のヒントになります。"
            "トピック別に対応施策 (FAQ追加・サポート強化・機能追加) を割り当てると効果的です。"
        ),
        caveats=make_assumption_caveat(report) + (
            " 感情分析の精度は使う辞書 / モデルに依存します。"
            "VADER は英語向けなので、日本語の細かいニュアンスは捉えきれません。"
            "重要な意思決定の前には、実テキストの代表サンプルを目視確認することを強く推奨。"
            + (" 現在のトークナイザは fugashi (UniDic) で日本語形態素解析が動いています。"
                if _FUGASHI_TAGGER is not None else
                " fugashi が未インストールのため bigram フォールバック中。"
                "`pip install fugashi unidic-lite` で精度が大幅に上がります。")
        ),
    )

    return AnalysisResult(
        analysis_type="content",
        summary={
            "headline": headline,
            "highlights": highlights,
            "recommendations": recommendations,
        },
        tables=tables,
        charts=charts,
        methodology=(
            f"トークナイザ: {tokenizer_name}。"
            "感情分析は VADER (利用不可時はシンプル辞書ベース)。"
            "キーワード抽出は日英ストップワード除去後の頻度。"
            "トピックは TF-IDF ベクトル化 + K-means (n=5) で自動クラスタリング。"
            "日本語の精緻な感情分析が必要な場合は oseti / GiNZA / LLM ベースに差し替え推奨。"
        ),
        plain_explanation=plain,
        glossary=get_glossary_subset([
            "感情分析", "TF-IDF", "トピックモデリング", "K-means",
            "クロスセクション (cross_sectional)",
        ]),
        metadata={
            "input_file": profile.input_path,
            "n_texts": n_texts,
            "text_col": text_col,
            "avg_sentiment": avg_sentiment,
            "tokenizer": tokenizer_name,
            "assumptions": report.to_dict(),
        },
    )
