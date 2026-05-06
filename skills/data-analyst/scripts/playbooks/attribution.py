"""Attribution analysis — multi-touch attribution with heuristic + Markov + Shapley models."""
from __future__ import annotations

from collections import defaultdict
from itertools import combinations

import numpy as np
import pandas as pd

from common.assumption_checker import check_assumptions
from common.chart_helpers import bar_chart, network_chart
from common.plain_language import get_glossary_subset, make_assumption_caveat
from common.schema import AnalysisResult, KPI, PlainExplanation, Recommendation, Table


def _build_journeys(df: pd.DataFrame, profile) -> tuple[list[list[str]], list[bool]]:
    """Build per-user channel journeys + conversion flags."""
    user_col = profile.detected_keys["user_id_col"]
    channel_col = profile.detected_keys["channel_col"]
    date_col = profile.detected_keys["date_col"]
    if not (user_col and channel_col):
        raise ValueError("attribution requires user_id and channel columns")

    # Pick a conversion column. We need to distinguish positive signals
    # (purchase / signup / conv) from negative ones (bounce / exit / 離脱)
    # which mean the OPPOSITE — those need to be inverted.
    POSITIVE_CONV = (
        "conv", "purchase", "buy", "order", "signup", "register",
        "成約", "購入", "申込", "登録", "完了",
    )
    NEGATIVE_CONV = (
        "exit", "bounce", "drop", "churn", "abandon",
        "離脱", "退出", "解約", "中断", "失敗",
    )

    conv_col = None
    invert_conv = False
    for c in profile.columns:
        if c.role not in ("binary", "numeric"):
            continue
        is_positive = any(k in c.name for k in POSITIVE_CONV) or any(
            k in c.name.lower() for k in POSITIVE_CONV
        )
        is_negative = any(k in c.name for k in NEGATIVE_CONV) or any(
            k in c.name.lower() for k in NEGATIVE_CONV
        )
        if is_positive and not is_negative:
            conv_col = c.name
            break
        if is_negative and not is_positive and conv_col is None:
            # Remember as last-resort inverse-conversion candidate
            conv_col = c.name
            invert_conv = True

    if conv_col is None:
        conv_col = "_synthetic_conv"
        df = df.copy()
        df[conv_col] = 1
    elif invert_conv:
        df = df.copy()
        # Convert 離脱=True (bounce) to conversion=0; 離脱=False to conversion=1
        df[conv_col] = (~df[conv_col].astype(bool)).astype(int)

    if date_col:
        df = df.sort_values(date_col)

    journeys: list[list[str]] = []
    flags: list[bool] = []
    for uid, group in df.groupby(user_col):
        path = group[channel_col].dropna().astype(str).tolist()
        if not path:
            continue
        converted = bool(group[conv_col].fillna(0).max() > 0)
        journeys.append(path)
        flags.append(converted)
    return journeys, flags


def _heuristic_attribution(journeys: list[list[str]], flags: list[bool]) -> pd.DataFrame:
    """First-touch / last-touch / linear / time-decay / position-based credits."""
    channels = sorted({c for j in journeys for c in j})
    rows = {ch: {m: 0.0 for m in
                 ["first_touch", "last_touch", "linear", "time_decay", "position_based"]}
            for ch in channels}

    for path, conv in zip(journeys, flags):
        if not conv:
            continue
        n = len(path)
        rows[path[0]]["first_touch"] += 1
        rows[path[-1]]["last_touch"] += 1

        for ch in path:
            rows[ch]["linear"] += 1 / n

        # time-decay: 50% half-life on touch index from end
        weights = [0.5 ** ((n - 1 - i)) for i in range(n)]
        wsum = sum(weights)
        for i, ch in enumerate(path):
            rows[ch]["time_decay"] += weights[i] / wsum

        # position-based 40/40/20: first/last 40%, middle splits 20%
        if n == 1:
            rows[path[0]]["position_based"] += 1
        elif n == 2:
            rows[path[0]]["position_based"] += 0.5
            rows[path[1]]["position_based"] += 0.5
        else:
            rows[path[0]]["position_based"] += 0.4
            rows[path[-1]]["position_based"] += 0.4
            mid = path[1:-1]
            for ch in mid:
                rows[ch]["position_based"] += 0.2 / len(mid)

    out = pd.DataFrame(rows).T.reset_index().rename(columns={"index": "channel"})
    return out.round(2)


