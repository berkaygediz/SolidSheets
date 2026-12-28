"""Theme-aware native QPainter chart engine supporting multi-series, decimation, and 6 kinds."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QToolTip, QWidget

from solidsheets.charts.kinds import (
    KIND_TITLES,
    ChartKind,
    SortOrder,
    numeric_series,
    regression,
)
from solidsheets.ui.theme import LIGHT, ThemeTokens


@dataclass(slots=True)
class ChartResult:
    """A rendered chart ready to embed in the graph dock or export to PNG/SVG."""

    kind: ChartKind
    title: str
    widget: ChartCanvasWidget
    summary: str
    extra: dict[str, object] = field(default_factory=dict)


def _decimate_minmax(ys: list[float], max_points: int = 4000) -> tuple[list[float], list[float]]:
    n = len(ys)
    if n <= max_points:
        return [float(i) for i in range(n)], ys
    buckets = max(1, max_points // 2)
    step = n / buckets
    out_x: list[float] = []
    out_y: list[float] = []
    for b in range(buckets):
        lo = int(b * step)
        hi = min(n, int((b + 1) * step))
        if hi <= lo:
            continue
        i_min = lo
        i_max = lo
        vmin = ys[lo]
        vmax = ys[lo]
        for idx in range(lo + 1, hi):
            v = ys[idx]
            if v < vmin:
                vmin = v
                i_min = idx
            if v > vmax:
                vmax = v
                i_max = idx
        if i_min <= i_max:
            out_x.extend((float(i_min), float(i_max)))
            out_y.extend((vmin, vmax))
        else:
            out_x.extend((float(i_max), float(i_min)))
            out_y.extend((vmax, vmin))
    return out_x, out_y


def _sorted_values(
    series: list[float],
    labels: list[str] | None,
    sort_order: SortOrder,
) -> tuple[list[float], list[str]]:
    lbls = (
        list(labels)
        if labels and len(labels) == len(series)
        else [f"#{i + 1}" for i in range(len(series))]
    )
    if sort_order == "none":
        return list(series), lbls
    indices = sorted(range(len(series)), key=lambda i: series[i], reverse=(sort_order == "desc"))
    return [series[i] for i in indices], [lbls[i] for i in indices]


def _nice_ticks(lo: float, hi: float, count: int = 5) -> list[float]:
    if hi <= lo:
        hi = lo + 1.0
    span = hi - lo
    raw_step = span / max(1, count)
    mag = 10.0 ** math.floor(math.log10(raw_step))
    norm = raw_step / mag
    step = (1.0 if norm <= 1.0 else 2.0 if norm <= 2.0 else 5.0 if norm <= 5.0 else 10.0) * mag
    start = math.floor(lo / step) * step
    ticks: list[float] = []
    cur = start
    for _ in range(20):
        if cur > hi + step * 1e-6:
            break
        ticks.append(cur)
        cur += step
    return ticks or [lo, hi]


class ChartCanvasWidget(QWidget):
    """Self-contained theme-aware QPainter chart widget with hover tooltips."""

    def __init__(
        self,
        *,
        kind: ChartKind,
        title: str,
        x_label: str,
        y_label: str,
        series: list[tuple[str, list[float], list[float]]],
        labels: list[str] | None,
        theme: ThemeTokens,
        line_width: int = 2,
        show_points: bool = False,
        reg_line: tuple[float, float] | None = None,
        hist_bins: tuple[list[float], list[int]] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._kind = kind
        self._title = title
        self._x_label = x_label
        self._y_label = y_label
        self._series = series
        self._labels = labels
        self._theme = theme
        self._line_width = max(1, line_width)
        self._show_points = show_points
        self._reg_line = reg_line
        self._hist_bins = hist_bins
        self._hover_points: list[tuple[QPointF, str]] = []
        self.setMinimumSize(320, 220)
        self.setMouseTracking(True)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self.paint_into(painter, QRectF(self.rect()))
        painter.end()

    def paint_into(self, painter: QPainter, rect: QRectF) -> None:
        """Render the chart into `rect` on any QPainter (screen, QImage, QSvgGenerator)."""
        self._hover_points.clear()
        bg = QColor(self._theme.chart_bg)
        fg = QColor(self._theme.chart_fg)
        grid = QColor(self._theme.chart_grid)
        border = QColor(self._theme.border)
        palette = [QColor(c) for c in self._theme.chart_palette]

        painter.fillRect(rect, bg)
        pad_l = 58.0
        pad_r = 20.0
        pad_t = 34.0
        pad_b = 44.0

        # Title
        title_font = QFont(self.font())
        title_font.setPointSizeF(10.5)
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(fg)
        painter.drawText(
            QRectF(rect.left() + 8, rect.top() + 4, rect.width() - 16, 24),
            Qt.AlignmentFlag.AlignCenter,
            self._title,
        )

        # Legend bar when multi-series
        if len(self._series) > 1 and self._kind != "pie":
            leg_font = QFont(self.font())
            leg_font.setPointSizeF(8.0)
            painter.setFont(leg_font)
            lx = rect.left() + pad_l
            ly = rect.top() + 26.0
            for idx, (sname, _, _) in enumerate(self._series[:8]):
                col = palette[idx % len(palette)]
                painter.fillRect(QRectF(lx, ly + 3, 10, 8), col)
                painter.setPen(fg)
                painter.drawText(QPointF(lx + 14, ly + 11), sname[:16])
                lx += 18 + min(len(sname), 16) * 6.5 + 10
            pad_t += 16.0

        plot = QRectF(
            rect.left() + pad_l,
            rect.top() + pad_t,
            max(40.0, rect.width() - pad_l - pad_r),
            max(40.0, rect.height() - pad_t - pad_b),
        )

        if self._kind in ("pie", "doughnut"):
            self._paint_pie(painter, plot, fg, palette, doughnut=(self._kind == "doughnut"))
            return

        if self._kind == "radar":
            self._paint_radar(painter, plot, fg, grid, palette)
            return

        # Plot frame
        painter.setPen(QPen(border, 1.0))
        painter.drawRect(plot)

        if self._kind == "histogram" and self._hist_bins is not None:
            self._paint_histogram(painter, plot, fg, grid, palette[0])
            return

        if self._kind in ("bar", "stacked_bar"):
            self._paint_bars(painter, plot, fg, grid, palette, stacked=(self._kind == "stacked_bar"))
            return

        self._paint_xy(painter, plot, fg, grid, palette)

    def _paint_pie(
        self,
        painter: QPainter,
        plot: QRectF,
        fg: QColor,
        palette: list[QColor],
        *,
        doughnut: bool = False,
    ) -> None:
        _, _, ys = self._series[0]
        vals = [max(0.0, v) for v in ys]
        total = sum(vals)
        if total <= 0.0:
            return
        side = min(plot.width() * 0.62, plot.height() * 0.88)
        pie_rect = QRectF(
            plot.left() + 12.0,
            plot.center().y() - side / 2.0,
            side,
            side,
        )
        start_angle = 90.0 * 16.0
        lbls = self._labels or [f"#{i + 1}" for i in range(len(vals))]
        leg_x = pie_rect.right() + 18.0
        leg_y = pie_rect.top() + 8.0
        small_font = QFont(self.font())
        small_font.setPointSizeF(8.5)
        painter.setFont(small_font)
        for i, v in enumerate(vals):
            span = (v / total) * 360.0 * 16.0
            col = palette[i % len(palette)]
            painter.setBrush(QBrush(col))
            painter.setPen(QPen(QColor(self._theme.chart_bg), 1.0))
            painter.drawPie(pie_rect, int(round(start_angle)), int(round(-span)))
            start_angle -= span
            if i < 12 and leg_x + 40 < plot.right() + 16:
                painter.fillRect(QRectF(leg_x, leg_y + i * 18, 10, 10), col)
                painter.setPen(fg)
                pct = (v / total) * 100.0
                lbl = lbls[i] if i < len(lbls) else f"#{i + 1}"
                painter.drawText(
                    QPointF(leg_x + 14, leg_y + i * 18 + 9),
                    f"{lbl[:12]} ({pct:.1f}%)",
                )
        if doughnut:
            hole = side * 0.52
            hole_rect = QRectF(
                pie_rect.center().x() - hole / 2.0,
                pie_rect.center().y() - hole / 2.0,
                hole,
                hole,
            )
            painter.setBrush(QBrush(QColor(self._theme.chart_bg)))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(hole_rect)

    def _paint_radar(
        self,
        painter: QPainter,
        plot: QRectF,
        fg: QColor,
        grid: QColor,
        palette: list[QColor],
    ) -> None:
        n_cats = max(len(ys) for _, _, ys in self._series)
        if n_cats < 3:
            return
        max_v = max((max(ys) for _, _, ys in self._series if ys), default=1.0)
        if max_v <= 0.0:
            max_v = 1.0
        cx, cy = plot.center().x(), plot.center().y()
        rad = min(plot.width(), plot.height()) * 0.40
        painter.setPen(QPen(grid, 0.8))
        for ring in (0.25, 0.5, 0.75, 1.0):
            pts = [
                QPointF(
                    cx + rad * ring * math.cos(-math.pi / 2 + 2 * math.pi * i / n_cats),
                    cy + rad * ring * math.sin(-math.pi / 2 + 2 * math.pi * i / n_cats),
                )
                for i in range(n_cats)
            ]
            path = QPainterPath(pts[0])
            for p in pts[1:]:
                path.lineTo(p)
            path.closeSubpath()
            painter.drawPath(path)
        for si, (_sname, _, ys) in enumerate(self._series):
            col = palette[si % len(palette)]
            pts = [
                QPointF(
                    cx + rad * max(0.0, (ys[i] if i < len(ys) else 0.0) / max_v) * math.cos(-math.pi / 2 + 2 * math.pi * i / n_cats),
                    cy + rad * max(0.0, (ys[i] if i < len(ys) else 0.0) / max_v) * math.sin(-math.pi / 2 + 2 * math.pi * i / n_cats),
                )
                for i in range(n_cats)
            ]
            path = QPainterPath(pts[0])
            for p in pts[1:]:
                path.lineTo(p)
            path.closeSubpath()
            fill = QColor(col)
            fill.setAlpha(60)
            painter.setBrush(QBrush(fill))
            painter.setPen(QPen(col, 1.8))
            painter.drawPath(path)
        painter.setPen(fg)
        for i in range(n_cats):
            lbl = self._labels[i] if self._labels and i < len(self._labels) else f"#{i + 1}"
            lx = cx + (rad + 14) * math.cos(-math.pi / 2 + 2 * math.pi * i / n_cats)
            ly = cy + (rad + 14) * math.sin(-math.pi / 2 + 2 * math.pi * i / n_cats)
            painter.drawText(QRectF(lx - 26, ly - 8, 52, 16), Qt.AlignmentFlag.AlignCenter, lbl[:8])

    def _paint_histogram(
        self,
        painter: QPainter,
        plot: QRectF,
        fg: QColor,
        grid: QColor,
        bar_col: QColor,
    ) -> None:
        assert self._hist_bins is not None
        edges, counts = self._hist_bins
        if not counts:
            return
        max_c = max(counts) or 1
        y_ticks = _nice_ticks(0.0, float(max_c), 4)
        y_hi = max(y_ticks[-1], float(max_c))
        self._draw_y_axis(painter, plot, 0.0, y_hi, y_ticks, fg, grid)
        n = len(counts)
        bw = plot.width() / n
        for i, cnt in enumerate(counts):
            bh = (cnt / y_hi) * plot.height()
            r = QRectF(plot.left() + i * bw + 1.0, plot.bottom() - bh, max(2.0, bw - 2.0), bh)
            painter.fillRect(r, bar_col)
            self._hover_points.append((r.center(), f"[{edges[i]:g}, {edges[i + 1]:g}): {cnt}"))
        self._draw_axis_labels(painter, plot, fg)

    def _paint_bars(
        self,
        painter: QPainter,
        plot: QRectF,
        fg: QColor,
        grid: QColor,
        palette: list[QColor],
        *,
        stacked: bool = False,
    ) -> None:
        n_cats = max(len(ys) for _, _, ys in self._series)
        if stacked:
            cat_sums = [
                sum(max(0.0, ys[ci]) for _, _, ys in self._series if ci < len(ys))
                for ci in range(n_cats)
            ]
            lo, hi = 0.0, max(cat_sums) if cat_sums else 1.0
        else:
            all_y = [v for _, _, ys in self._series for v in ys]
            lo = min(0.0, min(all_y))
            hi = max(0.0, max(all_y))
        y_ticks = _nice_ticks(lo, hi, 5)
        y_lo, y_hi = min(lo, y_ticks[0]), max(hi, y_ticks[-1])
        self._draw_y_axis(painter, plot, y_lo, y_hi, y_ticks, fg, grid)

        n_ser = len(self._series)
        cat_w = plot.width() / max(1, n_cats)
        group_w = cat_w * 0.78
        bar_w = group_w if stacked else max(2.0, group_w / max(1, n_ser))
        zero_y = plot.bottom() - ((0.0 - y_lo) / max(y_hi - y_lo, 1e-9)) * plot.height()
        small_font = QFont(self.font())
        small_font.setPointSizeF(8.0)
        painter.setFont(small_font)

        step = max(1, math.ceil(n_cats / 10))
        running_base = [0.0] * n_cats
        for si, (sname, _, ys) in enumerate(self._series):
            col = palette[si % len(palette)]
            for ci, val in enumerate(ys):
                if stacked:
                    b0 = running_base[ci]
                    b1 = b0 + max(0.0, val)
                    running_base[ci] = b1
                    y0 = plot.bottom() - ((b0 - y_lo) / max(y_hi - y_lo, 1e-9)) * plot.height()
                    y1 = plot.bottom() - ((b1 - y_lo) / max(y_hi - y_lo, 1e-9)) * plot.height()
                    bx = plot.left() + ci * cat_w + (cat_w - group_w) / 2.0
                    rect_b = QRectF(bx, min(y0, y1), max(2.0, bar_w - 1.0), max(1.0, abs(y0 - y1)))
                else:
                    vy = plot.bottom() - ((val - y_lo) / max(y_hi - y_lo, 1e-9)) * plot.height()
                    bx = plot.left() + ci * cat_w + (cat_w - group_w) / 2.0 + si * bar_w
                    top_y = min(vy, zero_y)
                    h = max(1.0, abs(vy - zero_y))
                    rect_b = QRectF(bx, top_y, max(1.5, bar_w - 1.0), h)
                painter.fillRect(rect_b, col)
                lbl = self._labels[ci] if self._labels and ci < len(self._labels) else f"#{ci + 1}"
                self._hover_points.append((rect_b.center(), f"{sname} · {lbl}: {val:g}"))
        painter.setPen(fg)
        for ci in range(0, n_cats, step):
            cx = plot.left() + (ci + 0.5) * cat_w
            lbl = self._labels[ci] if self._labels and ci < len(self._labels) else f"#{ci + 1}"
            painter.drawText(
                QRectF(cx - cat_w * 0.6, plot.bottom() + 2, cat_w * 1.2, 16),
                Qt.AlignmentFlag.AlignCenter,
                lbl[:12],
            )
        self._draw_axis_labels(painter, plot, fg)

    def _paint_xy(
        self,
        painter: QPainter,
        plot: QRectF,
        fg: QColor,
        grid: QColor,
        palette: list[QColor],
    ) -> None:
        all_x = [x for _, xs, _ in self._series for x in xs]
        all_y = [y for _, _, ys in self._series for y in ys]
        if not all_x or not all_y:
            return
        x_lo, x_hi = min(all_x), max(all_x)
        if x_hi <= x_lo:
            x_hi = x_lo + 1.0
        y_lo_raw, y_hi_raw = min(all_y), max(all_y)
        y_ticks = _nice_ticks(y_lo_raw, y_hi_raw, 5)
        y_lo, y_hi = min(y_lo_raw, y_ticks[0]), max(y_hi_raw, y_ticks[-1])
        self._draw_y_axis(painter, plot, y_lo, y_hi, y_ticks, fg, grid)

        def to_px(xv: float, yv: float) -> QPointF:
            px = plot.left() + ((xv - x_lo) / max(x_hi - x_lo, 1e-9)) * plot.width()
            py = plot.bottom() - ((yv - y_lo) / max(y_hi - y_lo, 1e-9)) * plot.height()
            return QPointF(px, py)

        for si, (sname, xs, ys) in enumerate(self._series):
            col = palette[si % len(palette)]
            pts = [to_px(x, y) for x, y in zip(xs, ys, strict=False)]
            if self._kind in ("line", "area") and len(pts) >= 2:
                path = QPainterPath(pts[0])
                for p in pts[1:]:
                    path.lineTo(p)
                if self._kind == "area":
                    area_path = QPainterPath(path)
                    area_path.lineTo(QPointF(pts[-1].x(), plot.bottom()))
                    area_path.lineTo(QPointF(pts[0].x(), plot.bottom()))
                    area_path.closeSubpath()
                    fill = QColor(col)
                    fill.setAlpha(75)
                    painter.setBrush(QBrush(fill))
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.drawPath(area_path)
                painter.setPen(QPen(col, float(self._line_width)))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(path)
            if self._kind in ("point", "regression") or self._show_points:
                painter.setBrush(QBrush(col))
                painter.setPen(Qt.PenStyle.NoPen)
                r = 3.2 if self._kind != "line" else 2.5
                for p in pts:
                    painter.drawEllipse(p, r, r)
            if len(pts) <= 2000:
                for p, x, y in zip(pts, xs, ys, strict=False):
                    self._hover_points.append((p, f"{sname}: ({x:g}, {y:g})"))

        if self._reg_line is not None:
            slope, intercept = self._reg_line
            p0 = to_px(x_lo, slope * x_lo + intercept)
            p1 = to_px(x_hi, slope * x_hi + intercept)
            pen = QPen(palette[1 % len(palette)], 2.0, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.drawLine(p0, p1)

        self._draw_axis_labels(painter, plot, fg)

    def _draw_y_axis(
        self,
        painter: QPainter,
        plot: QRectF,
        y_lo: float,
        y_hi: float,
        ticks: list[float],
        fg: QColor,
        grid: QColor,
    ) -> None:
        small_font = QFont(self.font())
        small_font.setPointSizeF(8.0)
        painter.setFont(small_font)
        grid_pen = QPen(grid, 0.7, Qt.PenStyle.DotLine)
        span = max(y_hi - y_lo, 1e-9)
        for tv in ticks:
            py = plot.bottom() - ((tv - y_lo) / span) * plot.height()
            if plot.top() - 1 <= py <= plot.bottom() + 1:
                painter.setPen(grid_pen)
                painter.drawLine(QPointF(plot.left(), py), QPointF(plot.right(), py))
                painter.setPen(fg)
                painter.drawText(
                    QRectF(2, py - 8, plot.left() - 6, 16),
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                    f"{tv:g}",
                )

    def _draw_axis_labels(self, painter: QPainter, plot: QRectF, fg: QColor) -> None:
        small_font = QFont(self.font())
        small_font.setPointSizeF(8.5)
        painter.setFont(small_font)
        painter.setPen(fg)
        painter.drawText(
            QRectF(plot.left(), plot.bottom() + 20, plot.width(), 18),
            Qt.AlignmentFlag.AlignCenter,
            self._x_label,
        )

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt override
        if not self._hover_points:
            return
        pos = event.position()
        best_dist = 18.0
        best_text: str | None = None
        for pt, txt in self._hover_points:
            d = math.hypot(pt.x() - pos.x(), pt.y() - pos.y())
            if d < best_dist:
                best_dist = d
                best_text = txt
        if best_text:
            QToolTip.showText(event.globalPosition().toPoint(), best_text, self)
        else:
            QToolTip.hideText()


def build_chart(
    kind: ChartKind,
    values: list[float],
    x_label: str = "Index",
    y_label: str = "Value",
    pairs: list[tuple[float, float]] | None = None,
    labels: list[str] | None = None,
    series_name: str = "Series 1",
    series_list: list[tuple[str, list[float]]] | None = None,
    sort_order: SortOrder = "none",
    theme: ThemeTokens = LIGHT,
    title_override: str | None = None,
    line_width: int = 2,
    show_points: bool = False,
    auto_range: bool = True,
) -> ChartResult:
    """Create an interactive, theme-aware QPainter chart widget for the requested kind."""
    del auto_range
    active_series: list[tuple[str, list[float]]] = []
    if series_list:
        for s_name, s_vals in series_list:
            cleaned = numeric_series(s_vals)
            if cleaned:
                active_series.append((s_name, cleaned))
    if not active_series:
        cleaned = numeric_series(values)
        if not cleaned:
            raise ValueError("No numeric values selected")
        active_series = [(series_name, cleaned)]

    primary = active_series[0][1]
    title = title_override or KIND_TITLES[kind]
    extra: dict[str, object] = {}
    reg_line: tuple[float, float] | None = None
    hist_bins: tuple[list[float], list[int]] | None = None
    out_labels = labels
    xy_series: list[tuple[str, list[float], list[float]]] = []

    if kind in ("line", "area"):
        for s_name, ys in active_series:
            dx, dy = _decimate_minmax(ys)
            xy_series.append((s_name, dx, dy))
        label_prefix = "Area" if kind == "area" else "Line"
        summary = f"{label_prefix} · {len(primary)} points ({len(active_series)} series)"
    elif kind == "point":
        if pairs:
            xs = [float(p[0]) for p in pairs if math.isfinite(p[0]) and math.isfinite(p[1])]
            ys = [float(p[1]) for p in pairs if math.isfinite(p[0]) and math.isfinite(p[1])]
            xy_series.append((series_name, xs, ys))
            summary = f"Scatter · {len(xs)} points"
        else:
            for s_name, ys in active_series:
                dx, dy = _decimate_minmax(ys)
                xy_series.append((s_name, dx, dy))
            summary = f"Scatter · {len(primary)} points"
    elif kind in ("bar", "stacked_bar"):
        if len(active_series) == 1 and kind == "bar":
            sorted_y, out_labels = _sorted_values(primary, labels, sort_order)
            xy_series.append(
                (active_series[0][0], [float(i) for i in range(len(sorted_y))], sorted_y)
            )
        else:
            for s_name, ys in active_series:
                xy_series.append((s_name, [float(i) for i in range(len(ys))], ys))
        lbl_b = "Stacked Bar" if kind == "stacked_bar" else "Bar"
        summary = f"{lbl_b} · {len(primary)} bars ({len(active_series)} series)"
    elif kind in ("pie", "doughnut"):
        sorted_y, pie_lbls = _sorted_values(primary, labels, sort_order)
        pos_pairs = [(v, lbl) for v, lbl in zip(sorted_y, pie_lbls, strict=True) if v > 0.0]
        if not pos_pairs:
            raise ValueError("Pie chart requires positive values")
        if len(pos_pairs) > 10:
            ranked = sorted(pos_pairs, key=lambda p: p[0], reverse=True)
            top9 = ranked[:9]
            other_sum = sum(v for v, _ in ranked[9:])
            pos_pairs = [*top9, (other_sum, "Other")]
        pie_y = [v for v, _ in pos_pairs]
        out_labels = [lbl for _, lbl in pos_pairs]
        total = sum(pie_y)
        xy_series.append((series_name, [float(i) for i in range(len(pie_y))], pie_y))
        lbl_p = "Doughnut" if kind == "doughnut" else "Pie"
        summary = f"{lbl_p} · {len(pie_y)} slices, total {total:g}"
    elif kind == "radar":
        for s_name, ys in active_series:
            xy_series.append((s_name, [float(i) for i in range(len(ys))], ys))
        summary = f"Radar · {len(active_series)} series · {len(primary)} axes"
    elif kind == "histogram":
        n_bins = max(5, min(30, int(math.sqrt(len(primary)))))
        lo, hi = min(primary), max(primary)
        if hi <= lo:
            hi = lo + 1.0
        step = (hi - lo) / n_bins
        edges = [lo + i * step for i in range(n_bins + 1)]
        counts = [0] * n_bins
        for v in primary:
            bi = min(n_bins - 1, max(0, int((v - lo) / step)))
            counts[bi] += 1
        hist_bins = (edges, counts)
        xy_series.append((series_name, edges[:-1], [float(c) for c in counts]))
        summary = f"Histogram · {n_bins} bins · {len(primary)} points"
    elif kind == "regression":
        if pairs and len(pairs) >= 2:
            xs = [float(p[0]) for p in pairs]
            ys = [float(p[1]) for p in pairs]
        else:
            xs = [float(i) for i in range(len(primary))]
            ys = list(primary)
        slope, intercept, r2 = regression(xs, ys)
        reg_line = (slope, intercept)
        extra["slope"] = slope
        extra["intercept"] = intercept
        extra["r_squared"] = r2
        xy_series.append((series_name, xs, ys))
        summary = f"y = {slope:.4g}x + {intercept:.4g}  (R2 = {r2:.4f})"
    else:
        raise ValueError(f"Unsupported chart kind: {kind!r}")

    widget = ChartCanvasWidget(
        kind=kind,
        title=title,
        x_label=x_label,
        y_label=y_label,
        series=xy_series,
        labels=out_labels,
        theme=theme,
        line_width=line_width,
        show_points=show_points,
        reg_line=reg_line,
        hist_bins=hist_bins,
    )
    return ChartResult(kind=kind, title=title, widget=widget, summary=summary, extra=extra)
