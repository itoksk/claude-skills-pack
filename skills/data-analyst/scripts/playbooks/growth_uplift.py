"""Growth / Uplift modeling — per-user treatment effect estimation via T-Learner."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.metrics import roc_auc_score

from common.assumption_checker import check_assumptions
from common.chart_helpers import bar_chart, histogram_chart, line_chart
from common.plain_language import get_glossary_subset, make_assumption_caveat
from common.schema import AnalysisResult, KPI, PlainExplanation, Recommendation, Table


def _pick_outcome(df: pd.DataFrame, profile) -> str:
    target = profile.detected_keys.get("target_col")
    variant = profile.detected_keys.get("variant_col")
    if target and target != variant:
        return target
    for c in profile.columns:
        if c.role in ("numeric", "binary") and c.name != variant:
            return c.name
    raise ValueError("Could not identify outcome for uplift modeling")


def _prepare(df: pd.DataFrame, profile) -> tuple[pd.DataFrame, pd.Series, pd.Series, str, str]:
    variant = profile.detected_keys["variant_col"]
    if not variant:
        raise ValueError("growth requires variant column")
    outcome = _pick_outcome(df, profile)

    work = df.dropna(subset=[variant, outcome]).copy()
    variants = work[variant].value_counts().nlargest(2).index.tolist()
    work = work[work[variant].isin(variants)]
    control_name, treatment_name = variants[0], variants[1]
    work["__t"] = (work[variant] == treatment_name).astype(int)

    user_col = profile.detected_keys.get("user_id_col")
    drop = [variant, outcome] + ([user_col] if user_col else [])
    X_raw = work.drop(columns=[c for c in drop if c in work.columns])

    # Drop high-card object cols, encode low-card cats
    cat_cols = [c for c in X_raw.columns
                if X_raw[c].dtype == "object" and X_raw[c].nunique() <= 20]
    drop_obj = [c for c in X_raw.columns
                 if X_raw[c].dtype == "object" and c not in cat_cols]
    X_raw = X_raw.drop(columns=drop_obj)
    if cat_cols:
        X_raw = pd.get_dummies(X_raw, columns=cat_cols, drop_first=True)

    X = X_raw.apply(pd.to_numeric, errors="coerce").fillna(X_raw.median(numeric_only=True))
    y = pd.to_numeric(work[outcome], errors="coerce").fillna(0)
    t = work["__t"].astype(int)
    return X, y, t, str(control_name), str(treatment_name)


def _t_learner(X: pd.DataFrame, y: pd.Series, t: pd.Series,
                is_binary: bool) -> tuple[np.ndarray, dict]:
    """T-Learner: train separate models per arm, take difference."""
    if is_binary:
        m_c = RandomForestClassifier(n_estimators=100, random_state=42, n_jobs=-1)
        m_t = RandomForestClassifier(n_estimators=100, random_state=42, n_jobs=-1)
    else:
        m_c = RandomForestRegressor(n_estimators=100, random_state=42, n_jobs=-1)
        m_t = RandomForestRegressor(n_estimators=100, random_state=42, n_jobs=-1)

    X_c, y_c = X[t == 0], y[t == 0]
    X_t, y_t = X[t == 1], y[t == 1]

    m_c.fit(X_c, y_c)
    m_t.fit(X_t, y_t)

    if is_binary:
        pred_c = m_c.predict_proba(X)[:, 1]
        pred_t = m_t.predict_proba(X)[:, 1]
    else:
        pred_c = m_c.predict(X)
        pred_t = m_t.predict(X)

    uplift = pred_t - pred_c
    metrics = {
        "model": "T-Learner (RandomForest)",
        "n_control": int((t == 0).sum()),
        "n_treatment": int((t == 1).sum()),
    }
    return uplift, metrics


def _qini_curve(uplift: np.ndarray, y: pd.Series, t: pd.Series) -> pd.DataFrame:
    """Compute Qini curve: cumulative incremental uplift by descending uplift score."""
    order = np.argsort(-uplift)
    df = pd.DataFrame({
        "uplift": uplift[order],
        "y": y.values[order],
        "t": t.values[order],
    })
    cum_y_t = (df["y"] * df["t"]).cumsum()
    cum_y_c = (df["y"] * (1 - df["t"])).cumsum()
    cum_n_t = df["t"].cumsum()
    cum_n_c = (1 - df["t"]).cumsum()
    cum_n_t = cum_n_t.replace(0, 1)
    cum_n_c = cum_n_c.replace(0, 1)

    incremental = cum_y_t - (cum_y_c * cum_n_t / cum_n_c)
    return pd.DataFrame({
        "rank_pct": np.arange(1, len(df) + 1) / len(df) * 100,
        "incremental_uplift": incremental.values,
    })


def run(df: pd.DataFrame, profile, params: dict) -> AnalysisResult:
    report = check_assumptions(df=df, profile=profile, analysis_type="growth")
    X, y, t, control_name, treatment_name = _prepare(df, profile)
    if len(X) < 100 or t.nunique() < 2:
        raise ValueError(f"Need 100+ rows with both arms; got n={len(X)} arms={t.nunique()}")

    is_binary = set(np.unique(y)) <= {0, 1}
    uplift, metrics = _t_learner(X, y, t, is_binary)

    avg_uplift = float(np.mean(uplift))
    top_decile = uplift[np.argsort(-uplift)[:max(1, len(uplift) // 10)]]
    top_decile_uplift = float(np.mean(top_decile))

    qini = _qini_curve(uplift, y, t)

    headline = KPI(
        name="平均Uplift",
        value=f"{avg_uplift:+.4f}",
        change=f"上位10% 平均 {top_decile_uplift:+.4f}",
        direction="up" if avg_uplift > 0 else "down" if avg_uplift < 0 else "neutral",
    )

    highlights = [
        f"対照群 {metrics['n_control']:,} / 処置群 {metrics['n_treatment']:,}",
        f"全ユーザー平均Uplift {avg_uplift:+.4f}",
        f"上位10%（高反応層）の平均Uplift {top_decile_uplift:+.4f} — 約 {top_decile_uplift / avg_uplift if avg_uplift else 0:.1f}x",
    ]

    recommendations = [
        Recommendation(
            title="上位10%の高Upliftセグメントへ集中投入",
            rationale=f"上位10%の Uplift は平均の数倍。施策コストが限られる場合はこの層に絞ると ROI 最大化",
            priority="high",
        ),
    ]
    n_negative = int((uplift < 0).sum())
    if n_negative > len(uplift) * 0.2:
        recommendations.append(Recommendation(
            title="負のUpliftセグメントから撤退",
            rationale=f"{n_negative} 人 ({n_negative / len(uplift) * 100:.1f}%) で施策が逆効果。除外で全体ROI改善",
            priority="medium",
        ))

    uplift_df = pd.DataFrame({
        "uplift": uplift,
    }).reset_index().rename(columns={"index": "rank"})
    uplift_df = uplift_df.sort_values("uplift", ascending=False)
    uplift_df["decile"] = pd.qcut(uplift_df["uplift"].rank(method="first", ascending=False),
                                    q=10, labels=range(1, 11))
    decile_stats = uplift_df.groupby("decile", observed=True)["uplift"].agg(["mean", "count"]).reset_index()
    decile_stats.columns = ["デシル", "平均Uplift", "ユーザー数"]
    decile_stats["平均Uplift"] = decile_stats["平均Uplift"].round(4)

    tables = [
        Table(name="デシル別Uplift", df=decile_stats,
              description="Upliftスコア順10分位ごとの平均効果"),
        Table(name="モデル指標", df=pd.DataFrame([{"指標": k, "値": v} for k, v in metrics.items()]),
              description="モデルの基本情報"),
    ]

    charts = [
        bar_chart(
            name="デシル別 平均Uplift",
            x=[f"D{d}" for d in decile_stats["デシル"].tolist()],
            y=decile_stats["平均Uplift"].tolist(),
            description="Upliftデシル別の平均効果（D1=最高反応）",
            x_label="デシル", y_label="平均Uplift",
        ),
        histogram_chart(
            name="個別Upliftスコア分布",
            values=uplift.tolist(),
            description="ユーザー別Upliftの分布",
            x_label="Uplift",
        ),
        line_chart(
            name="Qiniカーブ",
            x=qini["rank_pct"].tolist(),
            y_series={"累積Uplift": qini["incremental_uplift"].tolist()},
            description="Upliftスコア降順に介入した場合の累積効果",
            x_label="ターゲット率 (%)", y_label="累積Uplift",
        ),
    ]

    plain = PlainExplanation(
        what_we_did=(
            "施策を打った人 (処置群) と打たなかった人 (対照群) で、"
            "ユーザー一人ひとりの『施策があった場合となかった場合の差 (= Uplift)』を機械学習で推定しました。"
            "T-Learner という方法で処置群・対照群それぞれのモデルを作り、その予測差を Uplift として算出しています。"
        ),
        what_we_found=(
            f"全ユーザーの平均 Uplift は {avg_uplift:+.4f}。"
            f"上位10% の高反応層の平均 Uplift は {top_decile_uplift:+.4f} で、"
            "全体平均よりも明確に効果が出るセグメントが存在します。"
            "Uplift が負のセグメントは『施策が逆効果』なので除外候補です。"
        ),
        what_to_do=(
            "予算が限られる場合は『高Upliftセグメント』に絞って施策を打つと ROI が最大化します。"
            "全員に打つよりも、効きそうな人だけに打った方がコスパが良いという発想です。"
            "Qini カーブで『上位 X% に絞った時の累積効果』を見ると、最適なターゲット率が決まります。"
        ),
        caveats=make_assumption_caveat(report) or (
            "Uplift Modeling の前提は『ランダム割り付け (RCT)』か、その代用としての因果推論。"
            "観察データだとセレクションバイアスが乗るため、結果は近似値です。"
            "T-Learner は片方の群が小さいとバイアスが出やすく、X-Learner / DR-Learner / Causal Forest への切替が筋。"
        ),
    )

    return AnalysisResult(
        analysis_type="growth",
        summary={
            "headline": headline,
            "highlights": highlights,
            "recommendations": recommendations,
        },
        tables=tables,
        charts=charts,
        methodology=(
            "T-Learner (Two-Model approach) — 処置群と対照群でそれぞれランダムフォレストを学習し、"
            "ユーザー別の予測差分を Uplift とする。Qiniカーブで全体・上位層への介入効果を比較。"
            "binary outcome は分類器、continuous は回帰器を使い分ける。"
        ),
        plain_explanation=plain,
        glossary=get_glossary_subset([
            "Uplift (因果効果)", "T-Learner", "X-Learner", "Qini カーブ",
            "クロスセクション (cross_sectional)", "パネル (panel)",
        ]),
        metadata={
            "input_file": profile.input_path,
            "n_users": len(X),
            "control": control_name,
            "treatment": treatment_name,
            "avg_uplift": avg_uplift,
            "assumptions": report.to_dict(),
        },
    )
