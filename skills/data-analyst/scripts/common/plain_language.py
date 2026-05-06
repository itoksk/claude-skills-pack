"""Reusable plain-Japanese explanations for analyses + glossary.

The aim is to make AnalysisResult readable by non-analysts. Each playbook
imports `make_plain_explanation` and the relevant glossary subset.
"""
from __future__ import annotations

from .schema import PlainExplanation


# Glossary — every technical term that appears in a playbook output must
# have a friendly definition here. Reporters render this as a "用語の意味"
# section in xlsx/word/html.
GLOSSARY: dict[str, str] = {
    # 共通
    "p値": "「もし本当は差がないとしても、観測されたような偶然の差が出る確率」。0.05より小さければ「偶然じゃなさそう」と判断する。",
    "信頼区間 (95% CI)": "「本当の値は95%の確率でこの範囲にある」と推定された区間。範囲が0をまたぐ場合は差があると言い切れない。",
    "効果量": "差の大きさ。p値が「あるか/ないか」を見るのに対し、効果量は「どれくらい大きいか」を見る指標。",
    "Cohen's d": "効果量の代表指標。0.2=小、0.5=中、0.8=大が目安。",
    "Cohen's h": "比率の差を見る効果量。0.2/0.5/0.8 で小・中・大。",
    "検出力 (power)": "「もし本当に差があった時に、それを正しく検出できる確率」。0.80以上が望ましい。低いとサンプル不足の疑い。",
    "R²": "モデルがデータをどれくらい説明できているかの指標。1に近いほど良い。負だと平均値より悪い予測。",
    "MAE": "予測値と実測値の差の絶対値の平均。値が小さいほど予測が正確。",
    "RMSE": "MAEに似るが、大きな誤差がより強くペナルティになる。値が小さいほど良い。",
    # 検定
    "t検定": "2グループの平均値に差があるか調べる手法。データが正規分布に近いことが前提。",
    "Welch's t-test": "2グループの分散が違っても使える t検定。迷ったらこれが安全。",
    "Mann-Whitney U test": "データが正規分布でない時に使う、順位ベースの2グループ比較。t検定の代わり。",
    "Shapiro-Wilk": "「データが正規分布か」を調べる検定。p > 0.05 なら正規分布と見なせる。",
    "Levene's test": "「2グループの分散が等しいか」を調べる検定。p > 0.05 なら等分散。",
    "two-proportion z-test": "「2グループの割合（率）に差があるか」を調べる検定。例: グループAのCVR vs グループBのCVR。",
    # RFM / セグメンテーション
    "RFM": "顧客を3軸で評価する手法。Recency=最近来たか / Frequency=何回来たか / Monetary=いくら使ったか。",
    "Recency": "最終購入からの経過日数。短いほど「最近活発」。",
    "Frequency": "購入回数。多いほど「リピーター」。",
    "Monetary": "累計購入金額。多いほど「高単価顧客」。",
    "K-means": "データを似たグループ（クラスタ）に自動でまとめる手法。グループ数を指定する。",
    "VIP / LOYAL / POTENTIAL / AT_RISK / DORMANT": (
        "RFMの組合せで顧客タイプを分類するラベル。"
        "VIP=三拍子揃った最重要客 / LOYAL=安定リピーター / POTENTIAL=育成余地のある新規 / "
        "AT_RISK=昔は来てたが最近来てない離脱予備軍 / DORMANT=長期休眠。"
    ),
    # LTV
    "LTV (Customer Lifetime Value)": "1人の顧客が将来累計でいくら使ってくれるかの予測。マーケ予算配分の基準になる。",
    "BG/NBD": "「顧客が将来何回買ってくれるか」を確率モデルで予測する手法。LTV予測の標準。",
    "Gamma-Gamma": "「1回あたりの購入金額」の確率分布をモデル化する手法。BG/NBD と組み合わせて LTV を出す。",
    "heavy-tail (右に長い裾)": "ごく一部の顧客が極端に高額で、大多数は少額—— という偏った分布。LTVは典型的にこの形。",
    # リテンション
    "コホート": "同じ時期に獲得したユーザーのまとまり。獲得月別に並べると、どの世代の残り具合が良いかが分かる。",
    "リテンション率": "獲得時点を100%として、N ヶ月後にも残っているユーザーの割合。",
    "Kaplan-Meier 生存曲線": "「ユーザーが時間とともにどれくらい残っているか」を視覚化したグラフ。医療の生存率と同じ考え。",
    "Cox PH モデル": "「どんな特徴のユーザーがチャーンしやすいか」を測る統計モデル。Hazard Ratio が結果。",
    "Hazard Ratio (HR)": "1.0=チャーン率に影響なし / >1.0=チャーンを促進 / <1.0=抑制。例: HR 1.5 なら 50%チャーンしやすい。",
    "比例ハザード仮定": "Cox PHモデルが正しく動く前提。「特徴量の影響が時間によらず一定」が条件。違反したら別モデルへ。",
    # ファネル
    "ファネル": "ユーザーが目的（購入・登録など）に至るまでの段階的な流れ。各段階での離脱率を見る。",
    "ステップ間 CVR": "あるステップから次のステップに進んだ人の割合。",
    "全体 CVR": "入口の人数に対する最終ステップ到達者の割合。",
    "ボトルネック": "離脱率が一番高いステップ。改善優先度が最も高い。",
    # アトリビューション
    "アトリビューション": "コンバージョンに至るまでに通った複数チャネルそれぞれの貢献度を割り振る分析。",
    "First-touch / Last-touch": "最初/最後に触れたチャネルに全貢献を割り振る最もシンプルな帰属モデル。",
    "Linear": "通過した全チャネルに均等に貢献を割り振るモデル。",
    "Time-decay": "コンバージョンに近いタッチほど重く貢献を割り振るモデル。",
    "U-shape (Position-based)": "最初40% / 最後40% / 中間20% で貢献を割り振るモデル。",
    "マルコフ連鎖 / 除去効果": "「このチャネルを取り除いたらCVがどれくらい減るか」で必須性を測る分析手法。",
    "Shapley値": "ゲーム理論ベースの「公平な貢献分配」。マルコフより理論的に厳密。",
    # 統計の前提
    "独立性": "観測同士が他の観測の影響を受けていないこと。同じユーザーが何度も登場する/時系列がある と崩れる。",
    "正規性": "データが釣鐘型 (ガウス分布) に近いこと。t検定などの前提条件。",
    "等分散性": "比較する2グループの分散 (ばらつき) が同じくらいであること。",
    "多重共線性 (multicollinearity)": "説明変数同士が似すぎている状態。係数の解釈が不安定になる。VIF > 10 が目安。",
    "VIF": "Variance Inflation Factor。多重共線性の強さを測る指標。10以下が望ましい。",
    "残差": "予測値と実測値の差。良いモデルでは残差が偏りなくバラついている。",
    "Durbin-Watson": "残差の自己相関を測る指標。1.5〜2.5 で OK。外れる場合は時系列構造あり。",
    "Breusch-Pagan": "残差のばらつきが一様か (等分散か) を調べる検定。",
    "Cook's distance": "「この観測を抜いたらモデルがどれだけ変わるか」を測る指標。突出した点は要注意。",
    # データ構造
    "クロスセクション (cross_sectional)": "1ユニット1観測、独立データ。古典的な統計手法をそのまま使える。",
    "パネル (panel)": "同じユニットの観測が時系列で複数あるデータ。Mixed Effects などへ。",
    "時系列 (time_series)": "時間順に並んだデータ。ARIMA / Prophet など時系列専用の手法へ。",
    "Mixed Effects (混合効果モデル)": "「ユニット差と全体傾向」を同時に扱える回帰モデル。パネル/階層データに必須。",
    # レコメンド
    "協調フィルタリング": "ユーザー×アイテムの過去データから「あなたに似た人が好きなものはあなたも好き」と推薦する手法。",
    "SVD (特異値分解)": "ユーザー×アイテム行列を圧縮表現する数学手法。レコメンドの定番。",
    "Precision@K": "上位K件の推薦のうち、実際にユーザーが気に入った割合。",
    "スパース率": "ユーザー×アイテム行列のうち、データが入っていない割合。高いほど予測が難しい。",
    # NLP
    "感情分析": "テキストの感情の極性 (ポジ/ネガ/中立) をスコア化する処理。",
    "TF-IDF": "「この文書だけによく出る単語」を重要語として抽出する重み付け手法。",
    "トピックモデリング": "大量のテキストを「話題のかたまり」に自動で分けるNLP技法。",
    # Uplift
    "Uplift (因果効果)": "「施策を打った人の結果」-「打たなかった人の結果」の差。個人別に推定するのが Uplift Modeling。",
    "T-Learner": "処置群と対照群で別々にモデルを作り、差を取って Uplift を推定する単純な方法。",
    "X-Learner": "T-Learner を改良し、片方の群が小さい時にバイアスを抑えるアプローチ。",
    "Qini カーブ": "「Uplift スコアの高い順に介入した時、累積効果がどれくらい伸びるか」のグラフ。",
}


