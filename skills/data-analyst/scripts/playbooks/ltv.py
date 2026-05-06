"""LTV prediction with proper probabilistic model preference.

Workflow:
  1. Build per-customer feature table (RFM + tenure)
  2. If lifetimes is available → use BG/NBD + Gamma-Gamma (the proper LTV model
     for non-contractual settings: separates purchase frequency from monetary value).
  3. Otherwise → fall back to log-transformed regression (linear + RandomForest)
     with assumption checks. Plain linear on raw LTV is biased because LTV is
     heavy-tailed.
  4. Surface assumption violations and the heavy-tailed-distribution warning.
"""
from __future__ import annotations

from datetime import datetime
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split

from common.assumption_checker import check_assumptions
from common.chart_helpers import bar_chart, histogram_chart, scatter_chart
from common.plain_language import get_glossary_subset, make_assumption_caveat
from common.schema import AnalysisResult, KPI, PlainExplanation, Recommendation, Table


def _build_features(df: pd.DataFrame, profile, feature_window_days: int = 90) -> pd.DataFrame:
    user_col = profile.detected_keys["user_id_col"]
    date_col = profile.detected_keys["date_col"]
    amount_col = profile.detected_keys["amount_col"]
    if not (user_col and date_col and amount_col):
        raise ValueError("LTV requires user_id, date, amount columns")

    work = df[[user_col, date_col, amount_col]].copy()
    work[date_col] = pd.to_datetime(work[date_col], errors="coerce")
    work[amount_col] = pd.to_numeric(work[amount_col], errors="coerce")
    work = work.dropna()
    if work.empty:
        raise ValueError("No valid transaction rows after cleaning")

    cutoff = work[date_col].max() - pd.Timedelta(days=feature_window_days)
    obs = work[work[date_col] < cutoff]
    target = work[work[date_col] >= cutoff]
    if obs.empty or target.empty:
        obs = work
        target = work

    snapshot = obs[date_col].max() + pd.Timedelta(days=1)
    features = obs.groupby(user_col).agg(
        recency=(date_col, lambda x: (snapshot - x.max()).days),
        frequency=(date_col, "count"),
        monetary=(amount_col, "sum"),
        avg_order_value=(amount_col, "mean"),
        max_order_value=(amount_col, "max"),
        tenure_days=(date_col, lambda x: (x.max() - x.min()).days + 1),
    ).reset_index()
    features["avg_days_between"] = features["tenure_days"] / features["frequency"].clip(lower=1)

    target_ltv = target.groupby(user_col).agg(future_ltv=(amount_col, "sum")).reset_index()
    merged = features.merge(target_ltv, on=user_col, how="left")
    merged["future_ltv"] = merged["future_ltv"].fillna(0)
    return merged


