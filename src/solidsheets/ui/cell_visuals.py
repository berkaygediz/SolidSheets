"""Native QPainter cell visuals: Conditional Formatting data bars, color scales, icon sets, and sparklines."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen

from solidsheets.ui.theme import LIGHT

__all__ = [
    "ColorScaleRule",
    "DataBarRule",
    "IconSetRule",
    "SparklineSpec",
    "interpolate_color",
    "paint_color_scale",
    "paint_data_bar",
    "paint_icon_set",
    "paint_sparkline",
]


@dataclass(frozen=True, slots=True)
class DataBarRule:
    """In-cell horizontal data bar rule."""

    min_val: float
    max_val: float
    fill_color: str = LIGHT.accent
    negative_color: str = LIGHT.danger


@dataclass(frozen=True, slots=True)
class ColorScaleRule:
    """2-color or 3-color gradient heatmap rule."""

    min_val: float
    max_val: float
    low_color: str = LIGHT.danger
    mid_color: str | None = LIGHT.match_bg
    high_color: str = LIGHT.success


@dataclass(frozen=True, slots=True)
class IconSetRule:
    """3-tier directional arrow or traffic-light icon rule."""

    low_threshold: float
    high_threshold: float
    style: Literal["arrows", "traffic"] = "arrows"


@dataclass(frozen=True, slots=True)
class SparklineSpec:
    """In-cell mini chart (line, column, or win-loss)."""

    values: tuple[float, ...]
    kind: Literal["line", "column", "winloss"] = "line"
    color: str = LIGHT.accent
    negative_color: str = LIGHT.danger
    source_range: tuple[int, int, int, int] | None = None


def interpolate_color(c1: QColor, c2: QColor, t: float) -> QColor:
    """Linearly interpolate between two QColors with t clamped to [0, 1]."""
    u = max(0.0, min(1.0, t))
    return QColor(
        int(round(c1.red() + (c2.red() - c1.red()) * u)),
        int(round(c1.green() + (c2.green() - c1.green()) * u)),
        int(round(c1.blue() + (c2.blue() - c1.blue()) * u)),
    )


def paint_data_bar(painter: QPainter, rect: QRectF, value: float, rule: DataBarRule) -> None:
    """Paint a proportional horizontal data bar inside `rect`."""
    span = max(rule.max_val - rule.min_val, 1e-9)
    frac = max(0.0, min(1.0, (value - rule.min_val) / span))
    inner = rect.adjusted(2.0, 2.0, -2.0, -2.0)
    bar_w = inner.width() * frac
    if bar_w < 1.0:
        return
    col = QColor(rule.negative_color if value < 0 else rule.fill_color)
    col.setAlpha(185)
    painter.fillRect(QRectF(inner.left(), inner.top(), bar_w, inner.height()), col)


def paint_color_scale(painter: QPainter, rect: QRectF, value: float, rule: ColorScaleRule) -> None:
    """Paint a 2- or 3-color gradient fill inside `rect`."""
    span = max(rule.max_val - rule.min_val, 1e-9)
    t = max(0.0, min(1.0, (value - rule.min_val) / span))
    c_lo = QColor(rule.low_color)
    c_hi = QColor(rule.high_color)
    if rule.mid_color:
        c_mid = QColor(rule.mid_color)
        col = (
            interpolate_color(c_lo, c_mid, t * 2.0)
            if t < 0.5
            else interpolate_color(c_mid, c_hi, (t - 0.5) * 2.0)
        )
    else:
        col = interpolate_color(c_lo, c_hi, t)
    painter.fillRect(rect, col)


def paint_icon_set(painter: QPainter, rect: QRectF, value: float, rule: IconSetRule) -> None:
    """Paint a compact 3-tier status icon on the leading edge of `rect`."""
    side = min(12.0, rect.height() - 6.0)
    cx = rect.left() + 4.0 + side / 2.0
    cy = rect.center().y()
    tier = 2 if value >= rule.high_threshold else (1 if value >= rule.low_threshold else 0)
    col = QColor((LIGHT.danger, LIGHT.warning, LIGHT.success)[tier])
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setBrush(QBrush(col))
    painter.setPen(Qt.PenStyle.NoPen)
    if rule.style == "traffic":
        painter.drawEllipse(QPointF(cx, cy), side / 2.0, side / 2.0)
    else:
        r = side / 2.0
        path = QPainterPath()
        if tier == 2:  # up arrow
            path.moveTo(cx, cy - r)
            path.lineTo(cx + r, cy + r)
            path.lineTo(cx - r, cy + r)
        elif tier == 0:  # down arrow
            path.moveTo(cx, cy + r)
            path.lineTo(cx + r, cy - r)
            path.lineTo(cx - r, cy - r)
        else:  # right arrow
            path.moveTo(cx + r, cy)
            path.lineTo(cx - r, cy - r)
            path.lineTo(cx - r, cy + r)
        path.closeSubpath()
        painter.drawPath(path)
    painter.restore()


def paint_sparkline(painter: QPainter, rect: QRectF, spec: SparklineSpec) -> None:
    """Paint an in-cell line, column, or win-loss sparkline inside `rect`."""
    vals = spec.values
    if not vals:
        return
    inner = rect.adjusted(3.0, 3.0, -3.0, -3.0)
    if inner.width() < 4.0 or inner.height() < 4.0:
        return
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pos_col = QColor(spec.color)
    neg_col = QColor(spec.negative_color)
    lo = min(vals)
    hi = max(vals)
    span = max(hi - lo, 1e-9)

    if spec.kind == "line":
        n = len(vals)
        pts = [
            QPointF(
                inner.left() + (i / max(1, n - 1)) * inner.width(),
                inner.bottom() - ((v - lo) / span) * inner.height(),
            )
            for i, v in enumerate(vals)
        ]
        if len(pts) >= 2:
            path = QPainterPath(pts[0])
            for p in pts[1:]:
                path.lineTo(p)
            painter.setPen(QPen(pos_col, 1.4))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
    elif spec.kind == "column":
        bw = inner.width() / len(vals)
        base_lo = min(0.0, lo)
        base_hi = max(0.0, hi)
        c_span = max(base_hi - base_lo, 1e-9)
        zero_y = inner.bottom() - ((0.0 - base_lo) / c_span) * inner.height()
        for i, v in enumerate(vals):
            vy = inner.bottom() - ((v - base_lo) / c_span) * inner.height()
            painter.fillRect(
                QRectF(
                    inner.left() + i * bw + 0.5,
                    min(vy, zero_y),
                    max(1.0, bw - 1.0),
                    max(1.0, abs(vy - zero_y)),
                ),
                neg_col if v < 0 else pos_col,
            )
    else:  # winloss
        bw = inner.width() / len(vals)
        mid_y = inner.center().y()
        half_h = inner.height() * 0.45
        for i, v in enumerate(vals):
            if v == 0:
                continue
            r = (
                QRectF(inner.left() + i * bw + 0.5, mid_y - half_h, max(1.0, bw - 1.0), half_h)
                if v > 0
                else QRectF(inner.left() + i * bw + 0.5, mid_y, max(1.0, bw - 1.0), half_h)
            )
            painter.fillRect(r, pos_col if v > 0 else neg_col)
    painter.restore()
