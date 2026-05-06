"""Render Chart objects to matplotlib (for xlsx/docx/pdf) or plotly dicts (for html)."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless backend
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager as _fm  # noqa: E402

from .schema import Chart  # noqa: E402


def _configure_japanese_font() -> None:
    """Try to set a Japanese-capable font so CJK glyphs render in saved figures."""
    candidates = (
        "Hiragino Sans", "Hiragino Maru Gothic ProN", "Hiragino Kaku Gothic ProN",
        "Noto Sans JP", "Noto Sans CJK JP", "Yu Gothic", "Meiryo",
        "IPAexGothic", "TakaoPGothic", "MS Gothic", "Osaka",
    )
    available = {f.name for f in _fm.fontManager.ttflist}
    for name in candidates:
        if name in available:
            plt.rcParams["font.family"] = [name, "DejaVu Sans"]
            plt.rcParams["axes.unicode_minus"] = False
            return
    # Fallback: just suppress the unicode_minus issue
    plt.rcParams["axes.unicode_minus"] = False


_configure_japanese_font()


def _setup_axes(ax, chart: Chart) -> None:
    if chart.data.get("x_label"):
        ax.set_xlabel(chart.data["x_label"])
    if chart.data.get("y_label"):
        ax.set_ylabel(chart.data["y_label"])
    ax.set_title(chart.name)


def render_to_png(chart: Chart, output_dir: Path, *, dpi: int = 150) -> Path:
    """Render a Chart to a PNG file, return its path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    safe_name = "".join(c if c.isalnum() else "_" for c in chart.name)[:60]
    out = output_dir / f"{safe_name}.png"

    fig, ax = plt.subplots(figsize=(8, 4.5))
    data = chart.data

    if chart.type == "bar":
        x_labels = [str(v) for v in data.get("x", [])]
        y = data.get("y", [])
        ax.bar(range(len(x_labels)), y, color=data.get("color") or "#3b82f6")
        ax.set_xticks(range(len(x_labels)))
        ax.set_xticklabels(x_labels, rotation=30, ha="right")
        _setup_axes(ax, chart)

    elif chart.type == "line":
        x = data.get("x", [])
        for name, ys in (data.get("series") or {}).items():
            ax.plot(x, ys, label=str(name), marker="o", markersize=3)
        ax.legend()
        _setup_axes(ax, chart)

    elif chart.type == "scatter":
        x = data.get("x", [])
        y = data.get("y", [])
        c = data.get("color")
        ax.scatter(x, y, c=c if c else "#3b82f6", alpha=0.6, s=20,
                    cmap="tab10" if c else None)
        _setup_axes(ax, chart)

    elif chart.type == "histogram":
        ax.hist(data.get("values", []), bins=data.get("bins", 30),
                 color="#3b82f6", edgecolor="white")
        _setup_axes(ax, chart)

    elif chart.type == "heatmap":
        matrix = data.get("matrix", [])
        if matrix:
            im = ax.imshow(matrix, cmap="RdYlBu_r", aspect="auto")
            ax.set_xticks(range(len(data.get("x_labels", []))))
            ax.set_xticklabels(data.get("x_labels", []), rotation=45, ha="right")
            ax.set_yticks(range(len(data.get("y_labels", []))))
            ax.set_yticklabels(data.get("y_labels", []))
            fig.colorbar(im, ax=ax)
        ax.set_title(chart.name)

    elif chart.type == "pie":
        labels = data.get("labels", [])
        values = data.get("values", [])
        ax.pie(values, labels=[str(l) for l in labels], autopct="%1.1f%%",
                colors=plt.cm.Set3.colors)
        ax.set_title(chart.name)

    elif chart.type == "box":
        groups = data.get("groups", {})
        if groups:
            ax.boxplot(list(groups.values()), labels=[str(k) for k in groups.keys()])
        _setup_axes(ax, chart)

    elif chart.type == "funnel":
        stages = data.get("stages", [])
        counts = data.get("counts", [])
        if stages and counts:
            y_pos = range(len(stages))
            ax.barh(y_pos, counts, color="#3b82f6")
            ax.set_yticks(y_pos)
            ax.set_yticklabels(stages)
            ax.invert_yaxis()
            for i, c in enumerate(counts):
                ax.text(c, i, f" {c:,}", va="center")
        ax.set_title(chart.name)

    elif chart.type == "survival":
        t = data.get("time_points", [])
        s = data.get("survival", [])
        ax.plot(t, s, color="#1e40af", linewidth=2, label="Survival")
        lower = data.get("confidence_lower")
        upper = data.get("confidence_upper")
        if lower and upper:
            ax.fill_between(t, lower, upper, color="#1e40af", alpha=0.2, label="95% CI")
        ax.set_ylabel("生存率")
        ax.set_xlabel("経過日数")
        ax.set_ylim(0, 1.05)
        ax.legend()
        ax.set_title(chart.name)

    elif chart.type == "network":
        try:
            import networkx as nx
        except ImportError:
            ax.text(0.5, 0.5, "networkx not installed",
                    ha="center", va="center", transform=ax.transAxes)
            ax.set_title(chart.name)
        else:
            g = nx.DiGraph()
            for n in data.get("nodes", []):
                g.add_node(n["id"])
            for e in data.get("edges", []):
                g.add_edge(e["source"], e["target"], weight=e.get("weight", 1))
            if g.number_of_nodes() > 0:
                pos = nx.spring_layout(g, k=0.5, seed=42)
                nx.draw_networkx_nodes(g, pos, ax=ax, node_color="#93c5fd", node_size=400)
                nx.draw_networkx_labels(g, pos, ax=ax, font_size=8)
                weights = [d.get("weight", 1) for _, _, d in g.edges(data=True)]
                if weights:
                    max_w = max(weights)
                    widths = [1 + 3 * (w / max_w) for w in weights]
                    nx.draw_networkx_edges(g, pos, ax=ax, width=widths, alpha=0.6,
                                            arrows=True, arrowsize=12)
            ax.set_title(chart.name)
            ax.axis("off")

    else:
        ax.text(0.5, 0.5, f"Unsupported chart type: {chart.type}",
                ha="center", va="center", transform=ax.transAxes)
        ax.set_title(chart.name)

    fig.tight_layout()
    fig.savefig(out, dpi=dpi, bbox_inches="tight")
    plt.close(fig)

    chart.fig_path = str(out)
    return out