def _try_bgnbd_gammagamma(df: pd.DataFrame, profile, prediction_days: int = 90
                          ) -> tuple[pd.DataFrame, dict] | None:
    """Use BG/NBD + Gamma-Gamma if lifetimes is installed."""
    try:
        from lifetimes import BetaGeoFitter, GammaGammaFitter
        from lifetimes.utils import summary_data_from_transaction_data
    except ImportError:
        return None

    user_col = profile.detected_keys["user_id_col"]
    date_col = profile.detected_keys["date_col"]
    amount_col = profile.detected_keys["amount_col"]

    work = df[[user_col, date_col, amount_col]].copy()
    work[date_col] = pd.to_datetime(work[date_col], errors="coerce")
    work[amount_col] = pd.to_numeric(work[amount_col], errors="coerce")
    work = work.dropna()
    work = work[work[amount_col] > 0]
    if len(work) < 50:
        return None

    summary = summary_data_from_transaction_data(
        work, customer_id_col=user_col, datetime_col=date_col,
        monetary_value_col=amount_col,
    )
    # Only customers with monetary value > 0 and frequency > 0 work in Gamma-Gamma
    repeat = summary[summary["frequency"] > 0]
    if len(repeat) < 30:
        return None

    bgf = BetaGeoFitter(penalizer_coef=0.001)
    try:
        bgf.fit(summary["frequency"], summary["recency"], summary["T"])
    except Exception:
        return None

    summary["predicted_purchases"] = bgf.conditional_expected_number_of_purchases_up_to_time(
        prediction_days, summary["frequency"], summary["recency"], summary["T"],
    ).fillna(0)

    # Gamma-Gamma needs Pearson correlation between frequency and monetary < threshold
    corr = repeat[["frequency", "monetary_value"]].corr().iloc[0, 1]
    if abs(corr) > 0.5:
        # High correlation → Gamma-Gamma assumption violated
        summary["predicted_avg_value"] = repeat["monetary_value"].mean()
    else:
        ggf = GammaGammaFitter(penalizer_coef=0.001)
        try:
            ggf.fit(repeat["frequency"], repeat["monetary_value"])
            summary["predicted_avg_value"] = ggf.conditional_expected_average_profit(
                summary["frequency"], summary["monetary_value"],
            ).fillna(repeat["monetary_value"].mean())
        except Exception:
            summary["predicted_avg_value"] = repeat["monetary_value"].mean()

    summary["predicted_ltv"] = (summary["predicted_purchases"] * summary["predicted_avg_value"]).fillna(0)
    summary = summary.reset_index().rename(columns={"customer_id": user_col})

    metrics = {
        "model": "BG/NBD + Gamma-Gamma (probabilistic LTV)",
        "freq_monetary_corr": float(corr),
        "n_customers": int(len(summary)),
        "n_repeat_customers": int(len(repeat)),
        "prediction_horizon_days": prediction_days,
        "gamma_gamma_used": abs(corr) <= 0.5,
    }
    return summary, metrics


