"""JSON reporter — serialize AnalysisResult so Claude can hand it to document-skills.

This is the *primary* output format when `data-analyst` is invoked through Claude:
the JSON contains all the analysis data, plain explanations, and glossary, and
Claude then uses document-skills:docx / xlsx / pptx / pdf to render polished
final deliverables on top of it.

The legacy Python reporters (excel.py, word.py, html.py, pdf.py) remain
available for non-Claude / CI pipelines.
"""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import pandas as pd

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from common.schema import (  # noqa: E402
    AnalysisResult, KPI, MultiAnalysisResult, Recommendation,
)


def _df_to_records(df: pd.DataFrame, max_rows: int = 500) -> list[dict]:
    """Convert DataFrame to JSON-safe records, truncated for size."""
    if df.empty:
        return []
    # to_json emits NaN as null; round-trip via json to enforce strict JSON
    return json.loads(
        df.head(max_rows).to_json(orient="records", date_format="iso", force_ascii=False)
    )


def _to_strict_json_safe(obj):
    """Recursively convert NaN/Inf to None, numpy types to plain Python."""
    import math
    import numpy as np

    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    if isinstance(obj, (np.floating,)):
        v = float(obj)
        if math.isnan(v) or math.isinf(v):
            return None
        return v
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, dict):
        return {k: _to_strict_json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_to_strict_json_safe(v) for v in obj]
    return obj


def _serialize_summary(s: dict) -> dict:
    out: dict = {}
    headline = s.get("headline")
    out["headline"] = asdict(headline) if isinstance(headline, KPI) else headline
    out["highlights"] = list(s.get("highlights", []))
    recs = s.get("recommendations", [])
    out["recommendations"] = [
        asdict(r) if isinstance(r, Recommendation) else r for r in recs
    ]
    return out


def _serialize_result(res: AnalysisResult) -> dict:
    return {
        "analysis_type": res.analysis_type,
        "summary": _serialize_summary(res.summary),
        "tables": [
            {
                "name": t.name,
                "description": t.description,
                "n_rows_total": len(t.df),
                "n_columns": t.df.shape[1] if not t.df.empty else 0,
                "columns": list(t.df.columns),
                "rows": _df_to_records(t.df),
            }
            for t in res.tables
        ],
        "charts": [
            {
                "name": c.name,
                "type": c.type,
                "description": c.description,
                "data": c.data,
                "fig_path": c.fig_path,
            }
            for c in res.charts
        ],
        "methodology": res.methodology,
        "plain_explanation": asdict(res.plain_explanation),
        "glossary": res.glossary,
        "metadata": res.metadata,
    }


def write(payload, output_path: Path) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if isinstance(payload, MultiAnalysisResult):
        out = {
            "title": payload.title,
            "results": [_serialize_result(r) for r in payload.results],
            "overall_summary": payload.overall_summary,
            "metadata": payload.metadata,
        }
    else:
        out = {
            "title": payload.analysis_type.upper(),
            "results": [_serialize_result(payload)],
            "overall_summary": {},
            "metadata": payload.metadata,
        }

    out = _to_strict_json_safe(out)
    output_path.write_text(
        json.dumps(out, ensure_ascii=False, indent=2, default=str, allow_nan=False),
        encoding="utf-8",
    )
    return output_path
