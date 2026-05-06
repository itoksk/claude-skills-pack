"""RFM segmentation — Recency / Frequency / Monetary scoring + K-means clustering."""
from __future__ import annotations

from datetime import datetime
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

from common.assumption_checker import check_assumptions
from common.chart_helpers import bar_chart, pie_chart, scatter_chart
from common.plain_language import get_glossary_subset, make_assumption_caveat
from common.schema import AnalysisResult, KPI, PlainExplanation, Recommendation, Table


_SEGMENT_LABELS = {
    "VIP": "RFM全て高 — 売上の中核を担う最重要顧客",
    "LOYAL": "F・M高、R中 — リピーター。安定したファン層",
    "POTENTIAL": "R高、F・M低 — 新規・若いユーザー。育成余地あり",
    "AT_RISK": "F・M高、R低 — 離脱リスク。リエンゲージ必要",
    "DORMANT": "F・M低、R低 — 休眠顧客。コスト次第で再起動",
}


def _compute_rfm(df: pd.DataFrame, profile) -> pd.DataFrame:
    user_col = profile.detected_keys["user_id_col"]
    date_col = profile.detected_keys["date_col"]
    amount_col = profile.detected_keys["amount_col"]

    if not (user_col and date_col and amount_col):
        raise ValueError(
            "RFM requires user_id, date, amount columns. "
            f"Detected: user={user_col} date={date_col} amount={amount_col}"
        )

    work = df[[user_col, date_col, amount_col]].copy()
    work[date_col] = pd.to_datetime(work[date_col], errors="coerce")
    work[amount_col] = pd.to_numeric(work[amount_col], errors="coerce")
    work = work.dropna()
    if work.empty:
        raise ValueError("After cleaning, no valid transaction rows remain")

    snapshot = work[date_col].max() + pd.Timedelta(days=1)
    rfm = work.groupby(user_col).agg(
        recency=(date_col, lambda x: (snapshot - x.max()).days),
        frequency=(date_col, "count"),
        monetary=(amount_col, "sum"),
    ).reset_index()

    rfm["r_score"] = pd.qcut(rfm["recency"], q=min(3, rfm["recency"].nunique()),
                              labels=False, duplicates="drop")
    rfm["r_score"] = rfm["r_score"].max() - rfm["r_score"] + 1  # invert (recent=high)
    rfm["f_score"] = pd.qcut(rfm["frequency"].rank(method="first"),
                              q=min(3, rfm["frequency"].nunique()),
                              labels=False, duplicates="drop") + 1
    rfm["m_score"] = pd.qcut(rfm["monetary"], q=min(3, rfm["monetary"].nunique()),
                              labels=False, duplicates="drop") + 1
    rfm[["r_score", "f_score", "m_score"]] = rfm[["r_score", "f_score", "m_score"]].fillna(1).astype(int)
    rfm["rfm_score"] = rfm["r_score"] * 100 + rfm["f_score"] * 10 + rfm["m_score"]
    return rfm


def _label_segment(row: pd.Series) -> str:
    r, f, m = row["r_score"], row["f_score"], row["m_score"]
    high_threshold = 3
    mid_threshold = 2
    if r >= high_threshold and f >= high_threshold and m >= high_threshold:
        return "VIP"
    if f >= high_threshold and m >= high_threshold and r <= mid_threshold:
        return "AT_RISK"
    if f >= mid_threshold and m >= mid_threshold:
        return "LOYAL"
    if r >= high_threshold:
        return "POTENTIAL"
    return "DORMANT"


