"""HTML reporter — single-file interactive dashboard with Plotly + やさしい解説 + 用語集."""
from __future__ import annotations

import html
import json
from pathlib import Path

import pandas as pd

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from common.chart_renderer import render_to_plotly_dict  # noqa: E402
from common.schema import (  # noqa: E402
    AnalysisResult, KPI, MultiAnalysisResult, PlainExplanation, Recommendation,
)


_BASE_HTML = """<!doctype html>
<html lang=\"ja\"><head>
<meta charset=\"utf-8\" />
<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
<title>{title}</title>
<script src=\"https://cdn.plot.ly/plotly-2.30.0.min.js\"></script>
<style>
  :root {{
    --bg: #fafafa; --card: #ffffff; --border: #e5e7eb;
    --primary: #1e40af; --accent: #3b82f6; --text: #0f172a;
    --muted: #6b7280; --kpi-bg: #eff6ff; --reco-bg: #fef3c7;
    --plain-bg: #f0fdf4; --plain-border: #10b981;
    --glossary-bg: #f5f3ff; --glossary-border: #8b5cf6;
    --high: #dc2626; --med: #ca8a04; --low: #6b7280;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; font-family: -apple-system, "Noto Sans JP", "Hiragino Sans", sans-serif;
    background: var(--bg); color: var(--text); line-height: 1.7;
  }}
  .layout {{ display: flex; min-height: 100vh; }}
  nav {{
    width: 220px; flex: none; background: #0f172a; color: #e2e8f0;
    padding: 24px 16px; position: sticky; top: 0; height: 100vh; overflow-y: auto;
  }}
  nav h1 {{ font-size: 14px; letter-spacing: 0.1em; opacity: .7; margin: 0 0 16px; text-transform: uppercase; }}
  nav a {{
    display: block; color: #cbd5e1; text-decoration: none; padding: 8px 12px;
    border-radius: 6px; margin-bottom: 4px; font-size: 14px;
  }}
  nav a:hover, nav a.active {{ background: #1e293b; color: white; }}
  main {{ flex: 1; padding: 32px 48px; max-width: 1200px; }}
  h1.report-title {{ font-size: 28px; margin: 0 0 4px; font-weight: 700; }}
  .meta {{ color: var(--muted); font-size: 13px; margin-bottom: 32px; }}
  section {{ margin-bottom: 64px; padding-bottom: 32px; border-bottom: 1px solid var(--border); }}
  section h2 {{ font-size: 22px; margin: 0 0 24px; color: var(--primary); }}
  .kpi {{ background: var(--kpi-bg); padding: 24px; border-radius: 12px; margin-bottom: 24px; text-align: center; }}
  .kpi .name {{ font-size: 13px; color: var(--muted); text-transform: uppercase; letter-spacing: .05em; }}
  .kpi .value {{ font-size: 36px; font-weight: 700; color: var(--primary); margin: 4px 0; }}
  .kpi .change {{ font-size: 13px; color: var(--muted); }}
  h3 {{ font-size: 16px; margin: 24px 0 12px; }}

  /* Plain explanation block */
  .plain-block {{ background: var(--plain-bg); border-left: 4px solid var(--plain-border); border-radius: 6px; padding: 20px 24px; margin: 24px 0; }}
  .plain-block .plain-title {{ font-weight: 700; font-size: 16px; color: #065f46; margin-bottom: 12px; display: flex; align-items: center; gap: 8px; }}
  .plain-block .plain-title::before {{ content: "💡"; }}
  .plain-block .plain-row {{ margin-bottom: 12px; }}
  .plain-block .plain-row:last-child {{ margin-bottom: 0; }}
  .plain-block .plain-label {{ font-weight: 600; color: #047857; margin-bottom: 4px; font-size: 14px; }}
  .plain-block .plain-body {{ font-size: 14px; color: #1f2937; }}
  .plain-block.caveat .plain-label {{ color: #92400e; }}

  ul.highlights {{ padding-left: 20px; }}
  ul.highlights li {{ margin-bottom: 4px; }}
  .recos {{ display: flex; flex-direction: column; gap: 12px; margin: 16px 0 32px; }}
  .reco {{ background: var(--reco-bg); border-radius: 8px; padding: 16px; border-left: 4px solid var(--med); }}
  .reco.high {{ border-left-color: var(--high); }}
  .reco.low {{ border-left-color: var(--low); }}
  .reco .title {{ font-weight: 600; margin-bottom: 4px; }}
  .reco .rationale {{ font-size: 13px; color: #4b5563; }}
  .chart-wrap {{ background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px; margin-bottom: 16px; }}
  .chart-desc {{ color: var(--muted); font-size: 12px; margin-top: 8px; }}
  table.df {{ width: 100%; border-collapse: collapse; font-size: 13px; margin-bottom: 24px; }}
  table.df thead {{ background: #1e3a8a; color: white; }}
  table.df th, table.df td {{ padding: 8px 12px; border-bottom: 1px solid var(--border); text-align: left; }}
  table.df tbody tr:nth-child(even) {{ background: #f9fafb; }}
  details.methodology {{ background: var(--card); border: 1px solid var(--border); border-radius: 8px; padding: 12px 16px; margin-top: 16px; }}
  details.methodology summary {{ cursor: pointer; font-weight: 600; color: var(--primary); }}
  .table-name {{ font-weight: 600; margin-top: 16px; }}
  .table-desc {{ color: var(--muted); font-size: 12px; margin-bottom: 8px; }}

  /* Glossary */
  .glossary {{ background: var(--glossary-bg); border-radius: 12px; padding: 24px; margin-top: 32px; }}
  .glossary h2 {{ color: #5b21b6; margin: 0 0 16px; font-size: 22px; }}
  .glossary p.intro {{ color: #4b5563; font-size: 14px; margin-bottom: 24px; }}
  .glossary-item {{ margin-bottom: 16px; padding-bottom: 12px; border-bottom: 1px solid #e9d5ff; }}
  .glossary-item:last-child {{ border-bottom: none; }}
  .glossary-term {{ font-weight: 700; color: #6d28d9; margin-bottom: 4px; }}
  .glossary-def {{ color: #1f2937; font-size: 14px; }}
</style>
</head>
<body>
<div class=\"layout\">
  <nav>
    <h1>Sections</h1>
    {nav_links}
    {glossary_link}
  </nav>
  <main>
    <h1 class=\"report-title\">{title}</h1>
    <div class=\"meta\">分析数: {n_analyses} ・ 分析タイプ: {analysis_types}</div>
    {sections}
    {glossary_section}
  </main>
</div>
<script>
  document.querySelectorAll('nav a').forEach(a => {{
    a.addEventListener('click', e => {{
      document.querySelectorAll('nav a').forEach(x => x.classList.remove('active'));
      a.classList.add('active');
    }});
  }});
</script>
</body></html>
"""


