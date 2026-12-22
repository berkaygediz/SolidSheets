"""PNG and SVG exporters for rendered pyqtgraph ChartResult widgets."""

from __future__ import annotations

try:
    from pyqtgraph.exporters import ImageExporter
except ImportError:
    ImageExporter = None  # type: ignore[assignment]
from PySide6.QtCore import QRectF, QSize
from PySide6.QtGui import QPainter
from PySide6.QtSvg import QSvgGenerator

from solidsheets.charts.engine import ChartResult


def export_chart_png(result: ChartResult, path: str, width: int = 1400) -> None:
    """Export a chart to PNG at the requested pixel width."""
    if ImageExporter is None:
        raise RuntimeError("PNG export requires pyqtgraph")
    exporter = ImageExporter(result.widget.plotItem)
    exporter.parameters()["width"] = max(200, width)
    exporter.export(path)


def export_chart_svg(result: ChartResult, path: str) -> None:
    """Export a chart widget directly to scalable vector SVG using QtSvg."""
    size = result.widget.size()
    w = max(600, size.width())
    h = max(400, size.height())
    result.widget.resize(w, h)

    generator = QSvgGenerator()
    generator.setFileName(path)
    generator.setSize(QSize(w, h))
    generator.setViewBox(QRectF(0, 0, w, h))
    generator.setTitle(result.title)

    painter = QPainter(generator)
    try:
        result.widget.render(painter)
    finally:
        painter.end()
