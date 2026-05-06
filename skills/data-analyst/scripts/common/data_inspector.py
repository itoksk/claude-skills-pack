"""Data inspector — read input file(s) and infer column roles + analysis suggestions.

Returns a DataProfile dataclass that is consumed by analyze.py and the playbooks.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Literal

import pandas as pd


ColumnRole = Literal["id", "date", "numeric", "category", "text", "binary", "unknown"]


# Column-name keyword maps used to label semantic roles. Includes JP synonyms.
_USER_ID_KEYS = (
    "user", "customer", "account", "member", "uid", "cust", "client",
    "顧客", "ユーザ", "ユーザー", "会員", "アカウント",
)
_ITEM_ID_KEYS = (
    "item", "product", "sku", "content", "article", "asset",
    "商品", "製品", "アイテム", "コンテンツ", "記事",
)
# Total-style amount keywords (preferred — represent aggregated value per row)
_AMOUNT_TOTAL_KEYS = (
    "amount", "revenue", "sales", "gmv", "total", "spend",
    "金額", "売上", "総額", "合計", "代金",
)
# Per-unit amount keywords (less preferred — multiplied by quantity to get total)
_AMOUNT_UNIT_KEYS = (
    "price", "value",
    "単価", "価格", "原価", "予算", "粗利",
)
# Combined for any amount-ish detection
_AMOUNT_KEYS = _AMOUNT_TOTAL_KEYS + _AMOUNT_UNIT_KEYS
_VARIANT_KEYS = (
    "variant", "treatment", "group", "arm", "test_group", "experiment",
    "バリアント", "実験群", "処置", "テスト群",
)
_CHANNEL_KEYS = (
    "channel", "source", "medium", "campaign", "utm",
    "チャネル", "チャンネル", "流入元", "媒体", "キャンペーン",
)
_STEP_KEYS = (
    # Strict funnel-step keywords. Note we deliberately do NOT include "page"/
    # "ページ" here — page navigation in free-form web data is not a sequential
    # funnel and would confuse the auto-routing. To force funnel on web data,
    # specify --type funnel explicitly.
    "step", "stage", "funnel", "action", "event_step", "screen",
    "ステップ", "ステージ", "ファネル", "アクション",
)
_DATE_KEYS = (
    "date", "time", "created", "_at", "timestamp", "occurred",
    "日", "日時", "日付", "時刻", "登録日", "取引日", "開始日", "終了日", "入社日",
)
_RATING_KEYS = (
    "rating", "score", "stars", "review_score",
    "評価", "レーティング", "スコア", "星",
)
_TARGET_KEYS = (
    "target", "label", "y", "outcome", "conversion", "churn", "ltv",
    "目的", "ラベル", "コンバージョン", "離脱", "解約", "結果",
)


@dataclass
class ColumnProfile:
    name: str
    dtype: str
    n_unique: int
    null_pct: float
    role: ColumnRole = "unknown"
    sample_values: list = field(default_factory=list)
    avg_text_len: float | None = None


@dataclass
class DataProfile:
    input_path: str
    n_rows: int
    n_cols: int
    columns: list[ColumnProfile]
    detected_keys: dict[str, str | None]
    suggestions: list[str]
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "input_path": self.input_path,
            "n_rows": self.n_rows,
            "n_cols": self.n_cols,
            "columns": [asdict(c) for c in self.columns],
            "detected_keys": self.detected_keys,
            "suggestions": self.suggestions,
            "warnings": self.warnings,
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False, default=str)


def load_dataframe(path: str | Path, *, sheet: str | int | None = None) -> pd.DataFrame:
    """Load a CSV / Excel / JSON / Parquet into a DataFrame.

    For xlsx with multiple sheets:
    - if `sheet` is given, read that sheet
    - otherwise pick the sheet with the most rows × cols (skipping README/notes-like sheets)
    """
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Input file not found: {p}")

    ext = p.suffix.lower()
    if ext == ".csv":
        for enc in ("utf-8", "utf-8-sig", "cp932", "shift_jis", "latin-1"):
            try:
                return pd.read_csv(p, encoding=enc)
            except UnicodeDecodeError:
                continue
        raise ValueError(f"Could not decode CSV with common encodings: {p}")

    if ext in (".xlsx", ".xls"):
        if sheet is not None:
            return pd.read_excel(p, sheet_name=sheet)
        xl = pd.ExcelFile(p)
        if len(xl.sheet_names) == 1:
            return pd.read_excel(p, sheet_name=xl.sheet_names[0])
        # Score every sheet, prefer the most rectangular tabular ones
        scores: list[tuple[float, str]] = []
        for name in xl.sheet_names:
            try:
                df_i = pd.read_excel(p, sheet_name=name)
            except Exception:
                continue
            # Skip notes-like sheets (mostly text columns or tiny)
            n_rows, n_cols = df_i.shape
            if n_rows < 5 or n_cols < 2:
                continue
            # Skip if name looks like documentation
            if any(tag in name.lower() for tag in ("readme", "note", "memo", "概要", "説明")):
                continue
            scores.append((n_rows * n_cols, name))
        if not scores:
            return pd.read_excel(p, sheet_name=xl.sheet_names[0])
        scores.sort(reverse=True)
        chosen = scores[0][1]
        return pd.read_excel(p, sheet_name=chosen)

    if ext == ".json":
        try:
            return pd.read_json(p)
        except ValueError:
            # Try as JSON Lines
            return pd.read_json(p, lines=True)
    if ext == ".parquet":
        return pd.read_parquet(p)
    if ext == ".tsv":
        return pd.read_csv(p, sep="\t")
    if ext in (".txt", ".md", ".markdown"):
        # Plain text / markdown: each non-empty line becomes a "text" record.
        for enc in ("utf-8", "utf-8-sig", "cp932", "shift_jis", "latin-1"):
            try:
                lines = p.read_text(encoding=enc).splitlines()
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ValueError(f"Could not decode text file with common encodings: {p}")
        rows = [{"text": ln.strip()} for ln in lines if ln.strip()]
        if not rows:
            raise ValueError(f"Empty text file: {p}")
        return pd.DataFrame(rows)
    if ext in (".jsonl", ".ndjson"):
        return pd.read_json(p, lines=True)
    raise ValueError(f"Unsupported file extension: {ext}")


def list_sheets(path: str | Path) -> list[dict]:
    """For xlsx files, return a list of sheets with their dimensions and a heuristic role."""
    p = Path(path)
    if p.suffix.lower() not in (".xlsx", ".xls"):
        return []
    xl = pd.ExcelFile(p)
    out = []
    for name in xl.sheet_names:
        try:
            df_i = pd.read_excel(p, sheet_name=name)
            out.append({
                "name": name,
                "n_rows": int(df_i.shape[0]),
                "n_cols": int(df_i.shape[1]),
                "columns": list(df_i.columns)[:20],
            })
        except Exception as exc:
            out.append({"name": name, "error": str(exc)})
    return out


def _name_matches(name: str, keys: tuple[str, ...]) -> bool:
    n = name.lower()
    return any(k in n for k in keys)


def _profile_column(df: pd.DataFrame, col: str) -> ColumnProfile:
    series = df[col]
    n = len(series)
    n_unique = int(series.nunique(dropna=True))
    null_pct = float(series.isna().mean()) if n else 0.0
    dtype = str(series.dtype)
    sample = (
        series.dropna()
        .astype(str)
        .head(5)
        .tolist()
    )

    # Try date inference for object columns
    is_datetime = pd.api.types.is_datetime64_any_dtype(series)
    if not is_datetime and series.dtype == "object" and _name_matches(col, _DATE_KEYS):
        try:
            parsed = pd.to_datetime(series, errors="coerce")
            if parsed.notna().sum() > n * 0.7:
                is_datetime = True
        except (TypeError, ValueError):
            pass

    avg_text_len: float | None = None
    if pd.api.types.is_string_dtype(series) or series.dtype == "object":
        try:
            lens = series.dropna().astype(str).str.len()
            if not lens.empty:
                avg_text_len = float(lens.mean())
        except (TypeError, ValueError):
            avg_text_len = None

    # Name-based ID hint: columns explicitly named "...ID", "user_id", "顧客ID" etc.
    # are treated as IDs even if they repeat (foreign-key in transactional data).
    name_lower = col.lower()
    has_id_suffix = (
        name_lower.endswith("id") or name_lower.endswith("_id")
        or "id" == name_lower
        or col.endswith("ID")
    )
    name_is_id = has_id_suffix or _name_matches(
        col, _USER_ID_KEYS + _ITEM_ID_KEYS
    )

    role: ColumnRole = "unknown"
    if is_datetime:
        role = "date"
    elif name_is_id:
        # Name says ID — trust it regardless of cardinality.
        role = "id"
    elif n_unique == 2 and null_pct < 0.5:
        role = "binary"
    elif pd.api.types.is_numeric_dtype(series):
        is_id_like = (
            pd.api.types.is_integer_dtype(series)
            and n > 0
            and n_unique > 0.5 * n
        )
        if is_id_like:
            role = "id"
        else:
            role = "numeric"
    elif series.dtype == "object" or pd.api.types.is_string_dtype(series):
        if avg_text_len is not None and avg_text_len > 30:
            role = "text"
        elif n_unique < min(50, n * 0.5 if n else 50):
            role = "category"
        elif n > 0 and n_unique > 0.5 * n:
            role = "id"
        else:
            role = "category"

    return ColumnProfile(
        name=col,
        dtype=dtype,
        n_unique=n_unique,
        null_pct=round(null_pct, 4),
        role=role,
        sample_values=sample,
        avg_text_len=round(avg_text_len, 1) if avg_text_len is not None else None,
    )


def _detect_keys(columns: list[ColumnProfile]) -> dict[str, str | None]:
    """Map semantic key roles to concrete column names."""
    keys: dict[str, str | None] = {
        "user_id_col": None,
        "item_id_col": None,
        "date_col": None,
        "amount_col": None,
        "variant_col": None,
        "channel_col": None,
        "step_col": None,
        "rating_col": None,
        "text_col": None,
        "target_col": None,
    }

    # ID columns
    for c in columns:
        if c.role == "id":
            if keys["user_id_col"] is None and _name_matches(c.name, _USER_ID_KEYS):
                keys["user_id_col"] = c.name
            elif keys["item_id_col"] is None and _name_matches(c.name, _ITEM_ID_KEYS):
                keys["item_id_col"] = c.name

    # Date column — pick the one with most non-null values (highest fill rate)
    date_cols = [c for c in columns if c.role == "date"]
    if date_cols:
        date_cols.sort(key=lambda c: c.null_pct)
        keys["date_col"] = date_cols[0].name

    # Amount column — prefer totals over unit prices
    for c in columns:
        if c.role == "numeric" and _name_matches(c.name, _AMOUNT_TOTAL_KEYS):
            keys["amount_col"] = c.name
            break
    if keys["amount_col"] is None:
        for c in columns:
            if c.role == "numeric" and _name_matches(c.name, _AMOUNT_UNIT_KEYS):
                keys["amount_col"] = c.name
                break

    # Variant column
    for c in columns:
        if c.role in ("category", "binary") and _name_matches(c.name, _VARIANT_KEYS):
            keys["variant_col"] = c.name
            break

    # Channel column
    for c in columns:
        if c.role == "category" and _name_matches(c.name, _CHANNEL_KEYS):
            keys["channel_col"] = c.name
            break

    # Step column
    for c in columns:
        if c.role == "category" and _name_matches(c.name, _STEP_KEYS):
            keys["step_col"] = c.name
            break

    # Rating column
    for c in columns:
        if c.role == "numeric" and _name_matches(c.name, _RATING_KEYS):
            keys["rating_col"] = c.name
            break

    # Text column — pick the longest-average-length text column
    text_cols = [c for c in columns if c.role == "text"]
    if text_cols:
        text_cols.sort(key=lambda c: -(c.avg_text_len or 0))
        keys["text_col"] = text_cols[0].name

    # Target column — last numeric column matching target keys, otherwise last numeric
    target_candidates = [
        c for c in columns
        if c.role in ("numeric", "binary")
        and _name_matches(c.name, _TARGET_KEYS)
    ]
    if target_candidates:
        keys["target_col"] = target_candidates[-1].name

    return keys


def _suggest_analyses(keys: dict[str, str | None], columns: list[ColumnProfile]) -> list[str]:
    """Apply the rules from references/decision-tree.md."""
    suggestions: list[str] = []

    # Rule 1: customer transaction trio
    if keys["user_id_col"] and keys["date_col"] and keys["amount_col"]:
        suggestions += ["rfm", "ltv", "retention"]

    # Rule 2: A/B test
    if keys["variant_col"]:
        has_outcome = any(
            c.role in ("numeric", "binary") and c.name != keys["variant_col"]
            for c in columns
        )
        if has_outcome:
            suggestions.append("ab")

    # Rule 3: attribution
    if keys["channel_col"]:
        has_conversion = any(
            c.role in ("binary", "numeric") and "conv" in c.name.lower()
            for c in columns
        )
        if has_conversion or any(c.role == "binary" for c in columns):
            suggestions.append("attribution")

    # Rule 4: funnel
    if keys["step_col"] and keys["user_id_col"]:
        suggestions.append("funnel")

    # Rule 5: recommender
    if keys["user_id_col"] and keys["item_id_col"]:
        suggestions.append("recommender")

    # Rule 6: regression — only when there's a clear numeric target and not already RFM-trio
    if keys["target_col"] and "rfm" not in suggestions:
        n_numeric = sum(
            1 for c in columns
            if c.role == "numeric" and c.name != keys["target_col"]
        )
        if n_numeric >= 2:
            suggestions.append("regression")

    # Rule 7: content / NLP
    if keys["text_col"]:
        suggestions.append("content")

    # Rule 8: profiling fallback
    if keys["user_id_col"] and not keys["amount_col"]:
        n_behavior = sum(
            1 for c in columns
            if c.role == "numeric" and c.name not in (keys["user_id_col"], keys["target_col"])
        )
        if n_behavior >= 2 and "rfm" not in suggestions:
            suggestions.append("profile")

    # Rule 11: fallback
    if not suggestions:
        suggestions.append("eda")

    # Deduplicate while preserving order
    seen: set[str] = set()
    deduped: list[str] = []
    for s in suggestions:
        if s not in seen:
            deduped.append(s)
            seen.add(s)
    return deduped


def inspect_data(path: str | Path, df: pd.DataFrame | None = None) -> DataProfile:
    """Inspect an input file (or pre-loaded DataFrame) and return a DataProfile."""
    if df is None:
        df = load_dataframe(path)

    columns = [_profile_column(df, c) for c in df.columns]
    keys = _detect_keys(columns)
    suggestions = _suggest_analyses(keys, columns)

    warnings: list[str] = []
    if len(df) < 30:
        warnings.append(f"Very few rows ({len(df)}); statistical methods may be unreliable")
    if df.isna().mean().mean() > 0.5:
        warnings.append("Over 50% of cells are null — consider data cleaning before analysis")
    if len(df.columns) > 100:
        warnings.append(f"Very wide ({len(df.columns)} columns); consider feature selection")

    return DataProfile(
        input_path=str(path),
        n_rows=len(df),
        n_cols=len(df.columns),
        columns=columns,
        detected_keys=keys,
        suggestions=suggestions,
        warnings=warnings,
    )
