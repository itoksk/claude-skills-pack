"""Regression with assumption checks + automatic fallback to robust methods.

Workflow:
  1. Detect feature count: 1 → simple regression / 2+ → multiple regression
  2. Run assumption_checker (independence + multicollinearity + sample size)
  3. Train candidate models (linear, decision tree, random forest)
  4. Run residual diagnostics on the best linear model:
       - Durbin-Watson (residual autocorrelation)
       - Breusch-Pagan (heteroscedasticity)
       - Shapiro-Wilk on residuals (residual normality)
       - Cook's distance for influential outliers
  5. If linear assumptions violate, recommend Ridge / GLM / Robust regression
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeRegressor

from common.assumption_checker import check_assumptions
from common.chart_helpers import bar_chart, histogram_chart, scatter_chart
from common.plain_language import get_glossary_subset, make_assumption_caveat
from common.schema import AnalysisResult, KPI, PlainExplanation, Recommendation, Table


def _prepare(df: pd.DataFrame, profile, target: str
             ) -> tuple[pd.DataFrame, pd.Series, list[str], list[str]]:
    if target not in df.columns:
        raise ValueError(f"Target column '{target}' not in dataframe")
    work = df.dropna(subset=[target]).copy()

    user_col = profile.detected_keys.get("user_id_col")
    drop = [target]
    if user_col and user_col in work.columns:
        drop.append(user_col)

    X_raw = work.drop(columns=drop)
    y = pd.to_numeric(work[target], errors="coerce")
    mask = y.notna()
    X_raw, y = X_raw.loc[mask], y.loc[mask]

    for col in list(X_raw.columns):
        if X_raw[col].isna().mean() > 0.5 or X_raw[col].nunique() == len(X_raw):
            X_raw = X_raw.drop(columns=[col])

    cat_cols = [
        c for c in X_raw.columns
        if (X_raw[c].dtype == "object" or pd.api.types.is_categorical_dtype(X_raw[c]))
        and X_raw[c].nunique() <= 20
    ]
    drop_obj = [c for c in X_raw.columns
                if X_raw[c].dtype == "object" and c not in cat_cols]
    X_raw = X_raw.drop(columns=drop_obj)
    if cat_cols:
        X_raw = pd.get_dummies(X_raw, columns=cat_cols, drop_first=True)

    X = X_raw.apply(pd.to_numeric, errors="coerce")
    X = X.fillna(X.median(numeric_only=True))
    feature_names = X.columns.tolist()
    return X, y, feature_names, cat_cols


def _residual_diagnostics(model, X: pd.DataFrame, y: pd.Series) -> dict:
    """Run linear-model residual diagnostics."""
    pred = model.predict(X)
    residuals = y.values - pred
    n = len(residuals)

    diag: dict = {}

    # Durbin-Watson (autocorrelation)
    try:
        from statsmodels.stats.stattools import durbin_watson
        dw = float(durbin_watson(residuals))
    except ImportError:
        # Manual: dw = sum((e_t - e_{t-1})²) / sum(e²)
        dw_num = np.sum(np.diff(residuals) ** 2)
        dw_den = np.sum(residuals ** 2)
        dw = float(dw_num / dw_den) if dw_den > 0 else 2.0
    diag["durbin_watson"] = dw
    diag["autocorrelation_ok"] = 1.5 < dw < 2.5

    # Breusch-Pagan (heteroscedasticity)
    try:
        from statsmodels.stats.diagnostic import het_breuschpagan
        # X needs intercept for B-P; add one
        X_bp = np.column_stack([np.ones(len(X)), X.values])
        bp = het_breuschpagan(residuals, X_bp)
        # bp = (LM stat, LM p-value, F stat, F p-value)
        bp_p = float(bp[1])
        diag["breusch_pagan_p"] = bp_p
        diag["homoscedastic_ok"] = bp_p > 0.05
    except ImportError:
        diag["breusch_pagan_p"] = None
        diag["homoscedastic_ok"] = None

    # Residual normality (Shapiro)
    try:
        from scipy import stats
        if n <= 5000 and n >= 8:
            sw_stat, sw_p = stats.shapiro(residuals)
            diag["shapiro_p"] = float(sw_p)
            diag["residual_normal_ok"] = sw_p > 0.05
        else:
            diag["shapiro_p"] = None
            diag["residual_normal_ok"] = None
    except ImportError:
        diag["shapiro_p"] = None
        diag["residual_normal_ok"] = None

    # Cook's distance (influential observations)
    try:
        # Approximate Cook's via leverage * standardized residual²
        # h = X(X'X)^-1 X' diagonal
        X_arr = X.values.astype(float)
        XtX_inv = np.linalg.pinv(X_arr.T @ X_arr)
        leverage = np.einsum("ij,jk,ik->i", X_arr, XtX_inv, X_arr)
        sigma2 = np.var(residuals, ddof=X_arr.shape[1])
        if sigma2 > 0:
            std_resid = residuals / np.sqrt(sigma2 * (1 - np.clip(leverage, 0, 0.99)))
            cooks = (std_resid ** 2 / X_arr.shape[1]) * (leverage / (1 - np.clip(leverage, 0, 0.99)))
            n_influential = int(np.sum(cooks > 4 / n))
        else:
            n_influential = 0
        diag["n_influential"] = n_influential
        diag["influential_threshold"] = 4 / n
    except (np.linalg.LinAlgError, ValueError):
        diag["n_influential"] = None

    return diag


def _train_candidates(X_tr, X_te, y_tr, y_te) -> tuple[list[dict], dict]:
    candidates = [
        ("LinearRegression", LinearRegression()),
        ("Ridge (α=1.0)", Ridge(alpha=1.0)),
        ("DecisionTreeRegressor", DecisionTreeRegressor(max_depth=8, random_state=42)),
        ("RandomForestRegressor",
          RandomForestRegressor(n_estimators=100, random_state=42, n_jobs=-1)),
    ]
    metrics = []
    fitted = {}
    for name, m in candidates:
        m.fit(X_tr, y_tr)
        pred = m.predict(X_te)
        metrics.append({
            "model": name,
            "r2": float(r2_score(y_te, pred)),
            "mae": float(mean_absolute_error(y_te, pred)),
            "rmse": float(np.sqrt(mean_squared_error(y_te, pred))),
        })
        fitted[name] = m
    return metrics, fitted


def run(df: pd.DataFrame, profile, params: dict) -> AnalysisResult:
    target = params.get("target_col") or profile.detected_keys.get("target_col")
    if not target:
        raise ValueError("regression requires --target or a detected target_col")

    X, y, feature_names, cat_cols = _prepare(df, profile, target)
    if len(X) < 30 or X.shape[1] == 0:
        raise ValueError(f"Need 30+ rows and 1+ feature; got rows={len(X)} cols={X.shape[1]}")

    n_features = X.shape[1]
    regression_kind = "単回帰" if n_features == 1 else "重回帰"

    # ── Assumption checks ──────────────────────────────────────────────
    report = check_assumptions(
        df=df, profile=profile, analysis_type="regression",
        target=target,
        feature_df=X if n_features >= 2 else None,
    )

    # Train models
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=42)
    metrics, fitted = _train_candidates(X_tr, X_te, y_tr, y_te)
    metrics_df = pd.DataFrame(metrics).sort_values("r2", ascending=False).reset_index(drop=True)
    best_name = metrics_df.iloc[0]["model"]
    best_model = fitted[best_name]
    best_r2 = float(metrics_df.iloc[0]["r2"])

    # Residual diagnostics on the linear model (always)
    linear_model = fitted["LinearRegression"]
    diag = _residual_diagnostics(linear_model, X_te, y_te)

    # Feature importance / coefficients
    if hasattr(best_model, "feature_importances_"):
        importance = pd.DataFrame({
            "feature": feature_names,
            "importance": best_model.feature_importances_,
        }).sort_values("importance", ascending=False)
        impo_col = "importance"
    else:
        coefs = getattr(best_model, "coef_", np.zeros(len(feature_names)))
        importance = pd.DataFrame({
            "feature": feature_names,
            "coef": coefs,
        }).sort_values("coef", key=abs, ascending=False)
        impo_col = "coef"

    pred_te = best_model.predict(X_te)
    residuals = y_te.values - pred_te

    # ── Build report ───────────────────────────────────────────────────
    headline = KPI(
        name=f"R² ({best_name})",
        value=f"{best_r2:.3f}",
        change=f"{regression_kind} / 特徴量 {n_features} 本",
        direction="up" if best_r2 > 0.5 else "neutral",
    )

    highlights = [
        f"{regression_kind} (target={target}, features={n_features})",
        f"最良モデル: {best_name} (R² = {best_r2:.3f})",
        f"上位特徴量: {', '.join(importance['feature'].head(3).tolist())}",
        f"残差診断: DW={diag['durbin_watson']:.2f} "
            + (f"/ B-P p={diag['breusch_pagan_p']:.3f}" if diag.get("breusch_pagan_p") is not None else "")
            + (f" / Shapiro p={diag['shapiro_p']:.3f}" if diag.get("shapiro_p") is not None else ""),
    ]
    if report.warnings:
        highlights.append("⚠️ 前提検証警告: " + " / ".join(report.warnings))

    recommendations: list[Recommendation] = []
    if not report.independence_ok:
        recommendations.append(Recommendation(
            title="独立性違反 — モデル選択を見直し",
            rationale=f"{report.structure.type} データ。{report.suggested_alternatives.get('independence')}",
            priority="high",
        ))
    if report.multicollinearity_ok is False:
        recommendations.append(Recommendation(
            title="多重共線性 — Ridge / 特徴量除去",
            rationale=report.multicollinearity_evidence,
            priority="high",
        ))
    if diag.get("autocorrelation_ok") is False:
        recommendations.append(Recommendation(
            title="残差に自己相関 — 時系列モデル検討",
            rationale=f"Durbin-Watson = {diag['durbin_watson']:.2f} (1.5-2.5 が許容)。"
                        "残差が時系列依存している可能性。ARIMA / 状態空間モデルへ",
            priority="high",
        ))
    if diag.get("homoscedastic_ok") is False:
        recommendations.append(Recommendation(
            title="不均一分散 — ロバスト回帰 / 重み付き最小二乗",
            rationale=f"Breusch-Pagan p={diag['breusch_pagan_p']:.3f} < 0.05。"
                        "係数の標準誤差が誤っている。WLS / HC3 ロバスト標準誤差を推奨",
            priority="medium",
        ))
    if diag.get("residual_normal_ok") is False:
        recommendations.append(Recommendation(
            title="残差正規性違反 — 目的変数の変換 or GLM",
            rationale=f"Shapiro p={diag['shapiro_p']:.3f} < 0.05。"
                        "log変換 / Box-Cox / Gamma GLM を検討",
            priority="medium",
        ))
    if diag.get("n_influential", 0) and diag["n_influential"] > 0:
        recommendations.append(Recommendation(
            title=f"影響観測 {diag['n_influential']} 件あり",
            rationale=f"Cook's distance > {diag['influential_threshold']:.3f} の観測あり。"
                        "それらを精査し、必要なら除外して再学習",
            priority="medium",
        ))
    if best_r2 < 0.3 and not recommendations:
        recommendations.append(Recommendation(
            title="モデル精度が低い",
            rationale=f"R² {best_r2:.3f}。説明変数の追加・非線形項・交互作用を検討",
            priority="medium",
        ))
    if not recommendations:
        recommendations.append(Recommendation(
            title=f"{best_name} を採用候補に",
            rationale=f"R² {best_r2:.3f} で前提条件もクリア。本番投入の判断材料に",
            priority="medium",
        ))

    # Diagnostics table
    diag_df = pd.DataFrame([
        {"診断": "Durbin-Watson (自己相関)",
          "値": f"{diag['durbin_watson']:.3f}",
          "判定": "OK" if diag.get("autocorrelation_ok") else "違反",
          "基準": "1.5 ≤ DW ≤ 2.5"},
        {"診断": "Breusch-Pagan (等分散)",
          "値": f"{diag['breusch_pagan_p']:.3f}" if diag.get("breusch_pagan_p") is not None else "n/a",
          "判定": "OK" if diag.get("homoscedastic_ok") else "違反",
          "基準": "p > 0.05"},
        {"診断": "Shapiro-Wilk (残差正規性)",
          "値": f"{diag['shapiro_p']:.3f}" if diag.get("shapiro_p") is not None else "n/a",
          "判定": "OK" if diag.get("residual_normal_ok") else "違反",
          "基準": "p > 0.05"},
        {"診断": "影響観測 (Cook's d)",
          "値": str(diag.get("n_influential", "n/a")),
          "判定": "OK" if (diag.get("n_influential") or 0) == 0 else "要確認",
          "基準": f"d > {diag.get('influential_threshold', 0):.3f}"},
    ])

    # Assumption table
    assumption_df = pd.DataFrame([
        {"前提条件": "独立性",
          "判定": "OK" if report.independence_ok else "NG",
          "根拠": report.independence_evidence},
        {"前提条件": "サンプル数",
          "判定": "OK" if report.sample_size_adequate else "NG",
          "根拠": report.sample_size_evidence},
        {"前提条件": "多重共線性",
          "判定": "OK" if report.multicollinearity_ok else
                  ("NG" if report.multicollinearity_ok is False else "適用外"),
          "根拠": report.multicollinearity_evidence or "—"},
    ])

    tables = [
        Table(name="モデル比較", df=metrics_df.round(4),
              description="4モデルの性能 (R² / MAE / RMSE)"),
        Table(name="前提検証レポート", df=assumption_df,
              description="独立性 / サンプル数 / 多重共線性"),
        Table(name="残差診断", df=diag_df,
              description="線形モデルの仮定: 自己相関 / 等分散 / 残差正規性 / 影響観測"),
        Table(name="特徴量重要度", df=importance.head(20).round(4),
              description="最良モデルの特徴量寄与度（上位20件）"),
    ]

    charts = [
        bar_chart(
            name="モデル別 R²",
            x=metrics_df["model"].tolist(),
            y=metrics_df["r2"].tolist(),
            description="モデル比較",
            x_label="モデル", y_label="R²",
        ),
        bar_chart(
            name="特徴量重要度 (上位)",
            x=importance["feature"].head(15).tolist(),
            y=importance[impo_col].head(15).tolist(),
            description="最良モデルの特徴量寄与",
            x_label="特徴量", y_label=impo_col,
        ),
        scatter_chart(
            name="予測 vs 実測",
            x=y_te.tolist(),
            y=pred_te.tolist(),
            description="テストセットでの予測精度",
            x_label="実測", y_label="予測",
        ),
        histogram_chart(
            name="残差分布",
            values=residuals.tolist(),
            description="予測誤差の分布（正規分布に近いほど線形モデルの仮定が満たされている）",
            x_label="残差",
        ),
    ]

    plain = PlainExplanation(
        what_we_did=(
            f"『{target}』を、他の {n_features} 個の特徴量から予測する{regression_kind}を構築しました。"
            "線形回帰・Ridge・決定木・ランダムフォレストの4種類を比較し、最も精度の高いものを採用しています。"
            "さらに残差 (予測と実測のズレ) を統計的に診断し、モデルが信頼できるかを検査しました。"
        ),
        what_we_found=(
            f"最良モデルは {best_name} で、R²={best_r2:.3f}。"
            + ("『データの動きをよく説明できている』水準です。" if best_r2 > 0.7
                else "『そこそこ説明できる』水準です。" if best_r2 > 0.3
                else "『あまり説明できていない』水準です。特徴量の追加か非線形項の検討を。")
            + f" 重要な特徴量上位3つ: {', '.join(importance['feature'].head(3).tolist())}。"
        ),
        what_to_do=(
            "予測モデルとして使う場合は、新しいデータに対しても同じ精度が出るかを定期的に検証してください (drift 検出)。"
            "係数や特徴量重要度から、目的変数を動かしている要因を読み取り、施策設計に活かせます。"
            "ただし回帰は『同時に動いている』までを見るもの。原因と結果の関係は別途実験で確認を。"
        ),
        caveats=make_assumption_caveat(report) + (
            (" 残差診断で違反が検出されたため、推奨される代替手法 (時系列モデル / Ridge / GLM等) "
              "での再分析を勧めます。詳細は『推奨アクション』を参照。")
            if any([
                diag.get("autocorrelation_ok") is False,
                diag.get("homoscedastic_ok") is False,
                diag.get("residual_normal_ok") is False,
            ]) else ""
        ),
    )

    return AnalysisResult(
        analysis_type="regression",
        summary={
            "headline": headline,
            "highlights": highlights,
            "recommendations": recommendations,
        },
        tables=tables,
        charts=charts,
        methodology=(
            f"{regression_kind} (n_features={n_features})。"
            "20% ホールドアウトで Linear / Ridge / DecisionTree / RandomForest を比較。"
            "前提条件 (独立性 / 多重共線性 / サンプル数) を assumption_checker で、"
            "残差診断 (Durbin-Watson / Breusch-Pagan / Shapiro-Wilk / Cook's distance) を線形モデルで検査。"
            "違反検出時は GLM / Ridge / 時系列モデルへの切替を提案。"
        ),
        plain_explanation=plain,
        glossary=get_glossary_subset([
            "R²", "MAE", "RMSE", "残差", "Durbin-Watson", "Breusch-Pagan",
            "Cook's distance", "多重共線性 (multicollinearity)", "VIF",
            "クロスセクション (cross_sectional)", "パネル (panel)",
        ]),
        metadata={
            "input_file": profile.input_path,
            "target": target,
            "regression_kind": regression_kind,
            "n_features": n_features,
            "best_model": best_name,
            "r2": best_r2,
            "diagnostics": diag,
            "assumptions": report.to_dict(),
        },
    )