def _render_table(df: pd.DataFrame) -> str:
    if df.empty:
        return "<p><em>(no data)</em></p>"
    return df.head(100).to_html(classes="df", index=False, escape=True)


def _render_kpi(kpi: KPI | None) -> str:
    if not kpi:
        return ""
    return (
        f"<div class=\"kpi\">"
        f"<div class=\"name\">{html.escape(kpi.name)}</div>"
        f"<div class=\"value\">{html.escape(str(kpi.value))} <span style='font-size:18px'>{html.escape(kpi.unit)}</span></div>"
        f"<div class=\"change\">{html.escape(kpi.change)}</div>"
        f"</div>"
    )


def _render_plain_block(pe: PlainExplanation) -> str:
    sections = [
        ("✓ 何をしたか", pe.what_we_did, ""),
        ("✓ 何が分かったか", pe.what_we_found, ""),
        ("✓ どうすれば良いか", pe.what_to_do, ""),
        ("⚠ 結果を読む時の注意", pe.caveats, "caveat"),
    ]
    body_html = []
    for label, body, css_class in sections:
        if not body:
            continue
        body_html.append(
            f"<div class=\"plain-row\">"
            f"<div class=\"plain-label\">{html.escape(label)}</div>"
            f"<div class=\"plain-body\">{html.escape(body)}</div>"
            f"</div>"
        )
    if not body_html:
        return ""
    return (
        "<div class=\"plain-block\">"
        "<div class=\"plain-title\">やさしい解説</div>"
        + "".join(body_html)
        + "</div>"
    )


def _render_chart(chart, idx: int) -> str:
    fig_dict = render_to_plotly_dict(chart)
    div_id = f"chart-{idx}"
    fig_json = json.dumps(fig_dict, ensure_ascii=False, default=str)
    return (
        f"<div class=\"chart-wrap\">"
        f"<div id=\"{div_id}\" style=\"width:100%;height:420px;\"></div>"
        f"<div class=\"chart-desc\">{html.escape(chart.description)}</div>"
        f"<script>Plotly.newPlot('{div_id}', {fig_json}.data, {fig_json}.layout, {{responsive:true}});</script>"
        f"</div>"
    )