def _markov_attribution(journeys: list[list[str]], flags: list[bool]) -> pd.DataFrame:
    """Markov-chain attribution via removal effect."""
    transitions: dict[tuple[str, str], int] = defaultdict(int)
    starts: dict[str, int] = defaultdict(int)
    for path, conv in zip(journeys, flags):
        states = ["start"] + path + ["conversion" if conv else "null"]
        starts[states[0]] += 1
        for a, b in zip(states[:-1], states[1:]):
            transitions[(a, b)] += 1

    # Build transition matrix
    states = sorted({s for pair in transitions.keys() for s in pair} | {"start", "conversion", "null"})
    idx = {s: i for i, s in enumerate(states)}
    n = len(states)
    M = np.zeros((n, n))
    for (a, b), c in transitions.items():
        M[idx[a]][idx[b]] = c
    row_sums = M.sum(axis=1, keepdims=True)
    row_sums[row_sums == 0] = 1
    P = M / row_sums

    # Conversion absorbing — compute baseline conversion probability from "start"
    def absorption_prob(P_local: np.ndarray, start_idx: int, conv_idx: int) -> float:
        # Solve absorbing Markov: ignore "null" and "conversion" outflow
        # Simple iterative: walk from "start" until absorption
        p = np.zeros(n)
        p[start_idx] = 1.0
        for _ in range(50):
            p = p @ P_local
            if p[conv_idx] + p[idx["null"]] > 0.999:
                break
        return float(p[conv_idx])

    base = absorption_prob(P, idx["start"], idx["conversion"])

    channels = [s for s in states if s not in ("start", "conversion", "null")]
    removal = {}
    for ch in channels:
        P_mod = P.copy()
        # Re-route all transitions FROM ch to "null"
        ch_idx = idx[ch]
        P_mod[ch_idx] = 0
        P_mod[ch_idx][idx["null"]] = 1
        prob = absorption_prob(P_mod, idx["start"], idx["conversion"])
        removal[ch] = max(0.0, base - prob)

    total_removal = sum(removal.values()) or 1
    n_conversions = sum(flags)
    rows = []
    for ch, r in removal.items():
        share = r / total_removal
        rows.append({"channel": ch, "markov_credit": round(share * n_conversions, 2),
                      "removal_effect": round(r, 4)})
    return pd.DataFrame(rows).sort_values("markov_credit", ascending=False)


def _shapley_attribution(journeys: list[list[str]], flags: list[bool],
                         max_channels: int = 6) -> pd.DataFrame:
    """Shapley value attribution — exact only when channel count is small."""
    channels = sorted({c for j in journeys for c in j})
    if len(channels) > max_channels:
        # Skip exact computation for large channel sets
        return pd.DataFrame()

    # Worth function: # of converted journeys whose channel set is a subset of S
    journey_sets = [set(p) for p in journeys]
    n_conversions_for_subset = lambda subset: sum(
        1 for js, conv in zip(journey_sets, flags)
        if conv and js.issubset(subset)
    )

    shap = {ch: 0.0 for ch in channels}
    n = len(channels)
    from math import factorial

    # Pre-compute v(S) for all subsets
    subset_value: dict[frozenset, int] = {}
    for r in range(n + 1):
        for combo in combinations(channels, r):
            s = frozenset(combo)
            subset_value[s] = n_conversions_for_subset(s)

    for ch in channels:
        for r in range(n):
            for combo in combinations([c for c in channels if c != ch], r):
                S = frozenset(combo)
                S_with = frozenset(combo + (ch,))
                marginal = subset_value[S_with] - subset_value[S]
                weight = factorial(r) * factorial(n - r - 1) / factorial(n)
                shap[ch] += marginal * weight

    rows = [{"channel": ch, "shapley_credit": round(v, 2)} for ch, v in shap.items()]
    return pd.DataFrame(rows).sort_values("shapley_credit", ascending=False)