def get_glossary_subset(terms: list[str]) -> dict[str, str]:
    """Return only the entries that match the given terms (and exist in GLOSSARY)."""
    return {t: GLOSSARY[t] for t in terms if t in GLOSSARY}


def make_assumption_caveat(assumption_report) -> str:
    """Convert an AssumptionReport into a friendly caveat paragraph."""
    if assumption_report is None:
        return ""
    parts: list[str] = []
    if not assumption_report.independence_ok:
        parts.append(
            f"このデータは「{assumption_report.structure.type}」構造です。"
            "観測同士が独立 (互いに影響なし) という前提が崩れているため、"
            "統計的な p値や信頼区間は実際より楽観的に出ている可能性があります。"
            "重要な意思決定には、推奨手法 (Mixed Effects 等) での再分析を勧めます。"
        )
    if not assumption_report.sample_size_adequate:
        parts.append(
            f"サンプル数が少ないため ({assumption_report.sample_size_evidence})、"
            "結果のブレ幅が大きくなります。"
            "「明確な傾向」よりも「方向性のヒント」として読んでください。"
        )
    if assumption_report.normality_ok is False:
        parts.append(
            "データの分布が正規分布から外れているため、自動的に "
            "Mann-Whitney U test (順位ベースの検定) に切り替えました。"
        )
    if assumption_report.homoscedasticity_ok is False:
        parts.append(
            "2グループのばらつきに差があるため、Welch's t-test (等分散を仮定しない検定) を使っています。"
        )
    if assumption_report.multicollinearity_ok is False:
        parts.append(
            "特徴量同士に強い相関があり (多重共線性)、係数の意味が読みにくくなっています。"
            "重要な特徴量を絞って再分析するか、Ridge 回帰の結果を参考にしてください。"
        )
    return " ".join(parts)


