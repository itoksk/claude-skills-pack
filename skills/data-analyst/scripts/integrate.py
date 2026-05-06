#!/usr/bin/env python3
"""Multi-table integration helper.

Joins multiple sheets (xlsx) or files together so that downstream analysis
can use the combined view.

Usage:
    python integrate.py --input data.xlsx \\
        --base transactions \\
        --join customers on=顧客ID \\
        --join products on=商品ID \\
        --output joined.csv

    python integrate.py --input transactions.csv customers.csv \\
        --base transactions \\
        --join customers on=user_id \\
        --output joined.csv

The base table is read first, then each --join is left-joined onto it.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))

from common.data_inspector import load_dataframe  # noqa: E402


def _load_source(spec: str, sheet_files: dict[str, Path]) -> pd.DataFrame:
    """spec is either a sheet name (xlsx) or a file path."""
    if spec in sheet_files:
        # Sheet name in an xlsx
        return load_dataframe(sheet_files[spec], sheet=spec)
    p = Path(spec)
    if p.exists():
        return load_dataframe(p)
    raise SystemExit(f"Could not resolve source '{spec}' (not a known sheet or file)")


def _parse_join_spec(spec: str) -> tuple[str, dict]:
    """Parse `customers on=顧客ID` or `customers on=cust_id,joinkey type=left`."""
    parts = spec.split()
    name = parts[0]
    options: dict = {"how": "left"}
    for tok in parts[1:]:
        if "=" in tok:
            k, v = tok.split("=", 1)
            options[k.strip()] = v.strip()
    if "on" not in options:
        raise SystemExit(f"--join {spec} requires 'on=<column>'")
    options["on"] = [c.strip() for c in options["on"].split(",")]
    return name, options


def main() -> int:
    parser = argparse.ArgumentParser(description="Join multiple tables into one DataFrame")
    parser.add_argument("--input", nargs="+", required=True,
                        help="Input file(s). xlsx or csv. For xlsx, sheets become sources.")
    parser.add_argument("--base", required=True,
                        help="Name of the base table (sheet name or filename stem)")
    parser.add_argument("--join", action="append", default=[],
                        help="Join spec: '<source> on=<col>[,<col>] [how=left|inner|right]'. "
                             "Repeatable.")
    parser.add_argument("--output", required=True, help="Output file (.csv / .xlsx / .parquet)")
    parser.add_argument("--columns",
                        help="Comma-separated columns to keep in the final output")
    args = parser.parse_args()

    # Build a map of sheet/file names → file path
    sheet_files: dict[str, Path] = {}
    for path_str in args.input:
        p = Path(path_str)
        if p.suffix.lower() in (".xlsx", ".xls"):
            xl = pd.ExcelFile(p)
            for sheet in xl.sheet_names:
                sheet_files[sheet] = p
            sheet_files[p.stem] = p  # also accessible by file stem
        else:
            sheet_files[p.stem] = p

    # Load base
    base_df = _load_source(args.base, sheet_files)
    print(f"[integrate] Loaded base '{args.base}': {base_df.shape}")

    # Apply joins
    result = base_df
    for join_spec in args.join:
        right_name, opts = _parse_join_spec(join_spec)
        right_df = _load_source(right_name, sheet_files)
        on_cols = opts["on"]
        how = opts.get("how", "left")
        # Verify columns exist
        missing_left = [c for c in on_cols if c not in result.columns]
        missing_right = [c for c in on_cols if c not in right_df.columns]
        if missing_left:
            raise SystemExit(f"Join key {missing_left} missing in base / accumulated table. "
                             f"Available: {list(result.columns)}")
        if missing_right:
            raise SystemExit(f"Join key {missing_right} missing in '{right_name}'. "
                             f"Available: {list(right_df.columns)}")
        # De-duplicate non-key columns by suffixing the right side
        result = result.merge(right_df, on=on_cols, how=how, suffixes=("", f"_{right_name}"))
        print(f"[integrate]   joined '{right_name}' on {on_cols} (how={how}): {result.shape}")

    if args.columns:
        cols = [c.strip() for c in args.columns.split(",")]
        missing = [c for c in cols if c not in result.columns]
        if missing:
            print(f"[integrate] WARN: dropping unknown columns: {missing}", file=sys.stderr)
            cols = [c for c in cols if c in result.columns]
        result = result[cols]

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.suffix.lower() == ".csv":
        result.to_csv(out, index=False)
    elif out.suffix.lower() == ".xlsx":
        result.to_excel(out, index=False)
    elif out.suffix.lower() == ".parquet":
        result.to_parquet(out, index=False)
    else:
        raise SystemExit(f"Unsupported output extension: {out.suffix}")

    print(f"[integrate] Wrote {out} (shape={result.shape})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