def run(df: pd.DataFrame, profile, params: dict) -> AnalysisResult:
    report = check_assumptions(df=df, profile=profile, analysis_type="attribution")
    journeys, flags = _build_journeys(df, profile)
    if not journeys:
        raise ValueError("No user journeys could be constructed")

    n_conversions = sum(flags)
    n_journeys = len(journeys)
    cvr = n_conversions / n_journeys * 100 if n_journeys else 0.0
    avg_path = float(np.mean([len(j) for j in journeys])) if journeys else 0.0

    heuristic = _heuristic_attribution(journeys, flags)
    markov = _markov_attribution(journeys, flags)
    shapley = _shapley_attribution(journeys, flags)

    headline = KPI(
        name="コンバージョン",
        value=f"{n_conversions:,}",
        change=f"パス {n_journeys:,} 件 / CVR {cvr:.1f}% / 平均 {avg_path:.1f} タッチ",
    )

    # Top channels by linear attribution
    top_linear = heuristic.sort_values("linear", ascending=False).head(3)
    highlights = [
        f"全 {len(heuristic)} チャネルを 5+1 モデルで比較",
        f"線形帰属 トップ3: {', '.join(top_linear['channel'].tolist())}",
    ]
    if not markov.empty:
        top_markov = markov.iloc[0]["channel"]
        highlights.append(f"マルコフ除去効果 トップ: {top_markov}（必須チャネル）")

    recommendations = []
    if not heuristic.empty:
        top_ch = heuristic.sort_values("linear", ascending=False).iloc[0]["channel"]
        recommendations.append(Recommendation(
            title=f"主要貢献チャネル {top_ch} への投資強化",
            rationale="複数モデルで帰属が高い。コスト効率を確認のうえ予算を厚く",
            priority="high",
        ))
    if not markov.empty:
        critical = markov[markov["removal_effect"] > 0.05]
        if not critical.empty:
            recommendations.append(Recommendation(
                title="クリティカルパスチャネルの維持",
                rationale=f"除去効果5%超のチャネル: {', '.join(critical['channel'].head(3).tolist())}。これらを止めると CVR が大きく落ちる",
                priority="high",
            ))

    tables = [
        Table(name="ヒューリスティック帰属", df=heuristic.rename(columns={
            "channel": "チャネル", "first_touch": "First", "last_touch": "Last",
            "linear": "Linear", "time_decay": "Time Decay", "position_based": "U-shape",
        }), description="5モデルによるチャネル別帰属コンバージョン数"),
    ]
    if not markov.empty:
        tables.append(Table(name="マルコフ連鎖帰属", df=markov.rename(columns={
            "channel": "チャネル", "markov_credit": "帰属CV数", "removal_effect": "除去効果",
        }), description="マルコフ連鎖の除去効果による帰属"))
    if not shapley.empty:
        tables.append(Table(name="Shapley値帰属", df=shapley.rename(columns={
            "channel": "チャネル", "shapley_credit": "Shapley値",
        }), description="ゲーム理論ベースの公平帰属"))

    charts = [
        bar_chart(
            name="モデル別チャネル帰属（Linear vs Markov）",
            x=heuristic["channel"].tolist(),
            y=heuristic["linear"].tolist(),
            description="線形帰属 (代表値)",
            x_label="チャネル", y_label="帰属CV数",
        ),
    ]
    # Network of channel transitions
    transitions: dict[tuple[str, str], int] = defaultdict(int)
    for path in journeys:
        for a, b in zip(path[:-1], path[1:]):
            transitions[(a, b)] += 1
    if transitions:
        nodes = [{"id": ch, "label": ch} for ch in {c for pair in transitions for c in pair}]
        edges = [{"source": a, "target": b, "weight": w}
                  for (a, b), w in transitions.items() if w >= 2]
        charts.append(network_chart(
            name="チャネル遷移ネットワーク",
            nodes=nodes,
            edges=edges,
            description="ユーザージャーニー上のチャネル遷移",
        ))

    plain = PlainExplanation(
        what_we_did=(
            "コンバージョンに至るまでにユーザーが通った複数のチャネル (Google・SNS・メール等) について、"
            "それぞれの『貢献度』を5つの代表的な配分ルール (First-touch・Last-touch・Linear・Time-decay・U-shape) と、"
            "マルコフ連鎖の『除去効果』、Shapley値 (理論的に厳密) で多面的に分析しました。"
        ),
        what_we_found=(
            f"全 {n_journeys:,} 件のジャーニーで {n_conversions:,} 件のコンバージョン (CVR={cvr:.1f}%)。"
            f"平均タッチ数 {avg_path:.1f} 回。"
            f"線形帰属で見ると Top3 は {', '.join(heuristic.sort_values('linear', ascending=False)['channel'].head(3).tolist())}。"
            "マルコフの除去効果は『そのチャネルを止めたらどれだけCVが減るか』を示し、"
            "必須チャネル (代替が効かないチャネル) を特定できます。"
        ),
        what_to_do=(
            "Last-touch だけで予算配分すると上流チャネル (認知段階) を過小評価しがちです。"
            "Linear・Time-decay・マルコフ・Shapley を併用して、チャネルごとに異なる役割 (認知/比較/購入) を理解してください。"
            "除去効果が高いチャネルの予算は維持し、貢献度が低いチャネルは ROI 検証のうえで削減を検討。"
        ),
        caveats=make_assumption_caveat(report) or (
            "アトリビューションは『観測されたタッチポイント』しか分析できません。"
            "オフラインの口コミや見えない接点は反映されないため、結果は近似値です。"
            "また Shapley は計算量がチャネル数に対して指数関数的に増えるため、6チャネル以下でしか正確に動きません。"
        ),
    )

    return AnalysisResult(
        analysis_type="attribution",
        summary={
            "headline": headline,
            "highlights": highlights,
            "recommendations": recommendations,
        },
        tables=tables,
        charts=charts,
        methodology=(
            "5つのヒューリスティック (First/Last/Linear/Time-decay/U-shape) に加え、"
            "マルコフ連鎖の除去効果による帰属、および (チャネル数 ≤ 6 の場合) "
            "Shapley値による公平帰属を計算。チャネル遷移ネットワークも構築。"
        ),
        plain_explanation=plain,
        glossary=get_glossary_subset([
            "アトリビューション", "First-touch / Last-touch", "Linear",
            "Time-decay", "U-shape (Position-based)",
            "マルコフ連鎖 / 除去効果", "Shapley値",
            "クロスセクション (cross_sectional)", "パネル (panel)",
        ]),
        metadata={
            "input_file": profile.input_path,
            "n_journeys": n_journeys,
            "n_conversions": n_conversions,
            "n_channels": len({c for j in journeys for c in j}),
            "assumptions": report.to_dict(),
        },
    )
