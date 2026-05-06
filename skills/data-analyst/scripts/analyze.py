#!/usr/bin/env python3
"""Main dispatcher — run one or more analysis playbooks and emit a report.

Usage:
    python analyze.py --type rfm,ltv --input sales.csv --output ./output/report.xlsx --format xlsx
    python analyze.py --type auto --input sales.csv --format xlsx,docx

The `--type auto` mode delegates to inspect_data() to pick analyses.
"""
from __future__ import annotations

import argparse
import importlib
import sys
from pathlib import Path

# Make `common` and other sibling packages importable when run as a script.
sys.path.insert(0, str(Path(__file__).parent))

from common.data_inspector import inspect_data, load_dataframe  # noqa: E402
from common.schema import AnalysisResult, MultiAnalysisResult  # noqa: E402


# Map of analysis-type -> playbook module name
PLAYBOOK_MODULES = {
    "eda": "playbooks.eda",
    "rfm": "playbooks.rfm",
    "ltv": "playbooks.ltv",
    "retention": "playbooks.retention",
    "funnel": "playbooks.funnel",
    "ab": "playbooks.ab_testing",
    "attribution": "playbooks.attribution",
    "recommender": "playbooks.recommender",
    "regression": "playbooks.regression",
    "content": "playbooks.content_nlp",
    "growth": "playbooks.growth_uplift",
    "profile": "playbooks.user_profiling",
    "cro": "playbooks.cro_framework",
}

REPORTER_MODULES = {
    "json": "reporters.json",  # Primary output — Claude reads this for document-skills
    "xlsx": "reporters.excel",
    "docx": "reporters.word",
    "html": "reporters.html",
    "pdf": "reporters.pdf",
}


def _parse_types(types: str, profile) -> list[str]:
    """Resolve --type into a list of playbook keys."""
    if types == "auto":
        return profile.suggestions
    requested = [t.strip() for t in types.split(",") if t.strip()]
    unknown = [t for t in requested if t not in PLAYBOOK_MODULES]
    if unknown:
        raise SystemExit(
            f"Unknown analysis type(s): {', '.join(unknown)}. "
            f"Available: {', '.join(PLAYBOOK_MODULES)}"
        )
    return requested


def _run_playbook(name: str, df, profile, params: dict) -> AnalysisResult:
    module = importlib.import_module(PLAYBOOK_MODULES[name])
    return module.run(df, profile, params)


def _run_reporter(fmt: str, payload, output_path: Path) -> Path:
    module = importlib.import_module(REPORTER_MODULES[fmt])
    return module.write(payload, output_path)


def _default_output(input_path: Path, fmt: str) -> Path:
    out_dir = Path("./output")
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = input_path.stem if input_path.exists() else "report"
    return out_dir / f"{stem}_report.{fmt}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run data analyses and emit a report")
    parser.add_argument("--input", required=True, help="Input data file")
    parser.add_argument("--type", default="auto",
                        help="Comma-separated analysis types or 'auto'")
    parser.add_argument("--format", default="xlsx",
                        help="Comma-separated output formats: xlsx,docx,html,pdf")
    parser.add_argument("--output", help="Output file path (single format only)")
    parser.add_argument("--target", help="Target column for regression/classification")
    parser.add_argument("--churn-days", type=int, default=30,
                        help="Inactivity-days threshold for retention")
    parser.add_argument("--clusters", type=int,
                        help="Force cluster count (rfm/profile)")
    parser.add_argument("--sheet", help="Excel sheet name (xlsx only)")
    parser.add_argument("--funnel-order",
                        help="Comma-separated step order for funnel analysis "
                             "(e.g. 'landing,signup,verify,complete')")
    parser.add_argument("--funnel-mode", choices=["auto", "strict", "relaxed"],
                        default="auto",
                        help="strict=順序通り完了のみ / relaxed=到達のみ / auto=明示指定→strict, それ以外→relaxed")
    parser.add_argument("--step-col", help="Override the step column name for funnel")
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.exists():
        raise SystemExit(f"Input file not found: {input_path}")

    df = load_dataframe(input_path, sheet=args.sheet)
    profile = inspect_data(input_path, df=df)
    if args.target:
        profile.detected_keys["target_col"] = args.target

    types = _parse_types(args.type, profile)
    if not types:
        raise SystemExit("No analyses to run (auto detection returned empty list)")

    params = {
        "target_col": args.target or profile.detected_keys.get("target_col"),
        "churn_days": args.churn_days,
        "clusters": args.clusters,
        "funnel_order": [s.strip() for s in args.funnel_order.split(",")]
            if args.funnel_order else None,
        "funnel_mode": args.funnel_mode,
        "step_col": args.step_col,
    }

    print(f"[analyze] Running playbooks: {', '.join(types)}")
    results: list[AnalysisResult] = []
    for t in types:
        print(f"[analyze]   - {t} ...")
        try:
            res = _run_playbook(t, df, profile, params)
            results.append(res)
        except Exception as exc:
            print(f"[analyze]   ! {t} failed: {exc}", file=sys.stderr)
            raise

    payload: AnalysisResult | MultiAnalysisResult
    if len(results) == 1:
        payload = results[0]
    else:
        payload = MultiAnalysisResult(
            title="Data Analysis Report",
            results=results,
            metadata={"input_file": str(input_path)},
        )

    formats = [f.strip() for f in args.format.split(",") if f.strip()]
    unknown = [f for f in formats if f not in REPORTER_MODULES]
    if unknown:
        raise SystemExit(
            f"Unknown format(s): {', '.join(unknown)}. "
            f"Available: {', '.join(REPORTER_MODULES)}"
        )

    written: list[Path] = []
    for fmt in formats:
        if args.output and len(formats) == 1:
            out = Path(args.output)
            out.parent.mkdir(parents=True, exist_ok=True)
        else:
            out = _default_output(input_path, fmt)
        path = _run_reporter(fmt, payload, out)
        written.append(path)
        print(f"[analyze] Wrote: {path}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
