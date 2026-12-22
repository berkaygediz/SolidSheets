"""Chart engine and PNG/SVG export tests (headless Qt)."""

from __future__ import annotations

from pathlib import Path

import pytest

from solidsheets.charts import build_chart, export_chart_png, export_chart_svg, regression
from solidsheets.ui.theme import DARK, HIGH_CONTRAST, LIGHT

pytest.importorskip("pyqtgraph")


@pytest.fixture(scope="module")
def qt_app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_six_chart_kinds_with_themes(qt_app) -> None:
    assert build_chart("line", [1, 4, 2, 8], theme=LIGHT).kind == "line"
    assert build_chart("point", [3, 1, 4, 1, 5], theme=DARK).kind == "point"
    assert build_chart("bar", [5, 3, 8], sort_order="desc", theme=HIGH_CONTRAST).kind == "bar"
    pie = build_chart("pie", [25, 25, 50], sort_order="asc", theme=LIGHT)
    assert pie.kind == "pie" and "total 100" in pie.summary
    hist = build_chart("histogram", [1, 2, 2, 3, 3, 3, 4, 4, 4, 4])
    assert hist.extra["bins"] >= 1
    reg = build_chart("regression", [1, 2, 3, 2, 4, 6], pairs=[(1, 2), (2, 4), (3, 6)])
    assert reg.extra["slope"] == pytest.approx(2.0)


def test_pie_collapses_long_tail_to_other(qt_app) -> None:
    pie = build_chart("pie", [float(i + 1) for i in range(15)])
    assert "10 slices" in pie.summary


def test_chart_export_png_and_svg(qt_app, tmp_path: Path) -> None:
    res = build_chart("bar", [10, 20, 30])
    png = tmp_path / "chart.png"
    svg = tmp_path / "chart.svg"
    export_chart_png(res, str(png), width=600)
    export_chart_svg(res, str(svg))
    assert png.exists() and png.stat().st_size > 100
    assert svg.exists() and "<svg" in svg.read_text(encoding="utf-8")


def test_chart_validation_errors(qt_app) -> None:
    with pytest.raises(ValueError):
        build_chart("line", [])
    with pytest.raises(ValueError):
        build_chart("pie", [0, 0])
    with pytest.raises(ValueError):
        regression([1], [2])
