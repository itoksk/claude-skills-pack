"""A/B testing analyzer with assumption checks + automatic test selection.

Workflow:
  1. Detect outcome type (binary vs continuous)
  2. Run assumption_checker (independence / normality / homoscedasticity / sample size)
  3. Pick the right test:
       - binary outcome   → two-proportion z-test
       - continuous + normality OK + variance OK → Student's t-test
       - continuous + normality OK + variance differ → Welch's t-test
       - continuous + non-normal → Mann-Whitney U (rank-based)
  4. Compute effect size, 95% CI, post-hoc power
  5. Surface assumption violations in the report
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from common.assumption_checker import check_assumptions
from common.chart_helpers import bar_chart, box_chart
from common.plain_language import (
    confidence_phrase, effect_size_phrase, get_glossary_subset,
    make_assumption_caveat, power_phrase,
)
from common.schema import AnalysisResult, KPI, PlainExplanation, Recommendation, Table


def _pick_outcome_col(df: pd.DataFrame, profile) -> str:
    variant = profile.detected_keys["variant_col"]
    user_id = profile.detected_keys["user_id_col"]
    target = profile.detected_keys["target_col"]
    if target and target not in (variant, user_id):
        return target
    for c in profile.columns:
        if c.role in ("numeric", "binary") and c.name not in (variant, user_id):
            return c.name
    raise ValueError("Could not identify an outcome column for A/B test")


def _proportion_test(control: np.ndarray, treatment: np.ndarray) -> dict:
    n_c, n_t = len(control), len(treatment)
    p_c, p_t = float(control.mean()), float(treatment.mean())
    p_pool = (control.sum() + treatment.sum()) / (n_c + n_t)
    se = np.sqrt(p_pool * (1 - p_pool) * (1 / n_c + 1 / n_t))
    z = (p_t - p_c) / se if se > 0 else 0.0
    p_value = 2 * (1 - stats.norm.cdf(abs(z)))
    lift = (p_t - p_c) / p_c * 100 if p_c > 0 else 0.0
    se_diff = np.sqrt(p_c * (1 - p_c) / n_c + p_t * (1 - p_t) / n_t)
    ci_low = (p_t - p_c) - 1.96 * se_diff
    ci_high = (p_t - p_c) + 1.96 * se_diff

    # Cohen's h for binary effect size
    phi_c = 2 * np.arcsin(np.sqrt(p_c))
    phi_t = 2 * np.arcsin(np.sqrt(p_t))
    cohens_h = phi_t - phi_c

    return {
        "test": "Two-proportion z-test",
        "control_mean": p_c, "treatment_mean": p_t,
        "diff": p_t - p_c, "lift_%": lift,
        "ci_95": (float(ci_low), float(ci_high)),
        "p_value": float(p_value), "z": float(z),
        "effect_size": float(cohens_h), "effect_size_name": "Cohen's h",
        "n_control": n_c, "n_treatment": n_t,
    }


def _t_test(control: np.ndarray, treatment: np.ndarray, *, equal_var: bool) -> dict:
    n_c, n_t = len(control), len(treatment)
    mean_c, mean_t = float(control.mean()), float(treatment.mean())
    t_stat, p_value = stats.ttest_ind(control, treatment, equal_var=equal_var)
    pooled_sd = np.sqrt(
        ((n_c - 1) * control.var(ddof=1) + (n_t - 1) * treatment.var(ddof=1))
        / (n_c + n_t - 2)
    )
    cohens_d = (mean_t - mean_c) / pooled_sd if pooled_sd > 0 else 0.0
    lift = (mean_t - mean_c) / mean_c * 100 if mean_c != 0 else 0.0
    se_diff = np.sqrt(control.var(ddof=1) / n_c + treatment.var(ddof=1) / n_t)
    ci_low = (mean_t - mean_c) - 1.96 * se_diff
    ci_high = (mean_t - mean_c) + 1.96 * se_diff
    return {
        "test": "Student's t-test" if equal_var else "Welch's t-test",
        "control_mean": mean_c, "treatment_mean": mean_t,
        "diff": mean_t - mean_c, "lift_%": lift,
        "ci_95": (float(ci_low), float(ci_high)),
        "p_value": float(p_value), "t": float(t_stat),
        "effect_size": float(cohens_d), "effect_size_name": "Cohen's d",
        "n_control": n_c, "n_treatment": n_t,
    }


def _mann_whitney(control: np.ndarray, treatment: np.ndarray) -> dict:
    """Rank-based, non-parametric. Robust to non-normal distributions."""
    n_c, n_t = len(control), len(treatment)
    median_c, median_t = float(np.median(control)), float(np.median(treatment))
    u_stat, p_value = stats.mannwhitneyu(treatment, control, alternative="two-sided")

    # Rank-biserial correlation as effect size (- 1 to 1)
    rb = 1 - (2 * u_stat) / (n_c * n_t)

    # Approximate CI for median difference via Hodges-Lehmann
    diffs = (treatment[:, None] - control[None, :]).flatten()
    diffs.sort()
    if len(diffs) > 30:
        # Conservative normal approximation
        c = 1.96 * np.sqrt(n_c * n_t * (n_c + n_t + 1) / 12)
        idx_low = int(max(0, (len(diffs) - c) / 2))
        idx_high = int(min(len(diffs) - 1, (len(diffs) + c) / 2))
        ci = (float(diffs[idx_low]), float(diffs[idx_high]))
    else:
        ci = (float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5)))

    lift = (median_t - median_c) / abs(median_c) * 100 if median_c != 0 else 0.0
    return {
        "test": "Mann-Whitney U test (non-parametric)",
        "control_mean": median_c, "treatment_mean": median_t,  # using median
        "diff": median_t - median_c, "lift_%": lift,
        "ci_95": ci,
        "p_value": float(p_value), "u": float(u_stat),
        "effect_size": float(rb), "effect_size_name": "Rank-biserial r",
        "n_control": n_c, "n_treatment": n_t,
    }


def _post_hoc_power(effect_size: float, n_per_arm: int, alpha: float = 0.05) -> float:
    """Approximate two-sided post-hoc power for Cohen's d-like effect."""
    if n_per_arm < 2:
        return 0.0
    # Non-centrality parameter for two-sample test
    ncp = abs(effect_size) * np.sqrt(n_per_arm / 2)
    crit = stats.norm.ppf(1 - alpha / 2)
    power = (
        stats.norm.cdf(ncp - crit) + stats.norm.cdf(-ncp - crit)
    )
    return float(min(max(power, 0.0), 1.0))


