"""Funnel / conversion analysis — step-by-step conversion rates + bottleneck detection.

Modes:
- strict (default for sequential funnels): users only count at step k if they
  completed steps 1..k-1 in order.
- relaxed (default for free-form data): users count at step k if they touched it
  at all. Better for web-page navigation analytics.

Step order can be:
- explicit via params["funnel_order"] = [step1, step2, ...]
- inferred from a date_col by first-seen order
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from common.assumption_checker import check_assumptions
from common.chart_helpers import bar_chart, funnel_chart, line_chart
from common.plain_language import get_glossary_subset, make_assumption_caveat
from common.schema import AnalysisResult, KPI, PlainExplanation, Recommendation, Table


def _step_order(df: pd.DataFrame, step_col: str, date_col: str | None,
                 explicit: list[str] | None) -> list[str]:
    """Order priority: explicit > first-seen by date > distinct-values order."""
    if explicit:
        # Validate that all explicit steps are present in the data
        present = set(df[step_col].dropna().unique())
        return [s for s in explicit if s in present]
    if date_col and date_col in df.columns:
        order = (
            df.dropna(subset=[step_col])
            .sort_values(date_col)
            .drop_duplicates(step_col)[step_col]
            .tolist()
        )
        if order:
            return order
    return df[step_col].dropna().unique().tolist()


def _relaxed_funnel_counts(df: pd.DataFrame, step_col: str, user_col: str,
                            steps: list[str]) -> pd.DataFrame:
    """Relaxed: users count at each step if they touched it, regardless of order.

    Suitable for free-form navigation data (e.g. web pages, app screens) where
    users do not follow a predetermined path.
    """
    rows = []
    for step in steps:
        users_at_step = df.loc[df[step_col] == step, user_col].dropna().unique()
        rows.append({"step": step, "users": len(set(users_at_step))})
    return pd.DataFrame(rows)


def _strict_funnel_counts(df: pd.DataFrame, step_col: str, user_col: str,
                          date_col: str | None, steps: list[str]) -> pd.DataFrame:
    """Strict funnel: a user only counts at step k if they completed steps 1..k-1 first."""
    if date_col and date_col in df.columns:
        ordered = df.sort_values(date_col)
    else:
        ordered = df

    user_steps = ordered.groupby(user_col)[step_col].apply(list).to_dict()

    counts: list[dict] = []
    for k, step in enumerate(steps):
        users_completed = 0
        for events in user_steps.values():
            idx = 0
            for ev in events:
                if idx <= k and ev == steps[idx]:
                    idx += 1
                if idx > k:
                    break
            if idx > k:
                users_completed += 1
        counts.append({"step": step, "users": users_completed})
    return pd.DataFrame(counts)


def run(df: pd.DataFrame, profile, params: dict) -> AnalysisResult:
    report = check_assumptions(df=df, profile=profile, analysis_type="funnel")

    step_col = params.get("step_col") or profile.detected_keys.get("step_col")
    user_col = profile.detected_keys["user_id_col"]
    date_col = profile.detected_keys["date_col"]
    if not (step_col and user_col):
        raise ValueError(
            "funnel requires step and user_id columns. "
            "If your step column was not auto-detected, pass --step-col <col_name>."
        )

    explicit_order = params.get("funnel_order")
    mode = (params.get("funnel_mode") or "auto").lower()  # "auto" / "strict" / "relaxed"

    steps = _step_order(df, step_col, date_col, explicit_order)
    if len(steps) < 2:
        raise ValueError(f"Need at least 2 distinct steps, found: {steps}")

    # Auto-pick mode: if no explicit order AND steps were inferred from free-form
    # data, prefer relaxed; explicit order implies strict intent.
    if mode == "auto":
        mode = "strict" if explicit_order else "relaxed"

    if mode == "strict":
        funnel = _strict_funnel_counts(df, step_col, user_col, date_col, steps)
    else:
        funnel = _relaxed_funnel_counts(df, step_col, user_col, steps)
    funnel["overall_conversion_%"] = (
        funnel["users"] / funnel["users"].iloc[0] * 100
    ).round(2)
    funnel["step_conversion_%"] = (
        funnel["users"] / funnel["users"].shift(1).fillna(funnel["users"].iloc[0]) * 100
    ).round(2)
    funnel["drop_%"] = (100 - funnel["step_conversion_%"]).round(2)

    n_top = int(funnel["users"].iloc[0])
    n_bottom = int(funnel["users"].iloc[-1])
    overall_cvr = n_bottom / n_top * 100 if n_top else 0.0

    # Identify the bottleneck step (largest drop after step 1)
    drops = funnel.iloc[1:].copy()
    bottleneck = drops.loc[drops["drop_%"].idxmax()] if not drops.empty else None

    headline = KPI(
        name="全体CVR",
        value=f"{overall_cvr:.2f}%",
        change=f"{n_top:,} → {n_bottom:,} 人",
        direction="down" if overall_cvr < 5 else "neutral",
    )

    highlights = [
        f"{len(steps)} ステップのファネル / 入口 {n_top:,} 人",
        f"最終CVR {overall_cvr:.2f}% (n={n_bottom:,})",
    ]
    if bottleneck is not None:
        highlights.append(
            f"最大ボトルネック: {bottleneck['step']} で {bottleneck['drop_%']:.1f}% 離脱"
        )

    recommendations: list[Recommendation] = []
    if bottleneck is not None and bottleneck["drop_%"] > 30:
        recommendations.append(Recommendation(
            title=f"{bottleneck['step']} の改善が最優先",
            rationale=(
                f"このステップで {bottleneck['drop_%']:.0f}% が離脱。"
                "UI改善 / 文言変更 / 必須項目削減を A/B テスト推奨"
            ),
            priority="high",
        ))
    if overall_cvr < 1:
        recommendations.append(Recommendation(
            title="ファネル設計の見直し",
            rationale=f"全体CVR {overall_cvr:.2f}% は業界平均を下回る可能性。トップオブファネルの集客品質と各ステップの摩擦を要点検",
            priority="medium",
        ))

    tables = [
        Table(name="ファネル概要", df=funnel.rename(columns={
            "step": "ステップ", "users": "到達ユーザー",
            "overall_conversion_%": "全体CVR(%)",
            "step_conversion_%": "ステップ間CVR(%)", "drop_%": "離脱率(%)",
        }), description="各ステップの到達数とコンバージョン率"),
    ]

    charts = [
        funnel_chart(
            name="ファネル",
            stages=funnel["step"].tolist(),
            counts=funnel["users"].astype(int).tolist(),
            description="ステップ別ユーザー数",
        ),
        bar_chart(
            name="ステップ間CVR",
            x=funnel["step"].tolist()[1:],
            y=funnel["step_conversion_%"].tolist()[1:],
            description="各ステップ間のコンバージョン率",
            x_label="ステップ", y_label="CVR (%)",
        ),
        bar_chart(
            name="ステップ別離脱率",
            x=funnel["step"].tolist()[1:],
            y=funnel["drop_%"].tolist()[1:],
            description="各ステップでの離脱率",
            x_label="ステップ", y_label="離脱率 (%)",
        ),
    ]

    plain = PlainExplanation(
        what_we_did=(
            f"ユーザーが {len(steps)} ステップのうちどこで脱落しているかを集計しました。"
            f"今回のモード: 『{mode}』 "
            + ("(ユーザーが順番通りに進んだ場合のみカウント。チェックアウトフロー等の設計済み導線向け)"
                if mode == "strict" else
                "(順序問わず各ステップに到達したユーザー数。Web ページなどの自由ナビ向け)")
            + "。各ステップの到達者数と転換率を算出し、最も離脱が多い箇所 (ボトルネック) を特定しています。"
        ),
        what_we_found=(
            f"入口 {n_top:,} 人 → 最終 {n_bottom:,} 人で全体CVRは {overall_cvr:.2f}%。"
            + (f"特に『{bottleneck['step']}』で {bottleneck['drop_%']:.1f}% が離脱しており、"
                "ここが最優先の改善ポイントです。" if bottleneck is not None else "")
        ),
        what_to_do=(
            "ボトルネックステップに対しては UI改善 / 文言変更 / 入力項目削減を A/B テストで検証してください。"
            "改善前後で『そのステップの転換率』をモニタリングするのがコツです。"
            "全体CVRが極端に低い場合は、トップオブファネル (集客) の質も同時に点検が必要。"
        ),
        caveats=make_assumption_caveat(report) or (
            "ファネル分析の前提は『ステップ順序が定義されていること』。"
            "順序が曖昧なら『strict』モードで誤った離脱率が出ます。"
            "明示的に順序を指定する場合は --funnel-order を使用してください。"
        ),
    )

    return AnalysisResult(
        analysis_type="funnel",
        summary={
            "headline": headline,
            "highlights": highlights,
            "recommendations": recommendations,
        },
        tables=tables,
        charts=charts,
        methodology=(
            f"モード: {mode}。ステップ順序は "
            + ("引数 --funnel-order で明示指定" if explicit_order else
                "時系列カラムの first-seen 順序" if date_col else "出現順")
            + "。"
            "Strict: 順序通り完了のみカウント。Relaxed: ステップ到達のみでカウント。"
            "ステップ間CVR・全体CVR・離脱率を算出し、最大離脱ステップをボトルネック判定。"
        ),
        plain_explanation=plain,
        glossary=get_glossary_subset([
            "ファネル", "ステップ間 CVR", "全体 CVR", "ボトルネック",
            "クロスセクション (cross_sectional)", "パネル (panel)",
        ]),
        metadata={
            "input_file": profile.input_path,
            "n_steps": len(steps),
            "n_top": n_top,
            "n_bottom": n_bottom,
            "overall_cvr": overall_cvr,
            "mode": mode,
            "explicit_order": explicit_order,
            "assumptions": report.to_dict(),
        },
    )