def _render_recommendations(recs) -> str:
    if not recs:
        return ""
    items = []
    for rec in recs:
        if not isinstance(rec, Recommendation):
            continue
        items.append(
            f"<div class=\"reco {rec.priority}\">"
            f"<div class=\"title\">[{rec.priority.upper()}] {html.escape(rec.title)}</div>"
            f"<div class=\"rationale\">{html.escape(rec.rationale)}</div>"
            f"</div>"
        )
    if not items:
        return ""
    return "<h3>推奨アクション</h3><div class=\"recos\">" + "".join(items) + "</div>"


def _render_section(res: AnalysisResult, chart_idx: int) -> tuple[str, int]:
    parts = [f"<section id=\"{res.analysis_type}\"><h2>{res.analysis_type.upper()}</h2>"]
    parts.append(_render_kpi(res.headline_kpi()))
    parts.append(_render_plain_block(res.plain_explanation))

    highlights = res.highlights()
    if highlights:
        parts.append("<h3>主要発見</h3><ul class=\"highlights\">")
        for h in highlights:
            parts.append(f"<li>{html.escape(h)}</li>")
        parts.append("</ul>")

    parts.append(_render_recommendations(res.recommendations()))

    if res.charts:
        parts.append("<h3>チャート</h3>")
        for chart in res.charts:
            parts.append(_render_chart(chart, chart_idx))
            chart_idx += 1

    if res.tables:
        parts.append("<h3>詳細データ</h3>")
        for table in res.tables:
            parts.append(f"<div class=\"table-name\">{html.escape(table.name)}</div>")
            if table.description:
                parts.append(f"<div class=\"table-desc\">{html.escape(table.description)}</div>")
            parts.append(_render_table(table.df))

    if res.methodology:
        parts.append(
            f"<details class=\"methodology\"><summary>手法</summary>"
            f"<p>{html.escape(res.methodology)}</p></details>"
        )

    parts.append("</section>")
    return "".join(parts), chart_idx


def _render_glossary(results: list[AnalysisResult]) -> tuple[str, str]:
    """Returns (sidebar link, glossary section). Empty strings if no glossary."""
    aggregated: dict[str, str] = {}
    for res in results:
        for term, definition in res.glossary.items():
            aggregated.setdefault(term, definition)
    if not aggregated:
        return "", ""

    items = []
    for term, definition in sorted(aggregated.items()):
        items.append(
            f"<div class=\"glossary-item\">"
            f"<div class=\"glossary-term\">{html.escape(term)}</div>"
            f"<div class=\"glossary-def\">{html.escape(definition)}</div>"
            f"</div>"
        )

    section = (
        "<div id=\"glossary\" class=\"glossary\">"
        "<h2>用語の意味</h2>"
        "<p class=\"intro\">"
        "このレポートで使われた専門用語をやさしい言葉で説明します。"
        "数値や用語の解釈に迷ったら、まずここを参照してください。"
        "</p>"
        + "".join(items) +
        "</div>"
    )
    link = "<a href=\"#glossary\">📖 用語の意味</a>"
    return link, section


def _ensure_results(payload):
    if isinstance(payload, MultiAnalysisResult):
        return payload.title, payload.results
    return payload.analysis_type.upper(), [payload]


def write(payload: AnalysisResult | MultiAnalysisResult, output_path: Path) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    title, results = _ensure_results(payload)

    nav_links = "".join(
        f"<a href=\"#{r.analysis_type}\">{html.escape(r.analysis_type.upper())}</a>"
        for r in results
    )
    chart_idx = 0
    sections_html: list[str] = []
    for res in results:
        section_html, chart_idx = _render_section(res, chart_idx)
        sections_html.append(section_html)

    glossary_link, glossary_section = _render_glossary(results)

    output_path.write_text(_BASE_HTML.format(
        title=html.escape(title),
        nav_links=nav_links,
        glossary_link=glossary_link,
        n_analyses=len(results),
        analysis_types=", ".join(r.analysis_type for r in results),
        sections="".join(sections_html),
        glossary_section=glossary_section,
    ), encoding="utf-8")
    return output_path
