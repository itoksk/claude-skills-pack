#!/usr/bin/env python3
"""Inspect a data file and emit a JSON profile + analysis suggestions.

Usage:
    python inspect.py <input-file> [--target <col>]

Reads CSV / Excel / JSON / Parquet, returns column profiles and suggested
analysis types. Used by analyze.py and by Claude when --type is `auto`.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Make `common` importable when run as a script.
sys.path.insert(0, str(Path(__file__).parent))

from common.data_inspector import inspect_data  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect a data file")
    parser.add_argument("input", help="Input data file (CSV / Excel / JSON / Parquet)")
    parser.add_argument("--target", help="Override target column name")
    parser.add_argument("--sheet", help="Excel sheet name (xlsx only)")
    parser.add_argument("--list-sheets", action="store_true",
                        help="For xlsx, list all sheet names + dimensions and exit")
    args = parser.parse_args()

    if args.list_sheets:
        from common.data_inspector import list_sheets
        import json as _json
        print(_json.dumps(list_sheets(args.input), ensure_ascii=False, indent=2, default=str))
        return 0

    from common.data_inspector import load_dataframe
    df = load_dataframe(args.input, sheet=args.sheet)
    profile = inspect_data(args.input, df=df)

    if args.target:
        profile.detected_keys["target_col"] = args.target

    print(profile.to_json())
    return 0


if __name__ == "__main__":
    sys.exit(main())
