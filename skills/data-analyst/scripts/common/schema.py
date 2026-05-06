"""Standard analysis result schema shared by all playbooks and reporters."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Any, Literal

import pandas as pd


ChartType = Literal[
    "bar", "line", "scatter", "histogram", "heatmap",
    "pie", "box", "funnel", "survival", "network", "table",
]
Direction = Literal["up", "down", "neutral"]
Priority = Literal["high", "medium", "low"]


@dataclass
class KPI:
    name: str
    value: float | int | str
    unit: str = ""
    change: str = ""
    direction: Direction = "neutral"


@dataclass
class Table:
    name: str
    df: pd.DataFrame
    description: str = ""
    highlight_rows: list[int] = field(default_factory=list)

    def to_dict_safe(self) -> dict:
        """For JSON serialization (drops the DataFrame)."""
        return {
            "name": self.name,
            "description": self.description,
            "n_rows": len(self.df),
            "columns": list(self.df.columns),
            "highlight_rows": self.highlight_rows,
        }


@dataclass
class Chart:
    name: str
    type: ChartType
    data: dict = field(default_factory=dict)
    description: str = ""
    fig_path: str = ""


@dataclass
class Recommendation:
    title: str
    rationale: str
    priority: Priority = "medium"


@dataclass
class PlainExplanation:
    """Non-technical explanation for non-analysts. All fields plain Japanese.

    All sections are optional; reporters render whichever are populated.
    """
    what_we_did: str = ""        # 何をしたのか（手法を素人向けに）
    what_we_found: str = ""      # 何が分かったか（結果を素人向けに）
    what_to_do: str = ""         # 何をすればいいか（行動を素人向けに）
    caveats: str = ""            # 注意点・限界（結果の信頼性）


@dataclass
class AnalysisResult:
    analysis_type: str
    summary: dict = field(default_factory=dict)
    tables: list[Table] = field(default_factory=list)
    charts: list[Chart] = field(default_factory=list)
    methodology: str = ""
    plain_explanation: PlainExplanation = field(default_factory=PlainExplanation)
    glossary: dict[str, str] = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.metadata.setdefault("created_at", datetime.now().isoformat())
        self.metadata.setdefault("analysis_type", self.analysis_type)

    def headline_kpi(self) -> KPI | None:
        return self.summary.get("headline")

    def highlights(self) -> list[str]:
        return self.summary.get("highlights", [])

    def recommendations(self) -> list[Recommendation]:
        return self.summary.get("recommendations", [])

    def to_dict_safe(self) -> dict:
        return {
            "analysis_type": self.analysis_type,
            "summary": _summary_safe(self.summary),
            "tables": [t.to_dict_safe() for t in self.tables],
            "charts": [
                {"name": c.name, "type": c.type, "description": c.description}
                for c in self.charts
            ],
            "methodology": self.methodology,
            "plain_explanation": asdict(self.plain_explanation),
            "glossary": self.glossary,
            "metadata": self.metadata,
        }


@dataclass
class MultiAnalysisResult:
    title: str
    results: list[AnalysisResult]
    overall_summary: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.metadata.setdefault("created_at", datetime.now().isoformat())
        self.metadata.setdefault("n_analyses", len(self.results))

    def to_dict_safe(self) -> dict:
        return {
            "title": self.title,
            "results": [r.to_dict_safe() for r in self.results],
            "overall_summary": _summary_safe(self.overall_summary),
            "metadata": self.metadata,
        }


def _summary_safe(summary: dict) -> dict:
    """Convert a summary dict (which may contain dataclasses) to JSON-safe dict."""
    out: dict = {}
    headline = summary.get("headline")
    if headline is not None:
        out["headline"] = asdict(headline) if isinstance(headline, KPI) else headline
    out["highlights"] = summary.get("highlights", [])
    recs = summary.get("recommendations", [])
    out["recommendations"] = [
        asdict(r) if isinstance(r, Recommendation) else r for r in recs
    ]
    return out