def _kmeans_cluster(rfm: pd.DataFrame, n_clusters: int | None) -> pd.DataFrame:
    features = rfm[["recency", "frequency", "monetary"]].copy()
    features["recency"] = -features["recency"]  # higher = better
    scaler = StandardScaler()
    scaled = scaler.fit_transform(features)

    if n_clusters is None:
        # Elbow heuristic capped between 3 and 6
        inertias = []
        for k in range(2, 7):
            inertias.append(KMeans(n_clusters=k, random_state=42, n_init=10).fit(scaled).inertia_)
        # Pick the k where the gradient flattens (largest second-derivative drop)
        diffs = np.diff(inertias)
        second = np.diff(diffs)
        n_clusters = int(np.argmax(second) + 3) if len(second) else 4
        n_clusters = max(3, min(6, n_clusters))

    rfm = rfm.copy()
    rfm["cluster"] = KMeans(n_clusters=n_clusters, random_state=42, n_init=10).fit_predict(scaled)
    rfm["cluster"] = rfm["cluster"].astype(int)
    return rfm


def run(df: pd.DataFrame, profile, params: dict) -> AnalysisResult:
    report = check_assumptions(df=df, profile=profile, analysis_type="rfm")

    rfm = _compute_rfm(df, profile)
    rfm["segment"] = rfm.apply(_label_segment, axis=1)
    rfm = _kmeans_cluster(rfm, params.get("clusters"))

    n_customers = len(rfm)
    n_vip = int((rfm["segment"] == "VIP").sum())
    n_at_risk = int((rfm["segment"] == "AT_RISK").sum())
    avg_monetary = float(rfm["monetary"].mean())
    vip_share = n_vip / n_customers if n_customers else 0.0

    headline = KPI(
        name="VIP顧客",
        value=n_vip,
        unit="人",
        change=f"全体の {vip_share * 100:.1f}%",
        direction="up" if vip_share > 0.05 else "neutral",
    )

    highlights = [
        f"全顧客 {n_customers:,} 人を {rfm['segment'].nunique()} セグメントに分類",
        f"平均購買金額 ¥{avg_monetary:,.0f} / VIP {n_vip} 人 / 離脱リスク {n_at_risk} 人",
        f"トップ10%顧客が売上の {rfm.nlargest(max(1, n_customers // 10), 'monetary')['monetary'].sum() / max(1, rfm['monetary'].sum()) * 100:.1f}% を占有",
    ]

    recommendations = [
        Recommendation(
            title="VIP顧客向けロイヤルティプログラム",
            rationale=f"VIP {n_vip} 人は全体の {vip_share * 100:.1f}% だが売上貢献度が極めて高い。優遇施策で囲い込み",
            priority="high",
        ),
    ]
    if n_at_risk > 0:
        recommendations.append(Recommendation(
            title="離脱リスク層へのリエンゲージ",
            rationale=f"AT_RISK {n_at_risk} 人は元ヘビーユーザー。離脱前に介入を",
            priority="high",
        ))
    n_potential = int((rfm["segment"] == "POTENTIAL").sum())
    if n_potential > 0:
        recommendations.append(Recommendation(
            title="新規顧客の育成キャンペーン",
            rationale=f"POTENTIAL {n_potential} 人は最近購入したばかり。2回目購入を促す施策が有効",
            priority="medium",
        ))

    # Tables
    rfm_display = rfm.copy()
    rfm_display = rfm_display.rename(columns={
        "recency": "Recency(日)",
        "frequency": "Frequency(回)",
        "monetary": "Monetary(¥)",
    })

    segment_stats = rfm.groupby("segment").agg(
        n=("segment", "count"),
        avg_recency=("recency", "mean"),
        avg_frequency=("frequency", "mean"),
        avg_monetary=("monetary", "mean"),
        total_monetary=("monetary", "sum"),
    ).round(1).reset_index()
    segment_stats["share_%"] = (segment_stats["n"] / n_customers * 100).round(1)
    segment_stats["説明"] = segment_stats["segment"].map(_SEGMENT_LABELS)

    vip_top = rfm.nlargest(min(20, n_customers), "monetary")
    vip_top_display = vip_top.rename(columns={
        "monetary": "Monetary(¥)", "frequency": "Frequency(回)", "recency": "Recency(日)",
    })

    tables = [
        Table(name="セグメント統計", df=segment_stats,
              description="セグメント別の人数・平均RFM値・売上貢献"),
        Table(name="トップ顧客", df=vip_top_display,
              description="売上金額上位顧客（VIP抽出に使用）"),
        Table(name="全顧客RFM", df=rfm_display,
              description="全顧客のRFMスコアとセグメント割当"),
    ]

    # Charts
    seg_counts = rfm["segment"].value_counts()
    charts = [
        pie_chart(
            name="セグメント分布",
            labels=seg_counts.index.tolist(),
            values=seg_counts.values.tolist(),
            description="顧客セグメントの構成比",
        ),
        bar_chart(
            name="セグメント別平均購買金額",
            x=segment_stats["segment"].tolist(),
            y=segment_stats["avg_monetary"].tolist(),
            description="セグメント別の平均Monetary",
            x_label="セグメント", y_label="平均購買金額 (¥)",
        ),
        scatter_chart(
            name="Recency × Frequency",
            x=rfm["recency"].tolist(),
            y=rfm["frequency"].tolist(),
            color=rfm["cluster"].tolist(),
            description="顧客分布（クラスタ色分け）",
            x_label="Recency (日)", y_label="Frequency (回)",
        ),
    ]

    plain = PlainExplanation(
        what_we_did=(
            "顧客の購買履歴をもとに、3つの観点で全顧客をスコア付けしました。"
            "Recency（最近来たか）、Frequency（何回来たか）、Monetary（いくら使ったか）の3軸です。"
            "似たスコアの顧客同士を K-means という手法で自動的にグループ化し、5つのタイプに分類しています。"
        ),
        what_we_found=(
            f"全 {n_customers:,} 人の顧客のうち、VIP（3拍子そろった上位層）が {n_vip} 人、"
            f"離脱リスクのある層 (AT_RISK) が {n_at_risk} 人見つかりました。"
            f"VIPは少数 ({vip_share*100:.1f}%) ですが、売上への貢献が極めて大きい層です。"
            "上位10%の顧客がどの程度の売上を占めているかも併せて確認してください。"
        ),
        what_to_do=(
            "VIP顧客には専用のロイヤルティ施策（特典・先行販売・限定情報）で囲い込み、"
            "離脱リスク層には『久しぶりに〜』のメールやクーポンで再活性化を試してください。"
            "新規育成 (POTENTIAL) は2回目購入を促すフォローが効果的です。"
        ),
        caveats=make_assumption_caveat(report) or (
            "RFMは『過去の行動パターン』を表すスナップショットです。"
            "市場や商品が大きく変わると分類の意味も変わるため、定期的（四半期ごと等）に再分析を推奨します。"
        ),
    )

    glossary = get_glossary_subset([
        "RFM", "Recency", "Frequency", "Monetary", "K-means",
        "VIP / LOYAL / POTENTIAL / AT_RISK / DORMANT",
        "クロスセクション (cross_sectional)", "パネル (panel)",
    ])

    return AnalysisResult(
        analysis_type="rfm",
        summary={
            "headline": headline,
            "highlights": highlights,
            "recommendations": recommendations,
        },
        tables=tables,
        charts=charts,
        methodology=(
            "RFM (Recency, Frequency, Monetary) 3軸スコアリング後、"
            "標準化した特徴量に対してエルボー法で最適クラスタ数 (3-6) を決定し K-means でクラスタリング。"
            "ルールベースのセグメントラベル (VIP / LOYAL / POTENTIAL / AT_RISK / DORMANT) と併記。"
        ),
        plain_explanation=plain,
        glossary=glossary,
        metadata={
            "input_file": profile.input_path,
            "n_customers": n_customers,
            "n_clusters": int(rfm["cluster"].nunique()),
            "assumptions": report.to_dict(),
        },
    )
