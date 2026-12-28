"""Chart kind definitions, locale keys, numeric filtering, and linear regression."""

from __future__ import annotations

import math
from typing import Literal

ChartKind = Literal[
    "line",
    "point",
    "bar",
    "pie",
    "histogram",
    "regression",
    "area",
    "doughnut",
    "stacked_bar",
    "radar",
]
SortOrder = Literal["none", "asc", "desc"]

KIND_TITLES: dict[ChartKind, str] = {
    "line": "Line Chart",
    "point": "Scatter Plot",
    "bar": "Bar Chart",
    "pie": "Pie Chart",
    "histogram": "Histogram",
    "regression": "Linear Regression",
    "area": "Area Chart",
    "doughnut": "Doughnut Chart",
    "stacked_bar": "Stacked Bar Chart",
    "radar": "Radar Chart",
}

KIND_LOCALE_KEYS: dict[ChartKind, str] = {
    "line": "chart_line",
    "point": "chart_point",
    "bar": "chart_bar",
    "pie": "chart_pie",
    "histogram": "chart_histogram",
    "regression": "chart_regression",
    "area": "chart_area",
    "doughnut": "chart_doughnut",
    "stacked_bar": "chart_stacked_bar",
    "radar": "chart_radar",
}


def numeric_series(values: list[float]) -> list[float]:
    """Drop non-finite entries while preserving order."""
    out: list[float] = []
    for v in values:
        f = float(v)
        if math.isfinite(f):
            out.append(f)
    return out


def regression(x_values: list[float], y_values: list[float]) -> tuple[float, float, float]:
    """Least squares linear fit. Returns `(slope, intercept, r_squared)`."""
    pairs = [
        (float(x), float(y))
        for x, y in zip(x_values, y_values, strict=False)
        if math.isfinite(float(x)) and math.isfinite(float(y))
    ]
    n = len(pairs)
    if n < 2:
        raise ValueError("Need at least two data points")
    mx = sum(x for x, _ in pairs) / n
    my = sum(y for _, y in pairs) / n
    sxx = sum((x - mx) ** 2 for x, _ in pairs)
    sxy = sum((x - mx) * (y - my) for x, y in pairs)
    slope = sxy / sxx if sxx > 0.0 else 0.0
    intercept = my - slope * mx
    ss_res = sum((y - (slope * x + intercept)) ** 2 for x, y in pairs)
    ss_tot = sum((y - my) ** 2 for _, y in pairs)
    r_squared = 1.0 - (ss_res / ss_tot) if ss_tot > 0.0 else 1.0
    return float(slope), float(intercept), float(r_squared)
