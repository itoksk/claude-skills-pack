"""Word reporter — write AnalysisResult / MultiAnalysisResult to .docx."""
from __future__ import annotations

import tempfile
from pathlib import Path

import pandas as pd
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from common.chart_renderer import render_to_png  # noqa: E402
from common.schema import (  # noqa: E402
    AnalysisResult, KPI, MultiAnalysisResult, PlainExplanation, Recommendation,
)


def _ensure_results(payload: AnalysisResult | MultiAnalysisResult) -> tuple[str, list[AnalysisResult]]:
    if isinstance(payload, MultiAnalysisResult):
        return payload.title, payload.results
    return payload.analysis_type.upper(), [payload]


def _add_dataframe(doc: Document, df: pd.DataFrame) -> None:
    if df.empty:
        return
    n_rows, n_cols = df.shape
    n_rows = min(n_rows + 1, 30)
    table = doc.add_table(rows=n_rows, cols=n_cols)
    table.style = "Light Grid Accent 1"

    for j, col in enumerate(df.columns):
        cell = table.rows[0].cells[j]
        cell.text = str(col)
        for para in cell.paragraphs:
            for run in para.runs:
                run.bold = True

    for i in range(min(n_rows - 1, len(df))):
        for j, col in enumerate(df.columns):
            value = df.iloc[i][col]
            table.rows[i + 1].cells[j].text = str(value)


def _add_kpi_block(doc: Document, kpi: KPI | None) -> None:
    if not kpi:
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(f"{kpi.name}: ")
    run.bold = True
    run.font.size = Pt(13)
    run = p.add_run(str(kpi.value))
    run.bold = True
    run.font.size = Pt(20)
    run.font.color.rgb = RGBColor(0x1E, 0x40, 0xAF)
    if kpi.unit:
        run = p.add_run(f" {kpi.unit}")
        run.font.size = Pt(13)
    if kpi.change:
        p2 = doc.add_paragraph()
        p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p2.add_run(kpi.change)
        run.italic = True
        run.font.size = Pt(11)
        run.font.color.rgb = RGBColor(0x6B, 0x72, 0x80)


def _has_plain_content(pe: PlainExplanation) -> bool:
    return any([pe.what_we_did, pe.what_we_found, pe.what_to_do, pe.caveats])


def _add_plain_block(doc: Document, pe: PlainExplanation) -> None:
    if not _has_plain_content(pe):
        return
    h = doc.add_heading("やさしい解説", level=2)
    sections = [
        ("✓ 何をしたか", pe.what_we_did),
        ("✓ 何が分かったか", pe.what_we_found),
        ("✓ どうすれば良いか", pe.what_to_do),
        ("⚠ 結果を読む時の注意", pe.caveats),
    ]
    for label, body in sections:
        if not body:
            continue
        p = doc.add_paragraph()
        run = p.add_run(label)
        run.bold = True
        run.font.color.rgb = RGBColor(0x06, 0x5F, 0x46)
        p_body = doc.add_paragraph(body)
        for run in p_body.runs:
            run.font.size = Pt(10)


def _write_section(doc: Document, res: AnalysisResult, img_dir: Path) -> None:
    doc.add_heading(res.analysis_type.upper(), level=1)
    _add_kpi_block(doc, res.headline_kpi())
    _add_plain_block(doc, res.plain_explanation)

    doc.add_heading("主要発見", level=2)
    for h in res.highlights():
        doc.add_paragraph(h, style="List Bullet")

    if res.recommendations():
        doc.add_heading("推奨アクション", level=2)
        for rec in res.recommendations():
            if not isinstance(rec, Recommendation):
                continue
            p = doc.add_paragraph(style="List Number")
            run = p.add_run(f"[{rec.priority.upper()}] ")
            run.bold = True
            run.font.color.rgb = (
                RGBColor(0xDC, 0x26, 0x26) if rec.priority == "high"
                else RGBColor(0xCA, 0x8A, 0x04) if rec.priority == "medium"
                else RGBColor(0x6B, 0x72, 0x80)
            )
            run = p.add_run(rec.title)
            run.bold = True
            doc.add_paragraph(rec.rationale, style="Normal")

    if res.charts:
        doc.add_heading("チャート", level=2)
        for chart in res.charts:
            png = render_to_png(chart, img_dir)
            try:
                doc.add_picture(str(png), width=Inches(5.8))
            except Exception:
                doc.add_paragraph(f"(チャート {chart.name} を埋め込めませんでした)")
            p = doc.add_paragraph(chart.name)
            for run in p.runs:
                run.italic = True
                run.font.size = Pt(9)
            if chart.description:
                p = doc.add_paragraph(chart.description)
                for run in p.runs:
                    run.italic = True
                    run.font.size = Pt(9)
                    run.font.color.rgb = RGBColor(0x6B, 0x72, 0x80)

    if res.tables:
        doc.add_heading("詳細データ", level=2)
        for table in res.tables:
            doc.add_paragraph(table.name).runs[0].bold = True
            if table.description:
                p = doc.add_paragraph(table.description)
                for run in p.runs:
                    run.italic = True
                    run.font.size = Pt(9)
            _add_dataframe(doc, table.df)
            doc.add_paragraph("")

    if res.methodology:
        doc.add_heading("手法", level=2)
        p = doc.add_paragraph(res.methodology)
        for run in p.runs:
            run.font.size = Pt(10)
            run.font.color.rgb = RGBColor(0x4B, 0x55, 0x63)


def _write_glossary(doc: Document, results: list[AnalysisResult]) -> None:
    aggregated: dict[str, str] = {}
    for res in results:
        for term, definition in res.glossary.items():
            aggregated.setdefault(term, definition)
    if not aggregated:
        return
    doc.add_heading("用語の意味", level=1)
    p = doc.add_paragraph(
        "このレポートで使われた専門用語をやさしい言葉で説明します。"
        "数値や専門用語の解釈に迷ったら、まずここを参照してください。"
    )
    for run in p.runs:
        run.font.size = Pt(10)
        run.italic = True

    for term, definition in sorted(aggregated.items()):
        p = doc.add_paragraph()
        run = p.add_run(term)
        run.bold = True
        run.font.color.rgb = RGBColor(0x4F, 0x46, 0xE5)
        p_body = doc.add_paragraph(definition)
        for run in p_body.runs:
            run.font.size = Pt(10)


def write(payload: AnalysisResult | MultiAnalysisResult, output_path: Path) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    title, results = _ensure_results(payload)
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Noto Sans JP"
    style.font.size = Pt(11)

    h = doc.add_heading(title, level=0)
    h.alignment = WD_ALIGN_PARAGRAPH.CENTER

    p = doc.add_paragraph(f"分析数: {len(results)}")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p = doc.add_paragraph(f"分析タイプ: {', '.join(r.analysis_type for r in results)}")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_heading("エグゼクティブサマリー", level=1)
    for res in results:
        kpi = res.headline_kpi()
        if kpi:
            doc.add_paragraph(
                f"{res.analysis_type.upper()}: {kpi.name} = {kpi.value} {kpi.unit} ({kpi.change})",
                style="List Bullet",
            )
    doc.add_page_break()

    with tempfile.TemporaryDirectory() as tmpdir:
        img_dir = Path(tmpdir)
        for res in results:
            _write_section(doc, res, img_dir)
            doc.add_page_break()

        _write_glossary(doc, results)
        doc.save(output_path)

    return output_path
