"""Excel reporter — write AnalysisResult / MultiAnalysisResult to .xlsx."""
from __future__ import annotations

import tempfile
from dataclasses import asdict
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils.dataframe import dataframe_to_rows

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from common.chart_renderer import render_to_png  # noqa: E402
from common.schema import (  # noqa: E402
    AnalysisResult, KPI, MultiAnalysisResult, PlainExplanation, Recommendation,
)


_HEADER_FILL = PatternFill("solid", fgColor="1E3A8A")
_HEADER_FONT = Font(bold=True, color="FFFFFF")
_KPI_FILL = PatternFill("solid", fgColor="EFF6FF")
_RECO_FILL = PatternFill("solid", fgColor="FEF3C7")
_PLAIN_FILL = PatternFill("solid", fgColor="F0FDF4")  # mint — easy reading
_GLOSSARY_FILL = PatternFill("solid", fgColor="F5F3FF")  # lavender


def _ensure_results(payload: AnalysisResult | MultiAnalysisResult) -> tuple[str, list[AnalysisResult]]:
    if isinstance(payload, MultiAnalysisResult):
        return payload.title, payload.results
    return payload.analysis_type.upper(), [payload]


def _has_plain_content(pe: PlainExplanation) -> bool:
    return any([pe.what_we_did, pe.what_we_found, pe.what_to_do, pe.caveats])


def _write_plain_section(ws, row: int, pe: PlainExplanation) -> int:
    """Write the やさしい解説 block. Returns the next free row."""
    if not _has_plain_content(pe):
        return row
    cell = ws.cell(row=row, column=1, value="やさしい解説")
    cell.font = Font(bold=True, size=12, color="065F46")
    cell.fill = _PLAIN_FILL
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=6)
    row += 1

    sections = [
        ("✓ 何をしたか", pe.what_we_did),
        ("✓ 何が分かったか", pe.what_we_found),
        ("✓ どうすれば良いか", pe.what_to_do),
        ("⚠ 結果を読む時の注意", pe.caveats),
    ]
    for label, body in sections:
        if not body:
            continue
        cell = ws.cell(row=row, column=1, value=label)
        cell.font = Font(bold=True)
        cell.fill = _PLAIN_FILL
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=6)
        row += 1
        cell = ws.cell(row=row, column=1, value=body)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[row].height = max(40, min(140, len(body) // 4))
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=6)
        row += 1
    return row + 1


def _write_summary_sheet(ws, title: str, results: list[AnalysisResult]) -> None:
    ws.title = "Summary"
    ws["A1"] = title
    ws["A1"].font = Font(size=18, bold=True)
    ws.merge_cells("A1:F1")

    row = 3
    for res in results:
        ws.cell(row=row, column=1, value=f"📊 {res.analysis_type.upper()}").font = Font(size=14, bold=True)
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=6)
        row += 1

        headline = res.headline_kpi()
        if headline:
            ws.cell(row=row, column=1, value=headline.name).font = Font(bold=True)
            cell = ws.cell(row=row, column=2, value=str(headline.value))
            cell.font = Font(size=14, bold=True)
            cell.fill = _KPI_FILL
            ws.cell(row=row, column=3, value=headline.unit)
            ws.cell(row=row, column=4, value=headline.change)
            row += 1

        # Plain explanation block (やさしい解説)
        row = _write_plain_section(ws, row, res.plain_explanation)

        # Highlights (technical)
        for h in res.highlights():
            ws.cell(row=row, column=1, value="•").alignment = Alignment(horizontal="right")
            cell = ws.cell(row=row, column=2, value=h)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=6)
            row += 1

        recs = res.recommendations()
        if recs:
            ws.cell(row=row, column=1, value="Recommendations").font = Font(bold=True)
            row += 1
            for rec in recs:
                if not isinstance(rec, Recommendation):
                    continue
                cell = ws.cell(row=row, column=1, value=f"[{rec.priority.upper()}]")
                cell.font = Font(bold=True)
                cell.fill = _RECO_FILL
                ws.cell(row=row, column=2, value=rec.title).font = Font(bold=True)
                ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=6)
                row += 1
                cell = ws.cell(row=row, column=2, value=rec.rationale)
                cell.alignment = Alignment(wrap_text=True, vertical="top")
                ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=6)
                row += 1
        row += 1  # blank line

    widths = {1: 12, 2: 30, 3: 12, 4: 28, 5: 18, 6: 18}
    for col, w in widths.items():
        ws.column_dimensions[chr(64 + col)].width = w


