"""Detect the structural type of an input DataFrame.

Independence is the linchpin assumption for almost all classical statistical
methods. Cross-sectional → use as-is. Time-series / panel / hierarchical →
the ordinary methods are biased; we must warn and route to a different
estimator class.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict, field
from typing import Literal

import numpy as np
import pandas as pd


StructureType = Literal[
    "cross_sectional",  # 1 unit per row (or no obvious grouping)
    "time_series",      # ordered observations through time, single series
    "panel",            # repeated observations per unit (id + time)
    "hierarchical",     # groups with multiple obs but no time axis
    "unknown",
]


@dataclass
class DataStructure:
    type: StructureType
    evidence: str
    time_col: str | None = None
    group_col: str | None = None         # user/customer/site column with repeats
    avg_obs_per_unit: float | None = None
    is_regular_time_grid: bool | None = None
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _avg_repeats(df: pd.DataFrame, col: str) -> float:
    counts = df[col].value_counts()
    if counts.empty:
        return 1.0
    return float(counts.mean())


def _has_repeats(df: pd.DataFrame, col: str, threshold: float = 1.5) -> bool:
    return _avg_repeats(df, col) >= threshold


def _is_regular_time_grid(series: pd.Series) -> bool:
    """Check if a date series has roughly constant deltas (daily/weekly/monthly)."""
    if not pd.api.types.is_datetime64_any_dtype(series):
        return False
    s = series.dropna().sort_values()
    if len(s) < 5:
        return False
    deltas = s.diff().dropna()
    if deltas.empty:
        return False
    median = deltas.median()
    if pd.isna(median) or median.total_seconds() == 0:
        return False
    iqr = deltas.quantile(0.75) - deltas.quantile(0.25)
    # Regular if IQR is small relative to median (cv-like measure)
    return iqr.total_seconds() <= median.total_seconds() * 0.5


def detect_structure(df: pd.DataFrame, profile) -> DataStructure:
    """Classify the dataframe into one of the structural types."""
    keys = profile.detected_keys
    user_col = keys.get("user_id_col")
    item_col = keys.get("item_id_col")
    date_col = keys.get("date_col")

    warnings: list[str] = []

    # If we have a date column, examine its character.
    has_time = date_col is not None
    is_regular = None
    if has_time and date_col in df.columns:
        try:
            parsed = pd.to_datetime(df[date_col], errors="coerce")
            is_regular = _is_regular_time_grid(parsed)
        except (TypeError, ValueError):
            is_regular = False

    # Group column candidate: user_id has the strongest claim, then item, then any
    # role=category column with low cardinality and high repeat count.
    group_candidate: str | None = None
    if user_col and _has_repeats(df, user_col, threshold=1.8):
        group_candidate = user_col
    elif item_col and _has_repeats(df, item_col, threshold=1.8):
        group_candidate = item_col

    avg_repeats = _avg_repeats(df, group_candidate) if group_candidate else 1.0

    # ── Decision rules (priority order) ──────────────────────────────────
    # 1. PANEL: repeated obs per unit AND time present
    if has_time and group_candidate and avg_repeats >= 1.8:
        return DataStructure(
            type="panel",
            evidence=(
                f"{group_candidate} は平均 {avg_repeats:.1f} 観測/単位 "
                f"+ 時系列カラム {date_col} を保持。古典的な i.i.d. 仮定は崩れている"
            ),
            time_col=date_col,
            group_col=group_candidate,
            avg_obs_per_unit=avg_repeats,
            is_regular_time_grid=is_regular,
            warnings=[
                "Mixed Effects / GEE / Fixed Effects などのパネルデータ向けモデルを推奨",
                "OLS 回帰や独立性前提の t検定は標準誤差が過小に出る (反復観測の誤差相関を無視)",
            ],
        )

    # 2. TIME SERIES: time present but single (or no) group
    if has_time and (not group_candidate or avg_repeats < 1.8):
        return DataStructure(
            type="time_series",
            evidence=(
                f"時系列カラム {date_col} あり、単一系列 (group repeats {avg_repeats:.1f})。"
                + ("等間隔" if is_regular else "不等間隔") + "の時系列"
            ),
            time_col=date_col,
            group_col=None,
            avg_obs_per_unit=avg_repeats,
            is_regular_time_grid=is_regular,
            warnings=[
                "ARIMA / Prophet / 状態空間モデルなど時系列専用手法を推奨",
                "通常の回帰は残差の自己相関により標準誤差が誤推定される",
            ] + (["観測時刻が不等間隔。リサンプリングが必要かも"] if not is_regular else []),
        )

    # 3. HIERARCHICAL: groups with repeats but no time axis
    if group_candidate and avg_repeats >= 1.8 and not has_time:
        return DataStructure(
            type="hierarchical",
            evidence=(
                f"{group_candidate} は平均 {avg_repeats:.1f} 観測/単位、時系列カラムなし"
            ),
            time_col=None,
            group_col=group_candidate,
            avg_obs_per_unit=avg_repeats,
            is_regular_time_grid=None,
            warnings=[
                "Multilevel / Mixed Effects モデルを推奨",
                "通常の回帰・分散分析は誤差独立性を仮定するため、グループ内相関を無視する",
            ],
        )

    # 4. CROSS-SECTIONAL: no obvious grouping, no time axis
    return DataStructure(
        type="cross_sectional",
        evidence=(
            "1ユニット1観測が支配的、または明確なグループ/時間軸が検出されず。"
            "古典的な統計手法の独立性前提を満たす可能性が高い"
        ),
        time_col=None,
        group_col=None,
        avg_obs_per_unit=avg_repeats,
        is_regular_time_grid=False,
        warnings=warnings,
    )
