"""Chart kind definitions, locale keys, numeric filtering, and linear regression."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

try:
    import numpy as np
except ImportError:
    np = None  # type: ignore[assignment]

if TYPE_CHECKING:
    import numpy as _np

ChartKind = Literal["line", "point", "bar", "pie", "histogram", "regression"]
SortOrder = Literal["none", "asc", "desc"]

KIND_TITLES: dict[ChartKind, str] = {
    "line": "Line Chart",
    "point": "Scatter Plot",
    "bar": "Bar Chart",
    "pie": "Pie Chart",
    "histogram": "Histogram",
    "regression": "Linear Regression",
}

KIND_LOCALE_KEYS: dict[ChartKind, str] = {
    "line": "chart_line",
    "point": "chart_point",
    "bar": "chart_bar",
    "pie": "chart_pie",
    "histogram": "chart_histogram",
    "regression": "chart_regression",
}


def numeric_series(values: list[float]) -> _np.ndarray:
    """Drop non-finite entries while preserving order."""
    if np is None:
        raise RuntimeError("NumPy is required for chart series")
    array = np.asarray(values, dtype=float)
    return array[np.isfinite(array)]


def regression(x_values: list[float], y_values: list[float]) -> tuple[float, float, float]:
    """Least squares linear fit. Returns `(slope, intercept, r_squared)`."""
    if np is None:
        raise RuntimeError("NumPy is required for regression")
    x = np.asarray(x_values, dtype=float)
    y = np.asarray(y_values, dtype=float)
    mask = np.isfinite(x) & np.isfinite(y)
    x, y = x[mask], y[mask]
    if x.size < 2:
        raise ValueError("Need at least two data points")
    slope, intercept = np.polyfit(x, y, 1)
    predicted = slope * x + intercept
    ss_res = float(np.sum((y - predicted) ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r_squared = 1.0 - ss_res / ss_tot if ss_tot else 1.0
    return float(slope), float(intercept), r_squared