def confidence_phrase(p_value: float | None) -> str:
    """Express a p-value in plain Japanese."""
    if p_value is None:
        return "判定できませんでした"
    if p_value < 0.001:
        return f"非常に強く有意 (p={p_value:.4f}) — 偶然ではほぼ起こらない差"
    if p_value < 0.01:
        return f"強く有意 (p={p_value:.4f}) — 偶然ではまず起こらない差"
    if p_value < 0.05:
        return f"有意 (p={p_value:.4f}) — 偶然の可能性は5%未満"
    if p_value < 0.10:
        return f"参考レベル (p={p_value:.4f}) — 偶然の可能性は10%程度残る"
    return f"有意でない (p={p_value:.4f}) — 偶然との区別が困難"


def power_phrase(power: float) -> str:
    if power >= 0.95:
        return f"検出力 {power:.2f} — 効果があれば確実にキャッチできる十分なサンプル"
    if power >= 0.80:
        return f"検出力 {power:.2f} — 一般的な基準 (0.80) を満たす"
    if power >= 0.50:
        return f"検出力 {power:.2f} — 不十分。サンプル増を検討"
    return f"検出力 {power:.2f} — 大幅に不足。「効果なし」を結論できない"


def effect_size_phrase(name: str, value: float) -> str:
    """Return plain Japanese for an effect-size value."""
    a = abs(value)
    if name in ("Cohen's d", "Cohen's h"):
        if a < 0.2:
            return f"効果ほぼなし ({name}={value:.2f})"
        if a < 0.5:
            return f"小さな効果 ({name}={value:.2f}) — 実用的かは要判断"
        if a < 0.8:
            return f"中くらいの効果 ({name}={value:.2f})"
        return f"大きな効果 ({name}={value:.2f}) — 実用的にも明確"
    if name == "Rank-biserial r":
        if a < 0.1:
            return f"効果ほぼなし (r={value:.2f})"
        if a < 0.3:
            return f"小さな効果 (r={value:.2f})"
        if a < 0.5:
            return f"中くらいの効果 (r={value:.2f})"
        return f"大きな効果 (r={value:.2f})"
    return f"{name}={value:.2f}"
