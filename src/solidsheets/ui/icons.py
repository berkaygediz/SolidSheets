"""Lightweight monochrome QPainter vector icons crisp on Windows, Linux, and Android."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def _canvas(size: int) -> tuple[QPixmap, QPainter]:
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    return pix, p


def _pen(color_hex: str, width: float = 1.6) -> QPen:
    return QPen(
        QColor(color_hex),
        width,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )


def chevron_icon(color_hex: str, up: bool = False, size: int = 12) -> QIcon:
    """Draw a crisp up/down chevron icon in `color_hex`."""
    pix, p = _canvas(size)
    p.setPen(_pen(color_hex, 1.6))
    mid = size / 2.0
    m = size * 0.22
    y_top, y_bot = size * 0.34, size * 0.66
    pts = (
        [QPointF(m, y_bot), QPointF(mid, y_top), QPointF(size - m, y_bot)]
        if up
        else [QPointF(m, y_top), QPointF(mid, y_bot), QPointF(size - m, y_top)]
    )
    p.drawPolyline(pts)
    p.end()
    return QIcon(pix)


def hamburger_icon(color_hex: str, size: int = 14) -> QIcon:
    """Draw a crisp 3-bar menu icon in `color_hex`."""
    pix, p = _canvas(size)
    p.setPen(_pen(color_hex, 1.6))
    for y in (size * 0.25, size * 0.50, size * 0.75):
        p.drawLine(QPointF(size * 0.16, y), QPointF(size * 0.84, y))
    p.end()
    return QIcon(pix)


def more_vert_icon(color_hex: str, size: int = 16) -> QIcon:
    """Draw a crisp vertical three-dot overflow icon (matching  ⋮ button)."""
    pix, p = _canvas(size)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color_hex))
    cx = size * 0.5
    r = max(1.3, size * 0.085)
    for y in (size * 0.24, size * 0.50, size * 0.76):
        p.drawEllipse(QPointF(cx, y), r, r)
    p.end()
    return QIcon(pix)


def line_icon(name: str, color_hex: str, size: int = 20) -> QIcon:
    """Draw crisp monochrome layout-consistent line icons without external asset files."""
    pix, p = _canvas(size)
    s = float(size)
    p.setPen(_pen(color_hex, max(1.3, s * 0.075)))
    p.setBrush(Qt.BrushStyle.NoBrush)

    if name == "new":
        path = QPainterPath()
        path.moveTo(s * 0.25, s * 0.12)
        path.lineTo(s * 0.62, s * 0.12)
        path.lineTo(s * 0.78, s * 0.28)
        path.lineTo(s * 0.78, s * 0.88)
        path.lineTo(s * 0.25, s * 0.88)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(s * 0.62, s * 0.12), QPointF(s * 0.62, s * 0.28))
        p.drawLine(QPointF(s * 0.62, s * 0.28), QPointF(s * 0.78, s * 0.28))
    elif name == "open":
        path = QPainterPath()
        path.moveTo(s * 0.12, s * 0.28)
        path.lineTo(s * 0.42, s * 0.28)
        path.lineTo(s * 0.50, s * 0.36)
        path.lineTo(s * 0.86, s * 0.36)
        path.lineTo(s * 0.86, s * 0.82)
        path.lineTo(s * 0.12, s * 0.82)
        path.closeSubpath()
        p.drawPath(path)
    elif name in ("save", "save_as"):
        p.drawRoundedRect(QRectF(s * 0.18, s * 0.16, s * 0.64, s * 0.68), s * 0.07, s * 0.07)
        p.drawRect(QRectF(s * 0.30, s * 0.16, s * 0.34, s * 0.22))
        p.drawRect(QRectF(s * 0.30, s * 0.54, s * 0.40, s * 0.30))
        if name == "save_as":
            p.drawLine(QPointF(s * 0.70, s * 0.24), QPointF(s * 0.70, s * 0.38))
            p.drawLine(QPointF(s * 0.63, s * 0.31), QPointF(s * 0.77, s * 0.31))
    elif name == "print":
        p.drawRect(QRectF(s * 0.28, s * 0.14, s * 0.44, s * 0.22))
        p.drawRoundedRect(QRectF(s * 0.16, s * 0.36, s * 0.68, s * 0.32), s * 0.06, s * 0.06)
        p.drawRect(QRectF(s * 0.28, s * 0.56, s * 0.44, s * 0.30))
        p.drawLine(QPointF(s * 0.36, s * 0.66), QPointF(s * 0.64, s * 0.66))
        p.drawLine(QPointF(s * 0.36, s * 0.76), QPointF(s * 0.64, s * 0.76))
    elif name in ("undo", "back_undo"):
        p.drawArc(QRectF(s * 0.24, s * 0.34, s * 0.56, s * 0.42), 90 * 16, -180 * 16)
        p.drawLine(QPointF(s * 0.24, s * 0.34), QPointF(s * 0.56, s * 0.34))
        p.drawLine(QPointF(s * 0.24, s * 0.34), QPointF(s * 0.38, s * 0.20))
        p.drawLine(QPointF(s * 0.24, s * 0.34), QPointF(s * 0.38, s * 0.48))
        p.drawLine(QPointF(s * 0.28, s * 0.76), QPointF(s * 0.56, s * 0.76))
    elif name == "redo":
        p.drawArc(QRectF(s * 0.20, s * 0.34, s * 0.56, s * 0.42), 90 * 16, 180 * 16)
        p.drawLine(QPointF(s * 0.76, s * 0.34), QPointF(s * 0.44, s * 0.34))
        p.drawLine(QPointF(s * 0.76, s * 0.34), QPointF(s * 0.62, s * 0.20))
        p.drawLine(QPointF(s * 0.76, s * 0.34), QPointF(s * 0.62, s * 0.48))
        p.drawLine(QPointF(s * 0.72, s * 0.76), QPointF(s * 0.44, s * 0.76))
    elif name == "settings":
        import math

        cx, cy = s * 0.5, s * 0.5
        p.drawEllipse(QPointF(cx, cy), s * 0.16, s * 0.16)
        for i in range(8):
            ang = i * math.pi / 4.0
            r1, r2 = s * 0.26, s * 0.38
            p.drawLine(
                QPointF(cx + math.cos(ang) * r1, cy + math.sin(ang) * r1),
                QPointF(cx + math.cos(ang) * r2, cy + math.sin(ang) * r2),
            )
    elif name == "paste":
        p.drawRoundedRect(QRectF(s * 0.22, s * 0.24, s * 0.56, s * 0.62), s * 0.06, s * 0.06)
        p.drawRoundedRect(QRectF(s * 0.36, s * 0.14, s * 0.28, s * 0.14), s * 0.04, s * 0.04)
    elif name == "copy":
        p.drawRoundedRect(QRectF(s * 0.30, s * 0.16, s * 0.48, s * 0.56), s * 0.05, s * 0.05)
        p.drawRoundedRect(QRectF(s * 0.20, s * 0.30, s * 0.48, s * 0.56), s * 0.05, s * 0.05)
    elif name == "cut":
        p.drawEllipse(QPointF(s * 0.30, s * 0.72), s * 0.11, s * 0.11)
        p.drawEllipse(QPointF(s * 0.70, s * 0.72), s * 0.11, s * 0.11)
        p.drawLine(QPointF(s * 0.36, s * 0.62), QPointF(s * 0.70, s * 0.18))
        p.drawLine(QPointF(s * 0.64, s * 0.62), QPointF(s * 0.30, s * 0.18))
    elif name == "find":
        p.drawEllipse(QPointF(s * 0.44, s * 0.44), s * 0.24, s * 0.24)
        p.drawLine(QPointF(s * 0.62, s * 0.62), QPointF(s * 0.84, s * 0.84))
    elif name == "replace":
        p.drawLine(QPointF(s * 0.20, s * 0.36), QPointF(s * 0.78, s * 0.36))
        p.drawLine(QPointF(s * 0.66, s * 0.24), QPointF(s * 0.78, s * 0.36))
        p.drawLine(QPointF(s * 0.80, s * 0.64), QPointF(s * 0.22, s * 0.64))
        p.drawLine(QPointF(s * 0.34, s * 0.76), QPointF(s * 0.22, s * 0.64))
    elif name == "goto":
        p.drawRect(QRectF(s * 0.18, s * 0.22, s * 0.64, s * 0.56))
        p.drawLine(QPointF(s * 0.50, s * 0.22), QPointF(s * 0.50, s * 0.78))
        p.drawLine(QPointF(s * 0.18, s * 0.50), QPointF(s * 0.82, s * 0.50))
    elif name == "select_all":
        p.drawRect(QRectF(s * 0.20, s * 0.20, s * 0.60, s * 0.60))
        p.drawLine(QPointF(s * 0.34, s * 0.40), QPointF(s * 0.66, s * 0.40))
        p.drawLine(QPointF(s * 0.34, s * 0.58), QPointF(s * 0.66, s * 0.58))
    elif name == "chart":
        p.drawLine(QPointF(s * 0.16, s * 0.82), QPointF(s * 0.84, s * 0.82))
        p.drawRect(QRectF(s * 0.24, s * 0.48, s * 0.14, s * 0.34))
        p.drawRect(QRectF(s * 0.44, s * 0.26, s * 0.14, s * 0.56))
        p.drawRect(QRectF(s * 0.64, s * 0.38, s * 0.14, s * 0.44))
    elif name == "sheet":
        p.drawRect(QRectF(s * 0.18, s * 0.18, s * 0.64, s * 0.64))
        p.drawLine(QPointF(s * 0.18, s * 0.40), QPointF(s * 0.82, s * 0.40))
        p.drawLine(QPointF(s * 0.44, s * 0.18), QPointF(s * 0.44, s * 0.82))
    elif name == "recalc":
        p.drawArc(QRectF(s * 0.20, s * 0.20, s * 0.60, s * 0.60), 30 * 16, 290 * 16)
        p.drawLine(QPointF(s * 0.72, s * 0.18), QPointF(s * 0.78, s * 0.36))
        p.drawLine(QPointF(s * 0.60, s * 0.36), QPointF(s * 0.78, s * 0.36))
    elif name == "zoom_in":
        p.drawEllipse(QPointF(s * 0.44, s * 0.44), s * 0.24, s * 0.24)
        p.drawLine(QPointF(s * 0.44, s * 0.32), QPointF(s * 0.44, s * 0.56))
        p.drawLine(QPointF(s * 0.32, s * 0.44), QPointF(s * 0.56, s * 0.44))
        p.drawLine(QPointF(s * 0.62, s * 0.62), QPointF(s * 0.84, s * 0.84))
    elif name == "zoom_out":
        p.drawEllipse(QPointF(s * 0.44, s * 0.44), s * 0.24, s * 0.24)
        p.drawLine(QPointF(s * 0.32, s * 0.44), QPointF(s * 0.56, s * 0.44))
        p.drawLine(QPointF(s * 0.62, s * 0.62), QPointF(s * 0.84, s * 0.84))
    elif name == "help":
        p.drawEllipse(QPointF(s * 0.50, s * 0.50), s * 0.34, s * 0.34)
        p.drawLine(QPointF(s * 0.50, s * 0.48), QPointF(s * 0.50, s * 0.62))
        p.drawPoint(QPointF(s * 0.50, s * 0.72))
    elif name == "info":
        p.drawEllipse(QPointF(s * 0.50, s * 0.50), s * 0.34, s * 0.34)
        p.drawLine(QPointF(s * 0.50, s * 0.44), QPointF(s * 0.50, s * 0.70))
        p.drawPoint(QPointF(s * 0.50, s * 0.32))
    elif name == "devtools":
        # desktop layout command palette glyph: < / >
        p.drawPolyline([QPointF(s * 0.36, s * 0.32), QPointF(s * 0.16, s * 0.50), QPointF(s * 0.36, s * 0.68)])
        p.drawPolyline([QPointF(s * 0.64, s * 0.32), QPointF(s * 0.84, s * 0.50), QPointF(s * 0.64, s * 0.68)])
        p.drawLine(QPointF(s * 0.56, s * 0.22), QPointF(s * 0.44, s * 0.78))
    elif name == "github":
        p.drawEllipse(QPointF(s * 0.50, s * 0.50), s * 0.36, s * 0.36)
        p.drawArc(QRectF(s * 0.32, s * 0.34, s * 0.36, s * 0.36), 0, 180 * 16)
        p.drawLine(QPointF(s * 0.42, s * 0.70), QPointF(s * 0.42, s * 0.84))
        p.drawLine(QPointF(s * 0.58, s * 0.70), QPointF(s * 0.58, s * 0.84))
    elif name == "bug":
        p.drawEllipse(QPointF(s * 0.50, s * 0.56), s * 0.22, s * 0.26)
        p.drawArc(QRectF(s * 0.38, s * 0.22, s * 0.24, s * 0.18), 0, 180 * 16)
        p.drawLine(QPointF(s * 0.28, s * 0.46), QPointF(s * 0.16, s * 0.40))
        p.drawLine(QPointF(s * 0.72, s * 0.46), QPointF(s * 0.84, s * 0.40))
        p.drawLine(QPointF(s * 0.26, s * 0.60), QPointF(s * 0.14, s * 0.60))
        p.drawLine(QPointF(s * 0.74, s * 0.60), QPointF(s * 0.86, s * 0.60))
        p.drawLine(QPointF(s * 0.28, s * 0.72), QPointF(s * 0.18, s * 0.80))
        p.drawLine(QPointF(s * 0.72, s * 0.72), QPointF(s * 0.82, s * 0.80))
    elif name == "theme":
        p.drawEllipse(QPointF(s * 0.50, s * 0.50), s * 0.30, s * 0.30)
        p.setBrush(QColor(color_hex))
        p.drawPie(QRectF(s * 0.20, s * 0.20, s * 0.60, s * 0.60), 90 * 16, 180 * 16)
    elif name == "home":
        path = QPainterPath()
        path.moveTo(s * 0.16, s * 0.50)
        path.lineTo(s * 0.50, s * 0.18)
        path.lineTo(s * 0.84, s * 0.50)
        p.drawPath(path)
        p.drawRect(QRectF(s * 0.26, s * 0.48, s * 0.48, s * 0.34))
    elif name == "share":
        p.drawRoundedRect(QRectF(s * 0.18, s * 0.36, s * 0.64, s * 0.46), s * 0.06, s * 0.06)
        p.drawLine(QPointF(s * 0.50, s * 0.56), QPointF(s * 0.50, s * 0.16))
        p.drawLine(QPointF(s * 0.50, s * 0.16), QPointF(s * 0.36, s * 0.30))
        p.drawLine(QPointF(s * 0.50, s * 0.16), QPointF(s * 0.64, s * 0.30))
    elif name == "more_horiz":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color_hex))
        r = max(1.2, s * 0.075)
        for x in (s * 0.24, s * 0.50, s * 0.76):
            p.drawEllipse(QPointF(x, s * 0.50), r, r)
    elif name == "chevron_left":
        p.drawPolyline([QPointF(s * 0.62, s * 0.24), QPointF(s * 0.34, s * 0.50), QPointF(s * 0.62, s * 0.76)])
    elif name == "chevron_right":
        p.drawPolyline([QPointF(s * 0.38, s * 0.24), QPointF(s * 0.66, s * 0.50), QPointF(s * 0.38, s * 0.76)])
    elif name == "sheet_list":
        for y in (s * 0.26, s * 0.50, s * 0.74):
            p.drawLine(QPointF(s * 0.22, y), QPointF(s * 0.80, y))
    elif name == "view_normal":
        p.drawRect(QRectF(s * 0.16, s * 0.20, s * 0.68, s * 0.60))
        p.drawLine(QPointF(s * 0.16, s * 0.40), QPointF(s * 0.84, s * 0.40))
        p.drawLine(QPointF(s * 0.16, s * 0.60), QPointF(s * 0.84, s * 0.60))
        p.drawLine(QPointF(s * 0.44, s * 0.20), QPointF(s * 0.44, s * 0.80))
    elif name == "view_page_layout":
        p.drawRect(QRectF(s * 0.22, s * 0.16, s * 0.56, s * 0.68))
        p.drawLine(QPointF(s * 0.22, s * 0.32), QPointF(s * 0.78, s * 0.32))
        p.drawLine(QPointF(s * 0.34, s * 0.48), QPointF(s * 0.66, s * 0.48))
        p.drawLine(QPointF(s * 0.34, s * 0.64), QPointF(s * 0.66, s * 0.64))
    elif name == "view_page_break":
        p.drawRect(QRectF(s * 0.18, s * 0.18, s * 0.64, s * 0.64))
        dash_pen = _pen(color_hex, max(1.2, s * 0.07))
        dash_pen.setStyle(Qt.PenStyle.DashLine)
        p.setPen(dash_pen)
        p.drawLine(QPointF(s * 0.50, s * 0.20), QPointF(s * 0.50, s * 0.80))
        p.drawLine(QPointF(s * 0.20, s * 0.50), QPointF(s * 0.80, s * 0.50))
    elif name == "pivot":
        p.drawRect(QRectF(s * 0.16, s * 0.18, s * 0.68, s * 0.64))
        p.drawLine(QPointF(s * 0.16, s * 0.38), QPointF(s * 0.84, s * 0.38))
        p.drawLine(QPointF(s * 0.38, s * 0.18), QPointF(s * 0.38, s * 0.82))
        p.drawArc(QRectF(s * 0.46, s * 0.46, s * 0.28, s * 0.28), 0, 270 * 16)
    elif name == "table":
        p.drawRect(QRectF(s * 0.16, s * 0.18, s * 0.68, s * 0.64))
        p.drawLine(QPointF(s * 0.16, s * 0.38), QPointF(s * 0.84, s * 0.38))
        p.drawLine(QPointF(s * 0.16, s * 0.60), QPointF(s * 0.84, s * 0.60))
        p.drawLine(QPointF(s * 0.50, s * 0.38), QPointF(s * 0.50, s * 0.82))
    elif name == "sparkline":
        p.drawPolyline([
            QPointF(s * 0.14, s * 0.72),
            QPointF(s * 0.34, s * 0.42),
            QPointF(s * 0.54, s * 0.60),
            QPointF(s * 0.74, s * 0.26),
            QPointF(s * 0.86, s * 0.38),
        ])
    elif name == "chart_line":
        p.drawLine(QPointF(s * 0.16, s * 0.82), QPointF(s * 0.84, s * 0.82))
        p.drawLine(QPointF(s * 0.16, s * 0.18), QPointF(s * 0.16, s * 0.82))
        p.drawPolyline([
            QPointF(s * 0.22, s * 0.66),
            QPointF(s * 0.44, s * 0.36),
            QPointF(s * 0.64, s * 0.54),
            QPointF(s * 0.82, s * 0.24),
        ])
    elif name == "chart_pie":
        p.drawEllipse(QPointF(s * 0.50, s * 0.50), s * 0.32, s * 0.32)
        p.drawLine(QPointF(s * 0.50, s * 0.50), QPointF(s * 0.50, s * 0.18))
        p.drawLine(QPointF(s * 0.50, s * 0.50), QPointF(s * 0.78, s * 0.64))
    elif name == "chart_scatter":
        p.drawLine(QPointF(s * 0.16, s * 0.82), QPointF(s * 0.84, s * 0.82))
        p.drawLine(QPointF(s * 0.16, s * 0.18), QPointF(s * 0.16, s * 0.82))
        p.setBrush(QColor(color_hex))
        for cx, cy in ((0.30, 0.64), (0.44, 0.44), (0.60, 0.56), (0.74, 0.28)):
            p.drawEllipse(QPointF(s * cx, s * cy), s * 0.05, s * 0.05)
    elif name == "cond_fmt":
        p.drawRect(QRectF(s * 0.16, s * 0.18, s * 0.68, s * 0.64))
        p.drawLine(QPointF(s * 0.16, s * 0.40), QPointF(s * 0.84, s * 0.40))
        p.drawLine(QPointF(s * 0.16, s * 0.62), QPointF(s * 0.84, s * 0.62))
        p.fillRect(QRectF(s * 0.22, s * 0.45, s * 0.40, s * 0.12), QColor(color_hex))
        p.fillRect(QRectF(s * 0.22, s * 0.67, s * 0.52, s * 0.10), QColor(color_hex))
    elif name == "sort_filter":
        p.drawLine(QPointF(s * 0.30, s * 0.20), QPointF(s * 0.30, s * 0.78))
        p.drawLine(QPointF(s * 0.20, s * 0.66), QPointF(s * 0.30, s * 0.78))
        p.drawLine(QPointF(s * 0.40, s * 0.66), QPointF(s * 0.30, s * 0.78))
        path = QPainterPath()
        path.moveTo(s * 0.50, s * 0.22)
        path.lineTo(s * 0.84, s * 0.22)
        path.lineTo(s * 0.70, s * 0.48)
        path.lineTo(s * 0.70, s * 0.78)
        path.lineTo(s * 0.62, s * 0.72)
        path.lineTo(s * 0.62, s * 0.48)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "clear_fmt":
        path = QPainterPath()
        path.moveTo(s * 0.30, s * 0.76)
        path.lineTo(s * 0.68, s * 0.76)
        path.lineTo(s * 0.84, s * 0.48)
        path.lineTo(s * 0.54, s * 0.22)
        path.lineTo(s * 0.18, s * 0.58)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "autosum":
        path = QPainterPath()
        path.moveTo(s * 0.76, s * 0.20)
        path.lineTo(s * 0.26, s * 0.20)
        path.lineTo(s * 0.56, s * 0.50)
        path.lineTo(s * 0.26, s * 0.80)
        path.lineTo(s * 0.76, s * 0.80)
        p.drawPath(path)
    elif name == "borders":
        p.drawRect(QRectF(s * 0.18, s * 0.18, s * 0.64, s * 0.64))
        p.drawLine(QPointF(s * 0.50, s * 0.18), QPointF(s * 0.50, s * 0.82))
        p.drawLine(QPointF(s * 0.18, s * 0.50), QPointF(s * 0.82, s * 0.50))
    elif name == "close_x":
        p.drawLine(QPointF(s * 0.26, s * 0.26), QPointF(s * 0.74, s * 0.74))
        p.drawLine(QPointF(s * 0.74, s * 0.26), QPointF(s * 0.26, s * 0.74))
    elif name == "check_ok":
        p.drawPolyline([
            QPointF(s * 0.20, s * 0.52),
            QPointF(s * 0.42, s * 0.74),
            QPointF(s * 0.80, s * 0.28),
        ])
    else:
        p.drawRoundedRect(QRectF(s * 0.22, s * 0.22, s * 0.56, s * 0.56), s * 0.08, s * 0.08)

    p.end()
    return QIcon(pix)
