"""Retention / churn analysis with proper survival statistics + Cox PH assumption check.

Workflow:
  1. Build user-level table (first/last active, tenure, churn flag)
  2. Cohort retention matrix
  3. Kaplan-Meier survival curve (with CI)
  4. Cox PH model + proportional hazards assumption test (Schoenfeld residuals)
  5. If PH assumption violated → recommend AFT or time-varying coefficient model
  6. Surface assumption violations
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from common.assumption_checker import check_assumptions
from common.chart_helpers import bar_chart, heatmap_chart, line_chart, survival_chart
from common.plain_language import get_glossary_subset, make_assumption_caveat
from common.schema import AnalysisResult, KPI, PlainExplanation, Recommendation, Table


def _build_user_table(df: pd.DataFrame, profile, churn_days: int) -> pd.DataFrame:
    user_col = profile.detected_keys["user_id_col"]
    date_col = profile.detected_keys["date_col"]
    if not (user_col and date_col):
        raise ValueError("retention requires user_id and date columns")

    work = df[[user_col, date_col]].copy()
    work[date_col] = pd.to_datetime(work[date_col], errors="coerce")
    work = work.dropna()
    if work.empty:
        raise ValueError("No valid user-date rows")

    snapshot = work[date_col].max()
    users = work.groupby(user_col).agg(
        first_active=(date_col, "min"),
        last_active=(date_col, "max"),
        n_events=(date_col, "count"),
    ).reset_index()
    users["days_since_last"] = (snapshot - users["last_active"]).dt.days
    users["tenure_days"] = (users["last_active"] - users["first_active"]).dt.days
    users["churned"] = (users["days_since_last"] > churn_days).astype(int)
    users["cohort"] = users["first_active"].dt.to_period("M").astype(str)
    return users


def _cohort_retention(users: pd.DataFrame, df: pd.DataFrame, profile) -> pd.DataFrame:
    user_col = profile.detected_keys["user_id_col"]
    date_col = profile.detected_keys["date_col"]
    work = df[[user_col, date_col]].copy()
    work[date_col] = pd.to_datetime(work[date_col], errors="coerce")
    work = work.dropna()
    work = work.merge(users[[user_col, "cohort", "first_active"]], on=user_col)
    work["activity_month"] = work[date_col].dt.to_period("M")
    work["cohort_period"] = pd.PeriodIndex(work["cohort"], freq="M")
    work["months_since"] = (work["activity_month"] - work["cohort_period"]).apply(lambda x: x.n)

    cohort_sizes = users.groupby("cohort")[user_col].nunique()
    pivot = (
        work.groupby(["cohort", "months_since"])[user_col].nunique().unstack(fill_value=0)
    )
    return pivot.div(cohort_sizes, axis=0).round(3).fillna(0) * 100


def _kaplan_meier(users: pd.DataFrame) -> pd.DataFrame:
    try:
        from lifelines import KaplanMeierFitter
    except ImportError:
        return pd.DataFrame()
    durations = users["tenure_days"].clip(lower=1)
    events = users["churned"]
    kmf = KaplanMeierFitter()
    kmf.fit(durations, event_observed=events)
    sf = kmf.survival_function_.reset_index()
    sf.columns = ["timeline", "survival"]
    ci = kmf.confidence_interval_.reset_index()
    ci.columns = ["timeline", "lower", "upper"]
    return sf.merge(ci, on="timeline")


def _cox_ph_with_assumption_check(users: pd.DataFrame
                                  ) -> tuple[pd.DataFrame, dict]:
    """Fit Cox PH and test the proportional-hazards assumption."""
    try:
        from lifelines import CoxPHFitter
        from lifelines.statistics import proportional_hazard_test
    except ImportError:
        return pd.DataFrame(), {"model": "skipped", "reason": "lifelines not installed"}

    if len(users) < 50 or users["churned"].nunique() < 2:
        return pd.DataFrame(), {"model": "skipped",
                                  "reason": "insufficient_data_or_no_variance"}

    cox_data = users[["tenure_days", "churned", "n_events"]].copy()
    cox_data["tenure_days"] = cox_data["tenure_days"].clip(lower=1)

    cph = CoxPHFitter(penalizer=0.01)
    try:
        cph.fit(cox_data, duration_col="tenure_days", event_col="churned")
    except Exception as exc:
        return pd.DataFrame(), {"model": "skipped", "reason": f"fit_failed: {exc}"}

    # Test proportional hazards via Schoenfeld residuals
    try:
        ph_test = proportional_hazard_test(cph, cox_data, time_transform="rank")
        ph_p_min = float(ph_test.summary["p"].min())
        ph_ok = ph_p_min > 0.05
    except Exception:
        ph_p_min = None
        ph_ok = None

    summary_df = cph.summary.reset_index().rename(columns={
        "covariate": "特徴量", "exp(coef)": "Hazard Ratio",
        "p": "p値",
    })

    metrics = {
        "model": "CoxPHFitter",
        "concordance": float(cph.concordance_index_),
        "n_features": cox_data.shape[1] - 2,
        "ph_assumption_p_min": ph_p_min,
        "ph_assumption_ok": ph_ok,
    }
    return summary_df, metrics


def _churn_prediction(users: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score
    from sklearn.preprocessing import StandardScaler

    if len(users) < 50 or users["churned"].nunique() < 2:
        return pd.DataFrame(), {"model": "skipped", "auc": None,
                                  "reason": "insufficient_data_or_no_variance"}

    X = users[["n_events", "tenure_days", "days_since_last"]].copy()
    y = users["churned"]
    Xs = StandardScaler().fit_transform(X)
    model = LogisticRegression(max_iter=200, class_weight="balanced").fit(Xs, y)
    proba = model.predict_proba(Xs)[:, 1]

    out = users.copy()
    out["churn_risk"] = (proba * 100).round(1)
    metrics = {
        "model": "LogisticRegression",
        "auc": float(roc_auc_score(y, proba)) if y.nunique() > 1 else None,
        "n_features": X.shape[1],
    }
    return out, metrics


def run(df: pd.DataFrame, profile, params: dict) -> AnalysisResult:
    user_col = profile.detected_keys["user_id_col"]
    churn_days = int(params.get("churn_days") or 30)

    # Assumption check
    report = check_assumptions(df=df, profile=profile, analysis_type="retention")

    users = _build_user_table(df, profile, churn_days)
    cohort = _cohort_retention(users, df, profile)
    survival = _kaplan_meier(users)
    cox_summary, cox_metrics = _cox_ph_with_assumption_check(users)
    risk_users, churn_metrics = _churn_prediction(users)

    n_users = len(users)
    n_churned = int(users["churned"].sum())
    churn_rate = n_churned / n_users * 100 if n_users else 0.0
    avg_tenure = float(users["tenure_days"].mean())

    headline = KPI(
        name="チャーン率",
        value=f"{churn_rate:.1f}%",
        change=f"非アクティブ {churn_days} 日超 = チャーン定義",
        direction="down" if churn_rate > 30 else "neutral",
    )

    highlights = [
        f"対象 {n_users:,} 人 / チャーン {n_churned:,} 人 ({churn_rate:.1f}%)",
        f"平均テニュア {avg_tenure:.0f} 日",
    ]
    if not cohort.empty:
        m1 = cohort.iloc[:, 1].mean() if cohort.shape[1] > 1 else 100
        m3 = cohort.iloc[:, 3].mean() if cohort.shape[1] > 3 else None
        highlights.append(f"1ヶ月後リテンション平均 {m1:.1f}%"
                           + (f" / 3ヶ月後 {m3:.1f}%" if m3 is not None else ""))
    if cox_metrics.get("model") == "CoxPHFitter":
        c = cox_metrics.get("concordance", 0.5)
        ph_ok = cox_metrics.get("ph_assumption_ok")
        ph_p = cox_metrics.get("ph_assumption_p_min")
        highlights.append(
            f"Cox PH モデル: concordance = {c:.3f} / "
            + (f"PH仮定 p={ph_p:.3f} ({'OK' if ph_ok else '違反'})" if ph_p is not None else "PH検定スキップ")
        )
    if report.warnings:
        highlights.append("⚠️ 前提検証警告: " + " / ".join(report.warnings))

    recommendations: list[Recommendation] = []
    if not report.independence_ok:
        recommendations.append(Recommendation(
            title="独立性違反 — 推奨手法への切替を検討",
            rationale=f"{report.structure.type} データ。{report.suggested_alternatives.get('independence', '')}",
            priority="high",
        ))
    if cox_metrics.get("ph_assumption_ok") is False:
        recommendations.append(Recommendation(
            title="Cox PH の比例ハザード仮定違反",
            rationale=f"Schoenfeld 残差検定 p={cox_metrics.get('ph_assumption_p_min'):.3f} < 0.05。"
                       "AFT (Accelerated Failure Time) モデルもしくは時変係数 Cox を推奨",
            priority="high",
        ))
    if churn_rate > 30:
        recommendations.append(Recommendation(
            title="高チャーン率に対する緊急介入",
            rationale=f"チャーン率 {churn_rate:.1f}% は事業継続性の観点で要警戒水準",
            priority="high",
        ))
    if not risk_users.empty:
        high_risk = risk_users[risk_users["churn_risk"] >= 70]
        if not high_risk.empty:
            recommendations.append(Recommendation(
                title="高リスク層へのリエンゲージキャンペーン",
                rationale=f"チャーン確率 70%+ の {len(high_risk)} 人を優先ターゲットに",
                priority="high",
            ))

    user_summary = users.head(50).copy()
    user_summary["first_active"] = user_summary["first_active"].dt.strftime("%Y-%m-%d")
    user_summary["last_active"] = user_summary["last_active"].dt.strftime("%Y-%m-%d")

    tables = [
        Table(name="ユーザーサマリ",
              df=user_summary.rename(columns={
                  "first_active": "初回アクティブ", "last_active": "最終アクティブ",
                  "tenure_days": "テニュア(日)", "n_events": "イベント数",
                  "days_since_last": "経過日数", "churned": "チャーン", "cohort": "コホート",
              }),
              description="先頭50人のユーザー活動サマリ"),
        Table(name="コホートリテンション(%)",
              df=cohort.reset_index() if not cohort.empty else pd.DataFrame(),
              description="獲得月別 × 経過月数の残存率"),
    ]
    if not cox_summary.empty:
        tables.append(Table(name="Cox PH モデル",
                             df=cox_summary[["特徴量", "coef", "Hazard Ratio", "p値"]].round(4),
                             description="特徴量別ハザード比 (HR > 1: チャーン促進 / HR < 1: 抑制)"))
    # Assumption summary
    cox_assumption = pd.DataFrame([
        {"前提条件": "独立性",
          "判定": "OK" if report.independence_ok else "NG",
          "根拠": report.independence_evidence},
        {"前提条件": "サンプル数",
          "判定": "OK" if report.sample_size_adequate else "NG",
          "根拠": report.sample_size_evidence},
        {"前提条件": "Cox PH 比例ハザード",
          "判定": "OK" if cox_metrics.get("ph_assumption_ok") else
                  ("NG" if cox_metrics.get("ph_assumption_ok") is False else "適用外"),
          "根拠": (f"Schoenfeld 残差検定 p_min={cox_metrics.get('ph_assumption_p_min'):.3f}"
                    if cox_metrics.get("ph_assumption_p_min") is not None else "—")},
    ])
    tables.append(Table(name="前提検証",
                         df=cox_assumption,
                         description="独立性 / サンプル数 / 比例ハザード仮定"))

    if not risk_users.empty:
        risk_top = risk_users.nlargest(30, "churn_risk")[
            [user_col, "tenure_days", "days_since_last", "n_events", "churn_risk"]
        ].rename(columns={
            "tenure_days": "テニュア(日)", "days_since_last": "経過日数",
            "n_events": "イベント数", "churn_risk": "チャーン確率(%)",
        })
        tables.append(Table(name="チャーン高リスクユーザー", df=risk_top,
                             description="ロジスティック回帰によるチャーン確率上位"))

    charts = []
    if not cohort.empty and cohort.shape[1] > 1:
        charts.append(heatmap_chart(
            name="コホートリテンション",
            matrix=cohort.values.tolist(),
            x_labels=[f"M{c}" for c in cohort.columns],
            y_labels=cohort.index.tolist(),
            description="獲得月コホート別リテンション率",
        ))
    if not survival.empty:
        charts.append(survival_chart(
            name="生存曲線 (Kaplan-Meier)",
            time_points=survival["timeline"].tolist(),
            survival=survival["survival"].tolist(),
            confidence_lower=survival["lower"].tolist(),
            confidence_upper=survival["upper"].tolist(),
            description="信頼区間付き生存関数",
        ))
    cohort_size_series = users.groupby("cohort").size()
    if not cohort_size_series.empty:
        charts.append(bar_chart(
            name="コホート規模",
            x=cohort_size_series.index.tolist(),
            y=cohort_size_series.values.tolist(),
            description="獲得月別の新規ユーザー数",
            x_label="コホート", y_label="ユーザー数",
        ))

    plain = PlainExplanation(
        what_we_did=(
            f"ユーザーが時間とともにどれだけ残っているか (リテンション)、いつ離脱するか (チャーン) を分析しました。"
            f"『最終アクティブから {churn_days} 日以上経過』をチャーン定義として、"
            "獲得月別のコホート残存率、Kaplan-Meier 生存曲線、Cox PH モデルで離脱要因を見ています。"
        ),
        what_we_found=(
            f"全 {n_users:,} 人のうち {n_churned:,} 人 ({churn_rate:.1f}%) がチャーン状態。"
            f"平均テニュア (在籍期間) は {avg_tenure:.0f} 日です。"
            "コホート別リテンション・生存曲線で、どの世代がいつ離脱しているかが視覚的に分かります。"
        ),
        what_to_do=(
            "離脱リスク 70% 以上の高リスクユーザーをまずターゲットに、"
            "メール・クーポン・再エンゲージ施策を打ちます。"
            "コホート別の離脱パターンを見ると、特定獲得月のユーザーが早期離脱しているなら "
            "『獲得チャネルや初期体験』を点検する価値があります。"
        ),
        caveats=make_assumption_caveat(report) + (
            (" Cox PH の比例ハザード仮定が違反しています。係数の解釈は単純化されたもので、"
              "より正確には AFT モデルや時変係数 Cox を使ってください。")
            if cox_metrics.get("ph_assumption_ok") is False else ""
        ),
    )

    return AnalysisResult(
        analysis_type="retention",
        summary={
            "headline": headline,
            "highlights": highlights,
            "recommendations": recommendations,
        },
        tables=tables,
        charts=charts,
        methodology=(
            f"チャーン定義: 最終活動から {churn_days} 日超非アクティブ。"
            "獲得月コホートのリテンション pivot、Kaplan-Meier 生存推定、"
            "Cox PH + Schoenfeld 残差による比例ハザード仮定検定、"
            "ロジスティック回帰でチャーン確率推定。"
            "PH仮定違反時は AFT / 時変係数モデルを推奨。"
        ),
        plain_explanation=plain,
        glossary=get_glossary_subset([
            "コホート", "リテンション率", "Kaplan-Meier 生存曲線", "Cox PH モデル",
            "Hazard Ratio (HR)", "比例ハザード仮定",
            "クロスセクション (cross_sectional)", "パネル (panel)",
        ]),
        metadata={
            "input_file": profile.input_path,
            "n_users": n_users,
            "churn_rate": churn_rate,
            "churn_definition_days": churn_days,
            "cox": cox_metrics,
            "logistic": churn_metrics,
            "assumptions": report.to_dict(),
        },
    )