def _train_log_models(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Log-transformed regression on heavy-tailed LTV."""
    feature_cols = ["recency", "frequency", "monetary", "avg_order_value",
                    "max_order_value", "tenure_days", "avg_days_between"]
    X = df[feature_cols]
    y = df["future_ltv"]

    # Log1p transform to tame heavy tail
    y_log = np.log1p(y.clip(lower=0))

    if len(df) < 30 or y_log.std() == 0:
        model = LinearRegression().fit(X, y_log)
        preds_log = model.predict(X)
        preds_raw = np.clip(np.expm1(preds_log), a_min=0, a_max=None)
        df = df.copy()
        df["predicted_ltv"] = preds_raw
        return df, {
            "model": "LinearRegression (log-target, n<30 fallback)",
            "r2_log": float(r2_score(y_log, preds_log)) if y_log.std() > 0 else 0.0,
            "mae_raw": float(mean_absolute_error(y, preds_raw)),
        }

    X_tr, X_te, yL_tr, yL_te = train_test_split(X, y_log, test_size=0.2, random_state=42)
    lr = LinearRegression().fit(X_tr, yL_tr)
    rf = RandomForestRegressor(n_estimators=100, random_state=42, n_jobs=-1).fit(X_tr, yL_tr)

    pred_lr_te = lr.predict(X_te)
    pred_rf_te = rf.predict(X_te)
    r2_lr = float(r2_score(yL_te, pred_lr_te))
    r2_rf = float(r2_score(yL_te, pred_rf_te))

    if r2_rf >= r2_lr:
        winner, name, r2 = rf, "RandomForestRegressor (log-target)", r2_rf
    else:
        winner, name, r2 = lr, "LinearRegression (log-target)", r2_lr

    df = df.copy()
    pred_log = winner.predict(X)
    df["predicted_ltv"] = np.clip(np.expm1(pred_log), a_min=0, a_max=None)
    metrics = {
        "model": name,
        "r2_log": r2,
        "mae_raw": float(mean_absolute_error(y, df["predicted_ltv"])),
        "lr_r2_log": r2_lr,
        "rf_r2_log": r2_rf,
    }
    if hasattr(winner, "feature_importances_"):
        metrics["feature_importance"] = dict(zip(feature_cols, winner.feature_importances_))
    return df, metrics


def run(df: pd.DataFrame, profile, params: dict) -> AnalysisResult:
    user_col = profile.detected_keys["user_id_col"]
    amount_col = profile.detected_keys["amount_col"]

    # Run assumption checker first
    report = check_assumptions(
        df=df, profile=profile, analysis_type="ltv",
        target=amount_col,
    )

    # Try BG/NBD first
    bgnbd_result = _try_bgnbd_gammagamma(df, profile)
    if bgnbd_result is not None:
        predicted, metrics = bgnbd_result
        method_note = "BG/NBD (購買頻度) + Gamma-Gamma (購買金額) を使用 — 非契約型LTVの正統手法"
    else:
        # Fallback: log-transformed regression
        feature_data = _build_features(df, profile)
        predicted, metrics = _train_log_models(feature_data)
        method_note = (
            "log変換した目的変数で線形回帰 vs RandomForest を比較。"
            "lifetimes パッケージインストールで BG/NBD + Gamma-Gamma に自動アップグレード推奨"
        )

    n_customers = len(predicted)
    total_predicted = float(predicted["predicted_ltv"].sum())
    avg_predicted = float(predicted["predicted_ltv"].mean())
    median_predicted = float(predicted["predicted_ltv"].median())
    top10 = predicted.nlargest(max(1, n_customers // 10), "predicted_ltv")
    top10_share = float(top10["predicted_ltv"].sum()) / total_predicted * 100 if total_predicted else 0

    headline = KPI(
        name="予測LTV合計",
        value=f"¥{total_predicted:,.0f}",
        change=f"平均 ¥{avg_predicted:,.0f}/人 (中央値 ¥{median_predicted:,.0f})",
    )

    highlights = [
        f"使用モデル: **{metrics['model']}**",
        f"対象顧客 {n_customers:,} 人 / 上位10%が予測LTVの {top10_share:.1f}% を占有",
        f"平均 ¥{avg_predicted:,.0f} / 中央値 ¥{median_predicted:,.0f} "
        f"({avg_predicted / median_predicted if median_predicted else 0:.1f}x 差 — heavy-tail の証左)",
    ]
    if "r2_log" in metrics:
        highlights.append(f"R² (log scale) = {metrics['r2_log']:.3f} / MAE (raw) = ¥{metrics['mae_raw']:,.0f}")
    if "freq_monetary_corr" in metrics:
        highlights.append(
            f"BG/NBD: 頻度と金額の相関 = {metrics['freq_monetary_corr']:.3f} "
            + ("(Gamma-Gamma 適用)" if metrics.get("gamma_gamma_used") else "(相関高 → 平均値で代用)")
        )
    if report.warnings:
        highlights.append("⚠️ 前提検証警告: " + " / ".join(report.warnings))

    recommendations: list[Recommendation] = []
    if not report.independence_ok:
        recommendations.append(Recommendation(
            title="独立性違反 — モデル妥当性に注意",
            rationale=f"{report.structure.type} 構造のデータ。{report.suggested_alternatives.get('independence', '')}",
            priority="high",
        ))
    recommendations.append(Recommendation(
        title="高LTV顧客への先行投資",
        rationale=f"上位10% に該当する {len(top10)} 人が将来売上の {top10_share:.0f}% を占める。CAC上限を引き上げてでも獲得すべき層",
        priority="high",
    ))
    if "BG/NBD" not in metrics["model"]:
        recommendations.append(Recommendation(
            title="BG/NBD + Gamma-Gamma への移行検討",
            rationale="lifetimes パッケージをインストールすると、購買頻度と金額を別々にモデル化する正統な確率モデルが使える。"
                       "現在の log 回帰よりも理論的に優れている",
            priority="medium",
        ))

    metrics_df = pd.DataFrame([{"指標": k, "値": str(v)} for k, v in metrics.items()
                                if k != "feature_importance"])

    top_customers = predicted.nlargest(min(30, n_customers), "predicted_ltv")
    show_cols = [user_col, "predicted_ltv"]
    if "monetary" in top_customers.columns:
        show_cols.insert(1, "monetary")
    elif "monetary_value" in top_customers.columns:
        show_cols.insert(1, "monetary_value")
    top_display = top_customers[show_cols].rename(columns={
        "monetary": "実績売上(¥)", "monetary_value": "平均購買額(¥)",
        "predicted_ltv": "予測LTV(¥)",
    }).round(0)

    tables = [
        Table(name="モデル概要", df=metrics_df,
              description="LTV予測モデルの基本指標"),
        Table(name="高LTV顧客 トップ", df=top_display,
              description="予測LTV上位顧客"),
    ]

    # Assumption table
    assumption_df = pd.DataFrame([
        {"前提条件": "独立性",
          "判定": "OK" if report.independence_ok else "NG",
          "根拠": report.independence_evidence},
        {"前提条件": "サンプル数",
          "判定": "OK" if report.sample_size_adequate else "NG",
          "根拠": report.sample_size_evidence},
    ])
    tables.append(Table(name="前提検証", df=assumption_df,
                         description="独立性 / サンプル数の評価"))

    charts = [
        histogram_chart(
            name="予測LTV分布 (log scale)",
            values=np.log1p(predicted["predicted_ltv"].values).tolist(),
            description="LTVは右に長い裾を持つため log scale で表示",
            x_label="log(1+予測LTV)",
        ),
        bar_chart(
            name="予測LTV デシル",
            x=[f"D{i+1}" for i in range(10)],
            y=[
                float(predicted["predicted_ltv"].quantile((i + 1) / 10))
                for i in range(10)
            ],
            description="顧客を予測LTV順10分位に分けた値",
            x_label="デシル", y_label="予測LTV (¥)",
        ),
    ]
    if "monetary" in predicted.columns:
        charts.append(scatter_chart(
            name="実績売上 × 予測LTV",
            x=predicted["monetary"].tolist(),
            y=predicted["predicted_ltv"].tolist(),
            description="過去実績と将来予測の関係",
            x_label="実績売上 (¥)", y_label="予測LTV (¥)",
        ))

    plain = PlainExplanation(
        what_we_did=(
            "顧客一人ひとりが今後どれだけ売上をもたらすか (LTV: Customer Lifetime Value) を予測しました。"
            "過去の購入頻度・金額・購入間隔などをもとに、機械学習で将来の累計購入額を見積もっています。"
        ),
        what_we_found=(
            f"対象 {n_customers:,} 人で、合計の予測LTVは ¥{total_predicted:,.0f}。"
            f"上位10% の顧客が予測LTV全体の {top10_share:.1f}% を占めています。"
            f"平均値 (¥{avg_predicted:,.0f}) と中央値 (¥{median_predicted:,.0f}) の差が大きいのは、"
            "ごく一部の高額顧客が平均を引き上げている『右に長い裾の分布 (heavy-tail)』だからです。"
        ),
        what_to_do=(
            "上位LTV顧客は『獲得コストを多めに払ってでも取りに行く』対象です。"
            "新規広告やインセンティブの予算配分を、この層に厚く割り当てるのがROIの観点で合理的です。"
            "中・下位層は維持コストを抑えつつ、上位層に育てる施策 (アップセル) を検討してください。"
        ),
        caveats=make_assumption_caveat(report) or (
            "予測は過去の行動パターンが今後も続く前提です。"
            "市場環境・商品ラインナップが大きく変わると予測精度は下がります。半年〜1年ごとの再学習を推奨。"
        ),
    )

    return AnalysisResult(
        analysis_type="ltv",
        summary={
            "headline": headline,
            "highlights": highlights,
            "recommendations": recommendations,
        },
        tables=tables,
        charts=charts,
        methodology=method_note + (
            " 前提検証 (independence / sample size) を実施。"
            "LTV は heavy-tailed なので log変換または確率モデル (BG/NBD) を使用。"
            "通常の線形回帰を直接使うと過小評価バイアスが生じる。"
        ),
        plain_explanation=plain,
        glossary=get_glossary_subset([
            "LTV (Customer Lifetime Value)", "BG/NBD", "Gamma-Gamma",
            "heavy-tail (右に長い裾)", "R²", "MAE",
            "クロスセクション (cross_sectional)", "パネル (panel)",
        ]),
        metadata={
            "input_file": profile.input_path,
            "n_customers": n_customers,
            "model": metrics["model"],
            "metrics": {k: v for k, v in metrics.items() if k != "feature_importance"},
            "assumptions": report.to_dict(),
        },
    )
