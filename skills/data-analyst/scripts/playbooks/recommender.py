"""Recommender system — collaborative filtering (item-based + SVD) with Precision@K evaluation."""
from __future__ import annotations

import numpy as np
import pandas as pd

from common.assumption_checker import check_assumptions
from common.chart_helpers import bar_chart, heatmap_chart
from common.plain_language import get_glossary_subset, make_assumption_caveat
from common.schema import AnalysisResult, KPI, PlainExplanation, Recommendation, Table


def _build_matrix(df: pd.DataFrame, profile) -> tuple[pd.DataFrame, str, str, str]:
    user_col = profile.detected_keys["user_id_col"]
    item_col = profile.detected_keys["item_id_col"]
    rating_col = profile.detected_keys["rating_col"]
    if not (user_col and item_col):
        raise ValueError("recommender requires user_id and item_id columns")

    work = df[[user_col, item_col] + ([rating_col] if rating_col else [])].copy()
    work = work.dropna(subset=[user_col, item_col])

    if rating_col is None:
        rating_col = "_implicit"
        work[rating_col] = 1

    matrix = (
        work.groupby([user_col, item_col])[rating_col].mean().unstack(fill_value=0)
    )
    return matrix, user_col, item_col, rating_col


def _item_similarity(matrix: pd.DataFrame) -> pd.DataFrame:
    """Cosine similarity between item columns."""
    arr = matrix.values
    # column norms
    col_norms = np.linalg.norm(arr, axis=0)
    col_norms[col_norms == 0] = 1
    normalized = arr / col_norms
    sim = normalized.T @ normalized
    np.fill_diagonal(sim, 0)
    return pd.DataFrame(sim, index=matrix.columns, columns=matrix.columns)


def _svd_predict(matrix: pd.DataFrame, k: int = 20) -> pd.DataFrame:
    """Truncated SVD reconstruction → predicted ratings."""
    arr = matrix.values.astype(float)
    n_components = min(k, min(arr.shape) - 1)
    if n_components < 1:
        return pd.DataFrame(arr, index=matrix.index, columns=matrix.columns)
    U, s, Vt = np.linalg.svd(arr, full_matrices=False)
    U_k, s_k, Vt_k = U[:, :n_components], s[:n_components], Vt[:n_components, :]
    pred = U_k @ np.diag(s_k) @ Vt_k
    return pd.DataFrame(pred, index=matrix.index, columns=matrix.columns)


def _top_k_recommendations(pred: pd.DataFrame, observed: pd.DataFrame, k: int = 10
                          ) -> dict[str, list[tuple[str, float]]]:
    """For each user, top-k items they haven't yet interacted with."""
    recs: dict[str, list[tuple[str, float]]] = {}
    for user in pred.index:
        scores = pred.loc[user].copy()
        observed_items = observed.loc[user][observed.loc[user] > 0].index
        scores = scores.drop(observed_items, errors="ignore")
        top = scores.nlargest(k)
        recs[user] = list(zip(top.index.astype(str).tolist(), top.values.tolist()))
    return recs


def _precision_at_k(matrix: pd.DataFrame, k: int = 10, holdout_ratio: float = 0.2) -> float:
    """Hold out a portion of each user's interactions and check overlap with top-k recs."""
    rng = np.random.default_rng(42)
    arr = matrix.values.copy().astype(float)
    obs = matrix.copy()
    held = pd.DataFrame(np.zeros_like(arr), index=matrix.index, columns=matrix.columns)

    for i, user in enumerate(matrix.index):
        positive_idx = np.where(arr[i] > 0)[0]
        if len(positive_idx) < 2:
            continue
        n_hold = max(1, int(len(positive_idx) * holdout_ratio))
        hold_idx = rng.choice(positive_idx, size=n_hold, replace=False)
        for hi in hold_idx:
            held.iat[i, hi] = arr[i, hi]
            obs.iat[i, hi] = 0

    pred = _svd_predict(obs, k=20)
    hits, total = 0, 0
    for user in matrix.index:
        held_items = set(held.loc[user][held.loc[user] > 0].index)
        if not held_items:
            continue
        scores = pred.loc[user].copy()
        observed_items = obs.loc[user][obs.loc[user] > 0].index
        scores = scores.drop(observed_items, errors="ignore")
        top = set(scores.nlargest(k).index)
        hits += len(held_items & top)
        total += min(k, len(held_items))
    return hits / total if total else 0.0


