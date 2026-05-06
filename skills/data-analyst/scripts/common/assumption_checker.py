"""Statistical assumption checker — runs before each playbook.

Checks: independence (via structure_detector), normality, homoscedasticity,
multicollinearity, sample-size adequacy. Returns an AssumptionReport that
playbooks consult before deciding on a method (or fall back to a robust one).
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any

import numpy as np
import pandas as pd

from .structure_detector import DataStructure, detect_structure


# Sample-size minimums per analysis type. Conservative; not a hard rule.
MIN_N_FOR_TYPE = {
    "rfm": 30,
    "ltv": 50,
    "retention": 50,
    "funnel": 30,
    "ab": 30,         # per arm
    "attribution": 100,
    "recommender": 50,
    "regression": 50,
    "content": 20,
    "growth": 100,
    "profile": 30,
    "cro": 1,
    "eda": 1,
}


@dataclass
class AssumptionReport:
    analysis_type: str
    structure: DataStructure
    independence_ok: bool
    independence_evidence: str
    normality_ok: bool | None = None
    normality_evidence: str = ""
    homoscedasticity_ok: bool | None = None
    homoscedasticity_evidence: str = ""
    multicollinearity_ok: bool | None = None
    multicollinearity_evidence: str = ""
    sample_size_adequate: bool = True
    sample_size_evidence: str = ""
    warnings: list[str] = field(default_factory=list)
    suggested_alternatives: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["structure"] = self.structure.to_dict()
        return d

    def has_violations(self) -> bool:
        return not all(
            v for v in [
                self.independence_ok,
                self.sample_size_adequate,
                self.normality_ok if self.normality_ok is not None else True,
                self.homoscedasticity_ok if self.homoscedasticity_ok is not None else True,
                self.multicollinearity_ok if self.multicollinearity_ok is not None else True,
            ]
        )

    def violation_summary(self) -> list[str]:
        out = []
        if not self.independence_ok:
            out.append(f"独立性違反: {self.independence_evidence}")
        if not self.sample_size_adequate:
            out.append(f"サンプル数不足: {self.sample_size_evidence}")
        if self.normality_ok is False:
            out.append(f"正規性違反: {self.normality_evidence}")
        if self.homoscedasticity_ok is False:
            out.append(f"等分散性違反: {self.homoscedasticity_evidence}")
        if self.multicollinearity_ok is False:
            out.append(f"多重共線性: {self.multicollinearity_evidence}")
        return out


# ── Individual checks ────────────────────────────────────────────────────


def _check_normality(values: np.ndarray, alpha: float = 0.05) -> tuple[bool, str]:
    """Shapiro-Wilk for n<5000, Anderson-Darling otherwise. Return (is_normal, evidence)."""
    from scipy import stats
    values = np.asarray(values, dtype=float)
    values = values[~np.isnan(values)]
    n = len(values)
    if n < 8:
        return True, f"n={n} は正規性検定に必要な最低数未満。スキップ (デフォルトTrue)"
    if values.std(ddof=1) == 0:
        return False, "全値が同一 (分散ゼロ)"
    if n <= 5000:
        stat, p = stats.shapiro(values)
        return p > alpha, f"Shapiro-Wilk W={stat:.3f}, p={p:.4f} (有意水準 {alpha})"
    # Anderson-Darling for large n
    result = stats.anderson(values, dist="norm")
    # Statistic > critical value at 5% → reject normality
    crit = result.critical_values[2]  # 5% level
    return result.statistic < crit, (
        f"Anderson-Darling stat={result.statistic:.3f}, "
        f"5% critical={crit:.3f}"
    )


def _check_homoscedasticity(groups: list[np.ndarray], alpha: float = 0.05) -> tuple[bool, str]:
    """Levene's test (robust to non-normality)."""
    from scipy import stats
    cleaned = [np.asarray(g, dtype=float)[~np.isnan(g)] for g in groups]
    cleaned = [g for g in cleaned if len(g) > 1]
    if len(cleaned) < 2:
        return True, "群が2つ未満。スキップ"
    stat, p = stats.levene(*cleaned, center="median")
    return p > alpha, f"Levene W={stat:.3f}, p={p:.4f}"


def _compute_vif(X: pd.DataFrame) -> pd.Series:
    """VIF for each column. Falls back to manual calc when statsmodels unavailable."""
    try:
        from statsmodels.stats.outliers_influence import variance_inflation_factor
    except ImportError:
        # Manual VIF: for each col, R² of regressing it on others
        from sklearn.linear_model import LinearRegression
        vifs = {}
        for col in X.columns:
            others = X.drop(columns=[col])
            y_col = X[col]
            if others.shape[1] == 0 or y_col.std() == 0:
                vifs[col] = 1.0
                continue
            r2 = LinearRegression().fit(others, y_col).score(others, y_col)
            vifs[col] = 1.0 / (1.0 - r2 + 1e-12)
        return pd.Series(vifs)
    # statsmodels path
    X_arr = X.values.astype(float)
    return pd.Series(
        {col: variance_inflation_factor(X_arr, i) for i, col in enumerate(X.columns)}
    )


def _check_multicollinearity(X: pd.DataFrame, threshold: float = 10.0
                              ) -> tuple[bool, str, dict[str, float]]:
    """Compute VIF; flag features with VIF > threshold."""
    if X.shape[1] < 2:
        return True, "特徴量1本のみ — 多重共線性なし", {}
    vifs = _compute_vif(X)
    high = vifs[vifs > threshold].sort_values(ascending=False)
    if high.empty:
        return True, f"全特徴量 VIF ≤ {threshold} (max={vifs.max():.2f})", vifs.to_dict()
    return False, (
        f"VIF > {threshold} の特徴量: "
        + ", ".join(f"{k}={v:.1f}" for k, v in high.head(5).items())
    ), vifs.to_dict()


