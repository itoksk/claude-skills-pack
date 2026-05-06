"""EDA — exploratory data analysis fallback.

Produces a profile-style report (data quality, distributions, correlations) used
when no specific analysis applies, or as the first step before deeper analysis.
"""
from __future__ import annotations

import pandas as pd

from common.assumption_checker import check_assumptions
from common.chart_helpers import (
    bar_chart, heatmap_chart, histogram_chart, pie_chart,
)
from common.plain_language import get_glossary_subset
from common.schema import AnalysisResult, KPI, PlainExplanation, Recommendation, Table


def run(df: pd.DataFrame, profile, params: dict) -> AnalysisResult:
    report = check_assumptions(df=df, profile=profile, analysis_type="eda")
    n_rows, n_cols = df.shape
    n_numeric = sum(1 for c in profile.columns if c.role == "numeric")
    n_category = sum(1 for c in profile.columns if c.role == "category")
    n_text = sum(1 for c in profile.columns if c.role == "text")

    null_pct_overall = float(df.isna().mean().mean()) * 100
    duplicates = int(df.duplicated().sum())
    dup_pct = duplicates / n_rows * 100 if n_rows else 0.0

    # ── Summary ────────────────────────────────────────────────────────────
    headline = KPI(
        name="データ規模",
        value=f"{n_rows:,} 行 × {n_cols} 列",
        change=f"欠損 {null_pct_overall:.1f}% / 重複 {dup_pct:.1f}%",
    )

    highlights = [
        f"数値カラム {n_numeric} 本 / カテゴリ {n_category} 本 / テキスト {n_text} 本",
        f"全カラム平均欠損率 {null_pct_overall:.1f}% — "
        + ("品質良好" if null_pct_overall < 5 else "クリーニング推奨"),
        f"重複行 {duplicates:,} 件（{dup_pct:.1f}%）",
    ]

    recommendations: list[Recommendation] = []
    high_null_cols = [c.name for c in profile.columns if c.null_pct > 0.3]
    if high_null_cols:
        recommendations.append(Recommendation(
            title="欠損率の高いカラムを点検",
            rationale=f"30%超の欠損: {', '.join(high_null_cols[:5])}"
                       + ("..." if len(high_null_cols) > 5 else ""),
            priority="high" if null_pct_overall > 20 else "medium",
        ))
    if duplicates > 0:
        recommendations.append(Recommendation(
            title="重複行の除去を検討",
            rationale=f"{duplicates:,} 件の完全重複が存在します",
            priority="medium",
        ))
    if n_numeric < 2 and not profile.detected_keys.get("text_col"):
        recommendations.append(Recommendation(
            title="数値カラムが少ないため定量分析に制約あり",
            rationale="特徴量として使える数値が2本未満。集計データのため可能な分析が限定されます",
            priority="medium",
        ))

    # ── Tables ─────────────────────────────────────────────────────────────
    column_summary = pd.DataFrame([
        {
            "カラム名": c.name,
            "型": c.dtype,
            "ユニーク数": c.n_unique,
            "欠損率": f"{c.null_pct * 100:.1f}%",
            "役割": c.role,
            "サンプル": ", ".join(map(str, c.sample_values[:3])),
        }
        for c in profile.columns
    ])

    numeric_cols = [c.name for c in profile.columns if c.role == "numeric"]
    numeric_summary = (
        df[numeric_cols].describe().round(2).T.reset_index().rename(columns={"index": "カラム"})
        if numeric_cols else pd.DataFrame()
    )

    tables = [
        Table(name="カラム概要", df=column_summary, description="各カラムの型・ユニーク数・欠損率・推定された役割"),
    ]
    if not numeric_summary.empty:
        tables.append(Table(name="数値統計", df=numeric_summary, description="数値カラムの基本統計量"))

    # ── Charts ─────────────────────────────────────────────────────────────
    charts = []

    # Role distribution pie
    role_counts = pd.Series([c.role for c in profile.columns]).value_counts()
    charts.append(pie_chart(
        name="カラム役割の分布",
        labels=role_counts.index.tolist(),
        values=role_counts.values.tolist(),
        description="役割別カラム数",
    ))

    # Null heatmap (for top high-null columns)
    null_rates = [(c.name, c.null_pct) for c in profile.columns]
    null_rates.sort(key=lambda x: -x[1])
    top_null = [r for r in null_rates if r[1] > 0][:15]
    if top_null:
        charts.append(bar_chart(
            name="欠損率トップ",
            x=[r[0] for r in top_null],
            y=[r[1] * 100 for r in top_null],
            description="欠損率が高い上位カラム",
            x_label="カラム", y_label="欠損率 (%)",
        ))

    # Distributions for top numeric columns
    for col in numeric_cols[:5]:
        values = df[col].dropna().tolist()
        if values:
            charts.append(histogram_chart(
                name=f"{col} 分布",
                values=values,
                description=f"{col} の分布",
                x_label=col,
            ))

    # Correlation heatmap if 2+ numeric
    if len(numeric_cols) >= 2:
        corr = df[numeric_cols].corr().round(3).fillna(0)
        charts.append(heatmap_chart(
            name="相関ヒートマップ",
            matrix=corr.values.tolist(),
            x_labels=corr.columns.tolist(),
            y_labels=corr.index.tolist(),
            description="数値カラム間のピアソン相関",
        ))

    plain = PlainExplanation(
        what_we_did=(
            "データの『健康診断』にあたる基本チェックを行いました。"
            "各カラムの型・欠損値・重複・分布の偏り・カラム同士の関係性 (相関) を確認し、"
            "本格的な分析に進める前にデータがきれいかを見ています。"
        ),
        what_we_found=(
            f"全体は {n_rows:,} 行 × {n_cols} 列。"
            f"数値カラムが {n_numeric} 本、カテゴリ {n_category} 本、テキスト {n_text} 本という構成で、"
            f"平均欠損率は {null_pct_overall:.1f}%、重複行は {duplicates:,} 件です。"
            + ("データ品質は良好です。" if null_pct_overall < 5 else "欠損率が高めなのでクリーニングを推奨。")
        ),
        what_to_do=(
            "EDA 結果を見て次のステップを選びます。"
            "顧客IDと日付と金額が揃っていれば RFM/LTV/Retention、"
            "施策フラグがあれば A/B テスト、"
            "テキストカラムが多ければ NLP分析へと進めます。"
            "高欠損カラムは分析前に除外するか補完してください。"
        ),
        caveats=(
            "EDA は『あたりをつける』段階の分析です。"
            "ここで見る相関は『同時に動いている』ことしか示しません。"
            "原因と結果の関係は、別途実験 (A/B テスト) や因果推論で確かめる必要があります。"
        ),
    )

    return AnalysisResult(
        analysis_type="eda",
        summary={
            "headline": headline,
            "highlights": highlights,
            "recommendations": recommendations,
        },
        tables=tables,
        charts=charts,
        methodology=(
            "Exploratory Data Analysis — pandas describe による基本統計、"
            "欠損率・重複・カーディナリティ評価、ピアソン相関による変数間関係の可視化。"
        ),
        plain_explanation=plain,
        glossary=get_glossary_subset([
            "クロスセクション (cross_sectional)", "パネル (panel)", "時系列 (time_series)",
        ]),
        metadata={
            "input_file": profile.input_path, "n_rows": n_rows, "n_cols": n_cols,
            "assumptions": report.to_dict(),
        },
    )
