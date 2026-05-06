"""Common utilities shared across playbooks and reporters.

This package is intentionally lightweight at import time: heavy modules
(matplotlib-using chart_renderer) are imported only when needed.
"""
from .schema import (
    AnalysisResult,
    MultiAnalysisResult,
    KPI,
    Table,
    Chart,
    Recommendation,
)
from .data_inspector import inspect_data, DataProfile

__all__ = [
    "AnalysisResult",
    "MultiAnalysisResult",
    "KPI",
    "Table",
    "Chart",
    "Recommendation",
    "inspect_data",
    "DataProfile",
]