def _interpret_effect(name: str, value: float) -> str:
    a = abs(value)
    if name in ("Cohen's d", "Cohen's h"):
        if a < 0.2:
            return "ほぼなし"
        if a < 0.5:
            return "小"
        if a < 0.8:
            return "中"
        return "大"
    if name == "Rank-biserial r":
        if a < 0.1:
            return "ほぼなし"
        if a < 0.3:
            return "小"
        if a < 0.5:
            return "中"
        return "大"
    return "不明"


def run(df: pd.DataFrame, profile, params: dict) -> AnalysisResult:
    variant_col = profile.detected_keys["variant_col"]
    if not variant_col:
        raise ValueError("ab requires a variant/treatment column")

    outcome_col = _pick_outcome_col(df, profile)
    work = df[[variant_col, outcome_col]].dropna()
    variants = work[variant_col].unique()
    if len(variants) < 2:
        raise ValueError(f"Need 2+ variants, found {len(variants)}: {variants}")
    if len(variants) > 2:
        top = work[variant_col].value_counts().nlargest(2).index.tolist()
        work = work[work[variant_col].isin(top)]
        variants = top

    control_name, treatment_name = variants[0], variants[1]
    control = work.loc[work[variant_col] == control_name, outcome_col].values.astype(float)
    treatment = work.loc[work[variant_col] == treatment_name, outcome_col].values.astype(float)

    is_binary = set(np.unique(np.concatenate([control, treatment]))) <= {0.0, 1.0}

    # Run assumption checks (binary skips normality)
    report = check_assumptions(
        df=work, profile=profile, analysis_type="ab",
        target=outcome_col,
        groups=None if is_binary else [control, treatment],
        n_per_arm=min(len(control), len(treatment)),
    )

    # Pick the test
    if is_binary:
        result = _proportion_test(control.astype(int), treatment.astype(int))
        method_note = "Binary outcome → Two-proportion z-test"
    else:
        normal_ok = report.normality_ok is None or report.normality_ok
        var_equal = report.homoscedasticity_ok is None or report.homoscedasticity_ok
        if normal_ok and var_equal:
            result = _t_test(control, treatment, equal_var=True)
            method_note = "Continuous + normality OK + 等分散 → Student's t-test"
        elif normal_ok and not var_equal:
            result = _t_test(control, treatment, equal_var=False)
            method_note = "Continuous + normality OK + 不等分散 → Welch's t-test"
        else:
            result = _mann_whitney(control, treatment)
            method_note = "正規性違反のため Mann-Whitney U に切替"

    # Post-hoc power
    power = _post_hoc_power(
        result["effect_size"],
        n_per_arm=min(result["n_control"], result["n_treatment"]),
    )

    significant = result["p_value"] < 0.05
    direction = "up" if result["diff"] > 0 else "down" if result["diff"] < 0 else "neutral"

    headline = KPI(
        name="リフト",
        value=f"{result['lift_%']:+.2f}%",
        change=f"p = {result['p_value']:.4f}  ({'有意' if significant else 'n.s.'}) / power = {power:.2f}",
        direction=direction if significant else "neutral",
    )

    highlights = [
        f"使用した検定: **{result['test']}**",
        f"対照群 ({control_name}): n={result['n_control']:,} / {result['control_mean']:.4f}",
        f"処置群 ({treatment_name}): n={result['n_treatment']:,} / {result['treatment_mean']:.4f}",
        f"差 {result['diff']:+.4f}（95%CI {result['ci_95'][0]:+.4f} 〜 {result['ci_95'][1]:+.4f}）",
        f"効果量 {result['effect_size_name']} = {result['effect_size']:.3f} "
        f"({_interpret_effect(result['effect_size_name'], result['effect_size'])})",
        f"検出力 (post-hoc): {power:.2f}",
    ]
    if report.warnings:
        highlights.append("⚠️ 前提検証警告: " + " / ".join(report.warnings))

    recommendations: list[Recommendation] = []
    if not report.independence_ok:
        recommendations.append(Recommendation(
            title="独立性違反 — 推奨手法への切替を検討",
            rationale=f"データ構造: {report.structure.type}。{report.suggested_alternatives.get('independence', '専用手法へ')}",
            priority="high",
        ))
    if significant and result["diff"] > 0:
        recommendations.append(Recommendation(
            title=f"処置群 ({treatment_name}) の本番展開を推奨",
            rationale=f"統計的有意なリフト {result['lift_%']:+.2f}% (p={result['p_value']:.4f}, power={power:.2f})",
            priority="high",
        ))
    elif significant and result["diff"] < 0:
        recommendations.append(Recommendation(
            title=f"処置群 ({treatment_name}) の停止を推奨",
            rationale=f"統計的有意な悪化 {result['lift_%']:+.2f}% (p={result['p_value']:.4f})",
            priority="high",
        ))
    elif power < 0.8:
        recommendations.append(Recommendation(
            title="検出力不足 — サンプル数を増やす",
            rationale=f"検出力 {power:.2f} は標準的な 0.80 を下回る。"
                       "「効果なし」と「サンプル不足」の区別が困難。サンプル増 or 効果量 > {abs(result['effect_size']):.2f} の真の効果を仮定したパワー分析が必要",
            priority="medium",
        ))
    else:
        recommendations.append(Recommendation(
            title="差は有意でない (十分な検出力あり)",
            rationale=f"power={power:.2f} で p={result['p_value']:.4f}。実質的に効果なしと判断可能",
            priority="low",
        ))

    summary_df = pd.DataFrame([
        {"指標": "検定", "値": result["test"]},
        {"指標": "選択理由", "値": method_note},
        {"指標": "対照群", "値": f"{control_name} (n={result['n_control']:,})"},
        {"指標": "処置群", "値": f"{treatment_name} (n={result['n_treatment']:,})"},
        {"指標": "対照 平均/中央", "値": f"{result['control_mean']:.4f}"},
        {"指標": "処置 平均/中央", "値": f"{result['treatment_mean']:.4f}"},
        {"指標": "差", "値": f"{result['diff']:+.4f}"},
        {"指標": "リフト", "値": f"{result['lift_%']:+.2f}%"},
        {"指標": "95% CI", "値": f"[{result['ci_95'][0]:+.4f}, {result['ci_95'][1]:+.4f}]"},
        {"指標": "p値", "値": f"{result['p_value']:.4f}"},
        {"指標": "効果量", "値": f"{result['effect_size_name']} = {result['effect_size']:.3f} "
                                f"({_interpret_effect(result['effect_size_name'], result['effect_size'])})"},
        {"指標": "検出力 (post-hoc)", "値": f"{power:.2f}"},
        {"指標": "判定", "値": "有意" if significant else "有意でない"},
    ])

    # Assumption check table
    assumption_df = pd.DataFrame([
        {"前提条件": "独立性", "判定": "OK" if report.independence_ok else "NG",
          "根拠": report.independence_evidence},
        {"前提条件": "サンプル数", "判定": "OK" if report.sample_size_adequate else "NG",
          "根拠": report.sample_size_evidence},
        {"前提条件": "正規性", "判定": "OK" if report.normality_ok else
                                       ("NG" if report.normality_ok is False else "適用外"),
          "根拠": report.normality_evidence or "binary outcome のため検査不要"},
        {"前提条件": "等分散性", "判定": "OK" if report.homoscedasticity_ok else
                                         ("NG" if report.homoscedasticity_ok is False else "適用外"),
          "根拠": report.homoscedasticity_evidence or "—"},
    ])

    tables = [
        Table(name="検定結果", df=summary_df, description="A/B test の統計サマリ"),
        Table(name="前提検証レポート", df=assumption_df,
              description="独立性 / 正規性 / 等分散性 / サンプル数の評価"),
    ]

    charts = [
        bar_chart(
            name="群別 平均/中央値",
            x=[str(control_name), str(treatment_name)],
            y=[result["control_mean"], result["treatment_mean"]],
            description="対照群と処置群の代表値比較",
            x_label="群", y_label=outcome_col,
        ),
    ]
    if not is_binary:
        charts.append(box_chart(
            name="群別分布",
            groups={
                str(control_name): control.tolist(),
                str(treatment_name): treatment.tolist(),
            },
            description="ボックスプロット (中央値・四分位)",
            y_label=outcome_col,
        ))

    plain_did = (
        "対照群 (今のまま) と処置群 (新しい施策を当てた人たち) の結果を比較し、"
        "差が偶然なのか・本物なのかを統計的に検定しました。"
        f"今回は『{method_note}』のロジックで、最も適した検定方法を自動選択しています。"
    )
    direction_word = "プラスの差" if result["diff"] > 0 else ("マイナスの差" if result["diff"] < 0 else "差なし")
    plain_found = (
        f"処置群は対照群に対して {direction_word} ({result['lift_%']:+.2f}%) を示しました。"
        f"統計的判定: {confidence_phrase(result['p_value'])}。"
        f"差の大きさ: {effect_size_phrase(result['effect_size_name'], result['effect_size'])}。"
        f"{power_phrase(power)}。"
    )
    if significant and result["diff"] > 0:
        plain_to_do = "処置群が良い結果を出しているので、本番展開を推奨。展開後は再度効果が出るかをモニタリング。"
    elif significant and result["diff"] < 0:
        plain_to_do = "処置群が悪化しています。本番投入は避け、原因を分析して仮説を作り直してください。"
    elif power < 0.8:
        plain_to_do = "差を検出できなかったのは、本当に差がないのか、サンプルが足りないのかを判断できません。サンプル数を増やすか、効果量の事前見積もりを精緻化してから再実験を。"
    else:
        plain_to_do = "差は実質的にないと結論できます。別の改善仮説を試してください。"

    plain = PlainExplanation(
        what_we_did=plain_did,
        what_we_found=plain_found,
        what_to_do=plain_to_do,
        caveats=make_assumption_caveat(report) or (
            "A/Bテストの大原則: ランダム割り付け (各ユーザーをランダムに群分け) ができていなければ "
            "差の解釈は信用できません。割り付けバイアスがないかも別途確認してください。"
        ),
    )

    glossary_terms = ["p値", "信頼区間 (95% CI)", "効果量", "検出力 (power)"]
    if is_binary:
        glossary_terms += ["two-proportion z-test", "Cohen's h"]
    else:
        glossary_terms += ["t検定", "Welch's t-test", "Cohen's d", "Shapiro-Wilk", "Levene's test"]
        if "Mann-Whitney" in result["test"]:
            glossary_terms.append("Mann-Whitney U test")

    return AnalysisResult(
        analysis_type="ab",
        summary={
            "headline": headline,
            "highlights": highlights,
            "recommendations": recommendations,
        },
        tables=tables,
        charts=charts,
        methodology=(
            f"二群比較。{method_note}。"
            "前提条件 (独立性 / 正規性 / 等分散性 / サンプル数) を Shapiro-Wilk・Levene・"
            "structure_detector で自動検査し、違反時は適切な代替手法に切替。"
            "効果量と post-hoc power を併報。"
        ),
        plain_explanation=plain,
        glossary=get_glossary_subset(glossary_terms),
        metadata={
            "input_file": profile.input_path,
            "outcome": outcome_col,
            "control": str(control_name),
            "treatment": str(treatment_name),
            "result": {k: v for k, v in result.items() if k != "ci_95"} | {
                "ci_low": result["ci_95"][0], "ci_high": result["ci_95"][1],
            },
            "power": power,
            "assumptions": report.to_dict(),
        },
    )
