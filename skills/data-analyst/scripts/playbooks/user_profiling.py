"""User profiling — behavioral segmentation via K-means on aggregated user features."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

from common.assumption_checker import check_assumptions
from common.chart_helpers import bar_chart, heatmap_chart, pie_chart, scatter_chart
from common.plain_language import get_glossary_subset, make_assumption_caveat
from common.schema import AnalysisResult, KPI, PlainExplanation, Recommendation, Table


def _aggregate_user_features(df: pd.DataFrame, profile) -> tuple[pd.DataFrame, list[str]]:
    user_col = profile.detected_keys["user_id_col"]
    if not user_col:
        raise ValueError("profile requires user_id column")

    work = df.copy()
    numeric_cols = [
        c.name for c in profile.columns
        if c.role == "numeric" and c.name != user_col
    ]
    date_col = profile.detected_keys.get("date_col")

    aggs = {c: ["sum", "mean", "max"] for c in numeric_cols}
    grouped = work.groupby(user_col).agg(aggs)
    grouped.columns = [f"{c}_{stat}" for c, stat in grouped.columns]
    grouped = grouped.reset_index()

    # Recency / Frequency-style features if date is present
    if date_col and date_col in work.columns:
        work[date_col] = pd.to_datetime(work[date_col], errors="coerce")
        snap = work[date_col].max() + pd.Timedelta(days=1)
        time_feats = work.groupby(user_col).agg(
            __recency=(date_col, lambda x: (snap - x.max()).days),
            __frequency=(date_col, "count"),
            __tenure_days=(date_col, lambda x: (x.max() - x.min()).days + 1),
        ).reset_index()
        grouped = grouped.merge(time_feats, on=user_col)

    feature_cols = [c for c in grouped.columns if c != user_col]
    grouped = grouped.dropna()
    return grouped, feature_cols


def _optimal_k(X_scaled: np.ndarray, k_range=(3, 8)) -> int:
    inertias = []
    ks = list(range(k_range[0], k_range[1] + 1))
    for k in ks:
        if k >= len(X_scaled):
            break
        inertias.append(KMeans(n_clusters=k, random_state=42, n_init=10).fit(X_scaled).inertia_)
    if len(inertias) < 3:
        return ks[0]
    diffs = np.diff(inertias)
    second = np.diff(diffs)
    return ks[int(np.argmax(second)) + 1] if len(second) else ks[0]


def _persona_label(profile_row: pd.Series, feature_cols: list[str], all_means: pd.Series) -> str:
    """Generate a short persona label based on relative strength on top features."""
    relative = (profile_row[feature_cols] - all_means[feature_cols]) / all_means[feature_cols].replace(0, 1)
    top_features = relative.abs().nlargest(3)
    parts = []
    for feat in top_features.index:
        diff = relative[feat]
        if abs(diff) < 0.1:
            continue
        marker = "高" if diff > 0 else "低"
        parts.append(f"{feat}{marker}")
    if not parts:
        return "標準層"
    return " × ".join(parts[:2])


def run(df: pd.DataFrame, profile, params: dict) -> AnalysisResult:
    report = check_assumptions(df=df, profile=profile, analysis_type="profile")
    user_col = profile.detected_keys["user_id_col"]
    grouped, feature_cols = _aggregate_user_features(df, profile)
    if len(grouped) < 10 or len(feature_cols) < 2:
        raise ValueError(f"Need 10+ users and 2+ features; got users={len(grouped)} features={len(feature_cols)}")

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(grouped[feature_cols])

    n_clusters = params.get("clusters") or _optimal_k(X_scaled)
    n_clusters = max(2, min(n_clusters, max(2, len(grouped) // 5)))

    km = KMeans(n_clusters=n_clusters, random_state=42, n_init=10).fit(X_scaled)
    grouped = grouped.copy()
    grouped["segment"] = km.labels_

    n_users = len(grouped)
    seg_counts = grouped["segment"].value_counts()
    largest_seg = int(seg_counts.idxmax())
    smallest_seg = int(seg_counts.idxmin())

    cluster_means = grouped.groupby("segment")[feature_cols].mean()
    overall_means = grouped[feature_cols].mean()
    persona_labels: dict[int, str] = {}
    for seg in cluster_means.index:
        persona_labels[int(seg)] = _persona_label(cluster_means.loc[seg], feature_cols, overall_means)

    headline = KPI(
        name="セグメント数",
        value=n_clusters,
        change=f"{n_users:,} ユーザーを {n_clusters} 群に",
    )

    highlights = [
        f"特徴量 {len(feature_cols)} 本で行動パターンを表現",
        f"最大セグメント Seg {largest_seg} ({int(seg_counts[largest_seg]):,} 人, {seg_counts[largest_seg] / n_users * 100:.1f}%): {persona_labels[largest_seg]}",
        f"最小セグメント Seg {smallest_seg} ({int(seg_counts[smallest_seg]):,} 人, {seg_counts[smallest_seg] / n_users * 100:.1f}%): {persona_labels[smallest_seg]}",
    ]

    recommendations = [
        Recommendation(
            title=f"最大セグメント (Seg {largest_seg}) 向けの主力施策",
            rationale=f"{persona_labels[largest_seg]} の特徴を持つユーザーが {seg_counts[largest_seg]:,} 人。最大ボリュームへ最適化",
            priority="high",
        ),
    ]
    if n_clusters >= 4:
        recommendations.append(Recommendation(
            title="ペルソナ別のメッセージング差別化",
            rationale=f"{n_clusters} 通りの行動パターンが存在。一律 LP / メールではなく差し込み配信を",
            priority="medium",
        ))

    # Persona summary table
    persona_df = pd.DataFrame({
        "セグメント": [f"Seg {s}" for s in cluster_means.index],
        "ペルソナ": [persona_labels[int(s)] for s in cluster_means.index],
        "ユーザー数": [int(seg_counts[s]) for s in cluster_means.index],
        "シェア(%)": [round(seg_counts[s] / n_users * 100, 1) for s in cluster_means.index],
    })

    tables = [
        Table(name="ペルソナ概要", df=persona_df,
              description="セグメントごとの規模と特徴ラベル"),
        Table(name="セグメント特徴量平均", df=cluster_means.round(2).reset_index(),
              description="各セグメントの特徴量平均値（個別比較に使用）"),
        Table(name="ユーザー別セグメント割当",
              df=grouped[[user_col, "segment"]].head(50),
              description="先頭50ユーザーの所属セグメント"),
    ]

    # Charts
    charts = [
        pie_chart(
            name="セグメント分布",
            labels=[f"Seg {s}: {persona_labels[int(s)]}" for s in cluster_means.index],
            values=[int(seg_counts[s]) for s in cluster_means.index],
            description="セグメント構成比",
        ),
    ]

    # Top feature comparison heatmap
    if len(feature_cols) >= 3:
        heat = cluster_means / overall_means.replace(0, 1)  # ratio vs overall
        # Pick top features with high variance across clusters
        variance = heat.var().sort_values(ascending=False)
        top_features = variance.head(min(10, len(feature_cols))).index.tolist()
        heat_sub = heat[top_features].round(2)
        charts.append(heatmap_chart(
            name="セグメント × 特徴量 (全体平均比)",
            matrix=heat_sub.values.tolist(),
            x_labels=top_features,
            y_labels=[f"Seg {s}" for s in heat_sub.index],
            description="1.0 を超えると平均より高い。色濃淡で相対強度を表現",
        ))

    if len(feature_cols) >= 2:
        charts.append(scatter_chart(
            name=f"{feature_cols[0]} × {feature_cols[1]}",
            x=grouped[feature_cols[0]].tolist(),
            y=grouped[feature_cols[1]].tolist(),
            color=grouped["segment"].tolist(),
            description="主要2軸でのセグメント可視化",
            x_label=feature_cols[0], y_label=feature_cols[1],
        ))

    plain = PlainExplanation(
        what_we_did=(
            f"ユーザー一人ひとりの『行動の癖』を {len(feature_cols)} 個の特徴量で表現し、"
            f"K-means という手法で似た者同士を {n_clusters} のセグメントに自動分類しました。"
            "セグメントごとに『他より高い特徴 / 低い特徴』を抽出し、ペルソナラベルとして付けています。"
        ),
        what_we_found=(
            f"全 {n_users:,} 人のユーザーが {n_clusters} つのタイプに分類されました。"
            f"最も大きいセグメントは『{persona_labels[largest_seg]}』 ({int(seg_counts[largest_seg]):,}人)。"
            "セグメントごとに行動パターンが異なるため、一律の施策ではなく差別化されたアプローチが効きます。"
        ),
        what_to_do=(
            "セグメントごとにメッセージング・LP・タイミングをカスタマイズしてください。"
            "最大セグメントには主力施策、ニッチセグメントには専用施策を設計するとROIが改善します。"
            "毎月セグメント分布をモニタリングして、ユーザーの『移動』を観察するのが運用のコツ。"
        ),
        caveats=make_assumption_caveat(report) or (
            "K-means は『球状で似た大きさのクラスタ』を仮定しています。"
            "ユーザー行動が偏った分布だと不自然な分類になることがあります。"
            "結果が直感に合わない場合は GMM (Gaussian Mixture) や階層クラスタリングへの切替を検討。"
        ),
    )

    return AnalysisResult(
        analysis_type="profile",
        summary={
            "headline": headline,
            "highlights": highlights,
            "recommendations": recommendations,
        },
        tables=tables,
        charts=charts,
        methodology=(
            "ユーザー単位で行動・取引特徴量を集約 (sum / mean / max + recency / frequency / tenure)、"
            "標準化後にエルボー法で最適クラスタ数 (3-8) を決定し K-means でセグメンテーション。"
            "各セグメントの代表特徴量からペルソナラベルを自動生成。"
        ),
        plain_explanation=plain,
        glossary=get_glossary_subset([
            "K-means", "クロスセクション (cross_sectional)", "パネル (panel)",
        ]),
        metadata={
            "input_file": profile.input_path,
            "n_users": n_users,
            "n_clusters": n_clusters,
            "n_features": len(feature_cols),
            "assumptions": report.to_dict(),
        },
    )