def _write_glossary_sheet(wb: Workbook, results: list[AnalysisResult]) -> None:
    """Aggregate every glossary term across all analyses, dedupe, write a sheet."""
    aggregated: dict[str, str] = {}
    for res in results:
        for term, definition in res.glossary.items():
            if term not in aggregated:
                aggregated[term] = definition
    if not aggregated:
        return
    ws = wb.create_sheet("用語の意味")
    ws["A1"] = "用語の意味"
    ws["A1"].font = Font(size=14, bold=True)
    ws.cell(row=2, column=1, value=(
        "このレポートで使われた専門用語をやさしい言葉で説明します。"
        "数値や専門用語の解釈に迷ったら、まずここを参照してください。"
    )).alignment = Alignment(wrap_text=True)
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=4)
    ws.row_dimensions[2].height = 35

    row = 4
    headers = ["用語", "意味"]
    for c, h in enumerate(headers, start=1):
        cell = ws.cell(row=row, column=c, value=h)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
    row += 1
    for term, definition in sorted(aggregated.items()):
        ws.cell(row=row, column=1, value=term).font = Font(bold=True)
        cell = ws.cell(row=row, column=2, value=definition)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        cell.fill = _GLOSSARY_FILL
        ws.row_dimensions[row].height = max(30, min(90, len(definition) // 3))
        ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=4)
        row += 1
    ws.column_dimensions["A"].width = 32
    ws.column_dimensions["B"].width = 60


def _write_dataframe(ws, df: pd.DataFrame, *, start_row: int = 1) -> int:
    rows = list(dataframe_to_rows(df, index=False, header=True))
    for r_idx, row in enumerate(rows, start=start_row):
        for c_idx, value in enumerate(row, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=value)
            if r_idx == start_row:
                cell.fill = _HEADER_FILL
                cell.font = _HEADER_FONT
                cell.alignment = Alignment(horizontal="center")
    for c_idx, col in enumerate(df.columns, start=1):
        max_len = max([len(str(col))] + [len(str(v)) for v in df[col].astype(str).head(50)])
        ws.column_dimensions[chr(64 + c_idx)].width = min(max(10, max_len + 2), 40)
    return start_row + len(rows) + 1


def _write_tables_sheet(wb: Workbook, results: list[AnalysisResult]) -> None:
    for res in results:
        if not res.tables:
            continue
        sheet_name = f"{res.analysis_type}_Tables"[:31]
        ws = wb.create_sheet(sheet_name)
        next_row = 1
        for table in res.tables:
            ws.cell(row=next_row, column=1, value=table.name).font = Font(size=12, bold=True)
            next_row += 1
            if table.description:
                ws.cell(row=next_row, column=1, value=table.description).font = Font(italic=True)
                next_row += 1
            next_row = _write_dataframe(ws, table.df, start_row=next_row)
            next_row += 2


def _write_charts_sheet(wb: Workbook, results: list[AnalysisResult], img_dir: Path) -> None:
    ws = wb.create_sheet("Charts")
    ws["A1"] = "Charts"
    ws["A1"].font = Font(size=14, bold=True)
    row = 3

    for res in results:
        if not res.charts:
            continue
        ws.cell(row=row, column=1, value=f"== {res.analysis_type.upper()} ==").font = Font(bold=True, size=12)
        row += 1
        for chart in res.charts:
            png_path = render_to_png(chart, img_dir)
            ws.cell(row=row, column=1, value=chart.name).font = Font(bold=True)
            row += 1
            if chart.description:
                ws.cell(row=row, column=1, value=chart.description).font = Font(italic=True)
                row += 1
            try:
                img = XLImage(str(png_path))
                ratio = 480 / img.width
                img.width = 480
                img.height = int(img.height * ratio)
                ws.add_image(img, f"A{row}")
                row += 22
            except Exception:
                row += 1
            row += 1


def _write_methodology_sheet(wb: Workbook, results: list[AnalysisResult]) -> None:
    ws = wb.create_sheet("Methodology")
    ws["A1"] = "Methodology"
    ws["A1"].font = Font(size=14, bold=True)
    row = 3
    for res in results:
        ws.cell(row=row, column=1, value=res.analysis_type.upper()).font = Font(bold=True, size=12)
        row += 1
        ws.cell(row=row, column=1, value=res.methodology or "(no methodology note)")
        ws.cell(row=row, column=1).alignment = Alignment(wrap_text=True, vertical="top")
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=6)
        ws.row_dimensions[row].height = 80
        row += 2
    ws.column_dimensions["A"].width = 100


def write(payload: AnalysisResult | MultiAnalysisResult, output_path: Path) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    title, results = _ensure_results(payload)
    wb = Workbook()
    summary = wb.active
    _write_summary_sheet(summary, title, results)
    _write_glossary_sheet(wb, results)
    _write_tables_sheet(wb, results)

    with tempfile.TemporaryDirectory() as tmpdir:
        _write_charts_sheet(wb, results, Path(tmpdir))
        _write_methodology_sheet(wb, results)
        wb.save(output_path)
    return output_path
