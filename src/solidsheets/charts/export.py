"""PNG and SVG exporters for native QPainter ChartResult widgets."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgGenerator

from solidsheets.charts.engine import ChartResult


def export_chart_png(result: ChartResult, path: str, width: int = 1400) -> None:
    """Export a chart to PNG at the requested pixel width using QPainter."""
    w = max(200, width)
    h = max(140, int(round(w * 0.65)))
    image = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    try:
        result.widget.paint_into(painter, QRectF(0.0, 0.0, float(w), float(h)))
    finally:
        painter.end()
    if not image.save(path, "PNG"):
        raise OSError(f"Failed to write PNG chart to {path}")


def export_chart_svg(result: ChartResult, path: str) -> None:
    """Export a chart widget directly to scalable vector SVG using QtSvg."""
    size = result.widget.size()
    w = max(600, size.width())
    h = max(400, size.height())

    generator = QSvgGenerator()
    generator.setFileName(path)
    generator.setSize(QSize(w, h))
    generator.setViewBox(QRectF(0.0, 0.0, float(w), float(h)))
    generator.setTitle(result.title)

    painter = QPainter(generator)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    try:
        result.widget.paint_into(painter, QRectF(0.0, 0.0, float(w), float(h)))
    finally:
        painter.end()