def render_to_plotly_dict(chart: Chart) -> dict:
    """Convert Chart to a plotly figure dict (for HTML reporter)."""
    data = chart.data
    fig: dict = {"data": [], "layout": {"title": {"text": chart.name}}}

    if chart.type == "bar":
        fig["data"] = [{"type": "bar", "x": data.get("x", []), "y": data.get("y", []),
                          "marker": {"color": "#3b82f6"}}]
        fig["layout"]["xaxis"] = {"title": data.get("x_label", "")}
        fig["layout"]["yaxis"] = {"title": data.get("y_label", "")}

    elif chart.type == "line":
        fig["data"] = [
            {"type": "scatter", "mode": "lines+markers",
              "name": str(name), "x": data.get("x", []), "y": ys}
            for name, ys in (data.get("series") or {}).items()
        ]
        fig["layout"]["xaxis"] = {"title": data.get("x_label", "")}
        fig["layout"]["yaxis"] = {"title": data.get("y_label", "")}

    elif chart.type == "scatter":
        marker = {"size": 6, "opacity": 0.6}
        if data.get("color"):
            marker["color"] = data["color"]
            marker["colorscale"] = "Viridis"
        fig["data"] = [{"type": "scatter", "mode": "markers",
                          "x": data.get("x", []), "y": data.get("y", []),
                          "marker": marker}]
        fig["layout"]["xaxis"] = {"title": data.get("x_label", "")}
        fig["layout"]["yaxis"] = {"title": data.get("y_label", "")}

    elif chart.type == "histogram":
        fig["data"] = [{"type": "histogram", "x": data.get("values", []),
                          "nbinsx": data.get("bins", 30),
                          "marker": {"color": "#3b82f6"}}]
        fig["layout"]["xaxis"] = {"title": data.get("x_label", "")}

    elif chart.type == "heatmap":
        fig["data"] = [{"type": "heatmap", "z": data.get("matrix", []),
                          "x": data.get("x_labels", []),
                          "y": data.get("y_labels", []),
                          "colorscale": "RdBu_r"}]

    elif chart.type == "pie":
        fig["data"] = [{"type": "pie", "labels": data.get("labels", []),
                          "values": data.get("values", [])}]

    elif chart.type == "box":
        groups = data.get("groups", {})
        fig["data"] = [{"type": "box", "y": values, "name": str(name)}
                        for name, values in groups.items()]
        fig["layout"]["yaxis"] = {"title": data.get("y_label", "")}

    elif chart.type == "funnel":
        fig["data"] = [{"type": "funnel", "y": data.get("stages", []),
                          "x": data.get("counts", [])}]

    elif chart.type == "survival":
        fig["data"] = [
            {"type": "scatter", "mode": "lines",
              "x": data.get("time_points", []),
              "y": data.get("survival", []),
              "name": "Survival",
              "line": {"color": "#1e40af", "width": 2}},
        ]
        if data.get("confidence_lower") and data.get("confidence_upper"):
            fig["data"].extend([
                {"type": "scatter", "mode": "lines",
                  "x": data["time_points"], "y": data["confidence_upper"],
                  "name": "Upper CI", "line": {"width": 0}, "showlegend": False},
                {"type": "scatter", "mode": "lines",
                  "x": data["time_points"], "y": data["confidence_lower"],
                  "fill": "tonexty", "fillcolor": "rgba(30,64,175,0.2)",
                  "name": "95% CI", "line": {"width": 0}},
            ])

    elif chart.type == "network":
        # Plotly representation: nodes as scatter, edges as separate scatter (line segments)
        nodes = data.get("nodes", [])
        edges = data.get("edges", [])
        if nodes:
            try:
                import networkx as nx
                g = nx.DiGraph()
                for n in nodes:
                    g.add_node(n["id"])
                for e in edges:
                    g.add_edge(e["source"], e["target"], weight=e.get("weight", 1))
                pos = nx.spring_layout(g, k=0.5, seed=42)
                edge_x, edge_y = [], []
                for u, v in g.edges():
                    edge_x.extend([pos[u][0], pos[v][0], None])
                    edge_y.extend([pos[u][1], pos[v][1], None])
                fig["data"] = [
                    {"type": "scatter", "mode": "lines",
                      "x": edge_x, "y": edge_y, "line": {"color": "#94a3b8", "width": 1},
                      "hoverinfo": "none", "showlegend": False},
                    {"type": "scatter", "mode": "markers+text",
                      "x": [pos[n["id"]][0] for n in nodes],
                      "y": [pos[n["id"]][1] for n in nodes],
                      "text": [n.get("label", n["id"]) for n in nodes],
                      "textposition": "top center",
                      "marker": {"size": 20, "color": "#3b82f6"}},
                ]
                fig["layout"]["showlegend"] = False
                fig["layout"]["xaxis"] = {"showgrid": False, "zeroline": False, "showticklabels": False}
                fig["layout"]["yaxis"] = {"showgrid": False, "zeroline": False, "showticklabels": False}
            except ImportError:
                pass

    return fig