def run(df: pd.DataFrame, profile, params: dict) -> AnalysisResult:
    report = check_assumptions(df=df, profile=profile, analysis_type="recommender")
    matrix, user_col, item_col, rating_col = _build_matrix(df, profile)
    n_users, n_items = matrix.shape
    sparsity = 1 - (matrix > 0).values.mean()

    similarity = _item_similarity(matrix)
    predictions = _svd_predict(matrix, k=20)
    top_recs = _top_k_recommendations(predictions, matrix, k=10)

    precision = _precision_at_k(matrix, k=10) if n_users >= 20 else None

    headline = KPI(
        name="行列規模",
        value=f"{n_users:,} ユーザー × {n_items:,} アイテム",
        change=f"スパース率 {sparsity * 100:.1f}%"
                + (f" / Precision@10 = {precision:.3f}" if precision is not None else ""),
    )

    most_popular = matrix.sum().sort_values(ascending=False).head(10)
    highlights = [
        f"行列スパース率 {sparsity * 100:.1f}% — "
            + ("極端なスパース" if sparsity > 0.99 else "通常範囲"),
        f"人気アイテム TOP3: {', '.join(most_popular.head(3).index.astype(str).tolist())}",
    ]
    if precision is not None:
        highlights.append(f"SVD予測の Precision@10 = {precision:.3f}")

    recommendations = [
        Recommendation(
            title="トップアイテムの在庫・露出強化",
            rationale=f"上位 {len(most_popular)} アイテムがインタラクションを集中。供給強化とレコメンド枠拡大",
            priority="medium",
        ),
    ]
    if sparsity > 0.99:
        recommendations.append(Recommendation(
            title="冷スタート対策の検討",
            rationale=f"スパース率 {sparsity * 100:.1f}%。コンテンツベースとの併用で改善余地",
            priority="medium",
        ))

    # Top recommendation table for first 30 users
    rec_rows = []
    for user in matrix.index[:30]:
        items = top_recs.get(user, [])
        rec_rows.append({
            user_col: user,
            "推薦アイテム1": items[0][0] if len(items) > 0 else "",
            "推薦アイテム2": items[1][0] if len(items) > 1 else "",
            "推薦アイテム3": items[2][0] if len(items) > 2 else "",
            "推薦アイテム4": items[3][0] if len(items) > 3 else "",
            "推薦アイテム5": items[4][0] if len(items) > 4 else "",
        })
    recs_df = pd.DataFrame(rec_rows)

    metrics_df = pd.DataFrame([
        {"指標": "ユーザー数", "値": f"{n_users:,}"},
        {"指標": "アイテム数", "値": f"{n_items:,}"},
        {"指標": "スパース率", "値": f"{sparsity * 100:.2f}%"},
        {"指標": "Precision@10", "値": f"{precision:.3f}" if precision is not None else "n/a"},
    ])

    popular_df = most_popular.reset_index().rename(columns={
        item_col: "アイテム", 0: "総スコア",
    })

    tables = [
        Table(name="モデル指標", df=metrics_df,
              description="行列の規模・スパース性・予測精度"),
        Table(name="人気アイテム TOP10", df=popular_df,
              description="総インタラクションが多いアイテム"),
        Table(name="ユーザー別推薦 TOP5", df=recs_df,
              description="先頭30ユーザーへの推薦アイテム"),
    ]

    charts = [
        bar_chart(
            name="人気アイテム",
            x=most_popular.index.astype(str).tolist(),
            y=most_popular.values.tolist(),
            description="総インタラクションが多いアイテム",
            x_label="アイテム", y_label="総スコア",
        ),
    ]
    # Heatmap of top items similarity
    if n_items >= 5:
        top_items = most_popular.head(min(15, n_items)).index.tolist()
        sim_sub = similarity.loc[top_items, top_items]
        charts.append(heatmap_chart(
            name="アイテム類似度（人気上位）",
            matrix=sim_sub.round(3).values.tolist(),
            x_labels=[str(i) for i in top_items],
            y_labels=[str(i) for i in top_items],
            description="コサイン類似度（高ほど一緒に消費される）",
        ))

    plain = PlainExplanation(
        what_we_did=(
            "ユーザー × アイテムの過去の関係 (購入・閲覧・評価) から、"
            "『あなたに似た人が好んでいるけれど、あなたはまだ知らないアイテム』を計算しました。"
            "アイテム類似度 (コサイン類似度) と SVD という行列分解で、ユーザー別 TOP10 を出しています。"
        ),
        what_we_found=(
            f"対象は {n_users:,} ユーザー × {n_items:,} アイテム。"
            f"行列のスパース率 (空欄の割合) は {sparsity*100:.1f}%。"
            + (f" 予測精度 Precision@10={precision:.3f} です。" if precision is not None else "")
            + " 人気上位アイテムへの集中も確認できます。"
        ),
        what_to_do=(
            "Precision@10 が 0.3 を超えていれば実用レベル。"
            "推薦をメール・サイト内バナー・通知に組み込み、CTR/CVR への寄与を A/B テストで検証してください。"
            "新規ユーザー (履歴なし) には別途コンテンツベース or 人気度ベースの推薦を併用するとコールドスタート問題を緩和できます。"
        ),
        caveats=make_assumption_caveat(report) or (
            "暗黙フィードバック (購入のみ・評価なし) のデータでは、"
            "0 = 『嫌い』 か 『未閲覧』 かの区別がつきません。本来は ALS 等の暗黙フィードバック専用手法 (implicit ライブラリ) が筋。"
            "推薦の多様性 (同じカテゴリばかり推薦しないか) も別途モニタリング推奨。"
        ),
    )

    return AnalysisResult(
        analysis_type="recommender",
        summary={
            "headline": headline,
            "highlights": highlights,
            "recommendations": recommendations,
        },
        tables=tables,
        charts=charts,
        methodology=(
            "ユーザー × アイテム行列を構築し、コサイン類似度のアイテムベース協調フィルタリングと "
            "Truncated SVD (k=20) による行列分解を実施。"
            "ホールドアウト 20% で Precision@10 を評価。"
        ),
        plain_explanation=plain,
        glossary=get_glossary_subset([
            "協調フィルタリング", "SVD (特異値分解)", "Precision@K", "スパース率",
            "クロスセクション (cross_sectional)", "パネル (panel)",
        ]),
        metadata={
            "input_file": profile.input_path,
            "n_users": n_users,
            "n_items": n_items,
            "sparsity": float(sparsity),
            "precision_at_10": precision,
            "assumptions": report.to_dict(),
        },
    )