def _check_sample_size(n: int, analysis_type: str, per_arm: bool = False) -> tuple[bool, str]:
    """Check whether n meets the per-analysis minimum."""
    minimum = MIN_N_FOR_TYPE.get(analysis_type, 30)
    label = "/群" if per_arm else ""
    if n >= minimum:
        return True, f"n={n}{label} ≥ {minimum} (最低基準)"
    return False, f"n={n}{label} < {minimum} (最低基準)。結果の信頼性に注意"


# ── Main entry point ─────────────────────────────────────────────────────


def check_assumptions(
    df: pd.DataFrame,
    profile,
    analysis_type: str,
    *,
    target: str | None = None,
    feature_cols: list[str] | None = None,
    feature_df: pd.DataFrame | None = None,
    groups: list[np.ndarray] | None = None,
    n_per_arm: int | None = None,
) -> AssumptionReport:
    """Run all applicable checks and return a single report.

    Caller passes whatever is relevant for their analysis:
    - target: name of dependent variable (regression / ab / ltv)
    - feature_cols: feature columns to check VIF (regression)
    - groups: list of arrays for between-group comparisons (ab)
    - n_per_arm: explicit per-arm sample size (ab)
    """
    structure = detect_structure(df, profile)
    independence_ok = structure.type == "cross_sectional"
    independence_evidence = structure.evidence

    report = AssumptionReport(
        analysis_type=analysis_type,
        structure=structure,
        independence_ok=independence_ok,
        independence_evidence=independence_evidence,
    )

    # Suggest alternatives based on structure
    if structure.type == "panel":
        report.suggested_alternatives["independence"] = (
            "Mixed Effects (statsmodels.MixedLM) / GEE / Fixed Effects"
        )
        report.warnings.append(
            "パネルデータです。古典手法は標準誤差が過小評価。"
            "Mixed Effects または Fixed Effects への切替を強く推奨"
        )
    elif structure.type == "time_series":
        report.suggested_alternatives["independence"] = (
            "ARIMA / Prophet / 状態空間モデル"
        )
        report.warnings.append(
            "時系列データです。残差自己相関により p値が不正確。"
            "時系列専用手法を推奨"
        )
    elif structure.type == "hierarchical":
        report.suggested_alternatives["independence"] = (
            "Multilevel / Mixed Effects モデル"
        )
        report.warnings.append(
            "階層構造データです。グループ内相関を考慮しないと標準誤差が過小"
        )

    # Sample size
    n = len(df) if n_per_arm is None else n_per_arm
    ok, evidence = _check_sample_size(n, analysis_type, per_arm=n_per_arm is not None)
    report.sample_size_adequate = ok
    report.sample_size_evidence = evidence
    if not ok:
        report.warnings.append(evidence)
        report.suggested_alternatives["sample_size"] = (
            "Bayesian methods / Bootstrap / 信頼区間ベースの推定 (検定よりも推定重視)"
        )

    # Normality + homoscedasticity (only when groups passed: A/B context)
    if groups is not None and len(groups) >= 2:
        # Check normality of each group
        normality_results = []
        for i, g in enumerate(groups):
            ok, ev = _check_normality(g)
            normality_results.append((ok, f"群{i+1}: {ev}"))
        all_normal = all(r[0] for r in normality_results)
        report.normality_ok = all_normal
        report.normality_evidence = " / ".join(r[1] for r in normality_results)
        if not all_normal:
            report.warnings.append(
                "正規性違反 — Welch's t-test の代わりに Mann-Whitney U 検定を推奨"
            )
            report.suggested_alternatives["normality"] = (
                "Mann-Whitney U test (scipy.stats.mannwhitneyu)"
            )

        # Homoscedasticity
        hsk, hev = _check_homoscedasticity(groups)
        report.homoscedasticity_ok = hsk
        report.homoscedasticity_evidence = hev
        if not hsk:
            report.warnings.append(
                "等分散性違反 — Welch's t-test (equal_var=False) を使用"
            )
            report.suggested_alternatives["homoscedasticity"] = "Welch's t-test (default)"

    # Multicollinearity (regression context)
    # Prefer feature_df if given (already-prepared X), else fall back to feature_cols
    X_for_vif: pd.DataFrame | None = None
    if feature_df is not None and feature_df.shape[1] >= 2:
        X_for_vif = feature_df.apply(pd.to_numeric, errors="coerce").dropna()
    elif feature_cols is not None and len(feature_cols) >= 2:
        cols_in_df = [c for c in feature_cols if c in df.columns]
        if len(cols_in_df) >= 2:
            X_for_vif = df[cols_in_df].apply(pd.to_numeric, errors="coerce").dropna()

    if X_for_vif is not None and len(X_for_vif) > 0:
        ok, ev, _ = _check_multicollinearity(X_for_vif)
        report.multicollinearity_ok = ok
        report.multicollinearity_evidence = ev
        if not ok:
            report.warnings.append(
                "多重共線性検出 — リッジ回帰 / PCA / 特徴量除去を推奨"
            )
            report.suggested_alternatives["multicollinearity"] = (
                "Ridge / Lasso / PCA / 高VIF特徴量の除去"
            )

    return report
