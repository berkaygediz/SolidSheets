"""Interactive charting package backed by native PySide6 QPainter rendering."""

from __future__ import annotations

from solidsheets.charts.engine import ChartCanvasWidget, ChartResult, build_chart
from solidsheets.charts.export import export_chart_png, export_chart_svg
from solidsheets.charts.extractor import extract_chart_data
from solidsheets.charts.kinds import (
    KIND_LOCALE_KEYS,
    KIND_TITLES,
    ChartKind,
    SortOrder,
    numeric_series,
    regression,
)

__all__ = [
    "KIND_LOCALE_KEYS",
    "KIND_TITLES",
    "ChartCanvasWidget",
    "ChartKind",
    "ChartResult",
    "SortOrder",
    "build_chart",
    "export_chart_png",
    "export_chart_svg",
    "extract_chart_data",
    "numeric_series",
    "regression",
]
