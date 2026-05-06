"""Shared chart construction helpers for playbooks.

Playbooks build Chart objects via these helpers so reporters get consistent dicts.
The `data` field is a JSON-serialisable dict that reporters render however they like:

- excel reporter renders via xlsxwriter native chart APIs
- word reporter renders via matplotlib then embeds the PNG
- html reporter renders via plotly.js using the same dict shape
"""
from __future__ import annotations

from typing import Any

import pandas as pd

from .schema import Chart


def bar_chart(name: str, x: list, y: list, *, description: str = "",
              x_label: str = "", y_label: str = "", color: str | None = None) -> Chart:
    return Chart(
        name=name,
        type="bar",
        data={"x": x, "y": y, "x_label": x_label, "y_label": y_label, "color": color},
        description=description,
    )


def line_chart(name: str, x: list, y_series: dict[str, list], *, description: str = "",
               x_label: str = "", y_label: str = "") -> Chart:
    return Chart(
        name=name,
        type="line",
        data={"x": x, "series": y_series, "x_label": x_label, "y_label": y_label},
        description=description,
    )


def scatter_chart(name: str, x: list, y: list, *, color: list | None = None,
                  description: str = "", x_label: str = "", y_label: str = "") -> Chart:
    return Chart(
        name=name,
        type="scatter",
        data={"x": x, "y": y, "color": color, "x_label": x_label, "y_label": y_label},
        description=description,
    )


def histogram_chart(name: str, values: list, *, bins: int = 30,
                    description: str = "", x_label: str = "") -> Chart:
    return Chart(
        name=name,
        type="histogram",
        data={"values": values, "bins": bins, "x_label": x_label},
        description=description,
    )


def heatmap_chart(name: str, matrix: list[list[float]], x_labels: list[str], y_labels: list[str],
                  *, description: str = "") -> Chart:
    return Chart(
        name=name,
        type="heatmap",
        data={"matrix": matrix, "x_labels": x_labels, "y_labels": y_labels},
        description=description,
    )


def pie_chart(name: str, labels: list, values: list, *, description: str = "") -> Chart:
    return Chart(
        name=name,
        type="pie",
        data={"labels": labels, "values": values},
        description=description,
    )


def funnel_chart(name: str, stages: list[str], counts: list[int], *,
                 description: str = "") -> Chart:
    return Chart(
        name=name,
        type="funnel",
        data={"stages": stages, "counts": counts},
        description=description,
    )


def survival_chart(name: str, time_points: list[float], survival: list[float], *,
                   confidence_lower: list[float] | None = None,
                   confidence_upper: list[float] | None = None,
                   description: str = "") -> Chart:
    return Chart(
        name=name,
        type="survival",
        data={
            "time_points": time_points,
            "survival": survival,
            "confidence_lower": confidence_lower,
            "confidence_upper": confidence_upper,
        },
        description=description,
    )


def network_chart(name: str, nodes: list[dict], edges: list[dict], *,
                  description: str = "") -> Chart:
    return Chart(
        name=name,
        type="network",
        data={"nodes": nodes, "edges": edges},
        description=description,
    )


def box_chart(name: str, groups: dict[str, list[float]], *, description: str = "",
              y_label: str = "") -> Chart:
    return Chart(
        name=name,
        type="box",
        data={"groups": groups, "y_label": y_label},
        description=description,
    )


def df_to_records(df: pd.DataFrame, max_rows: int = 100) -> list[dict]:
    """Convert a DataFrame to records, capped for chart payloads."""
    return df.head(max_rows).to_dict(orient="records")
