"""Theme-aware pyqtgraph chart builder supporting multi-series, decimation, and 6 kinds."""

from __future__ import annotations

import math
import os
import sys
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

try:
    import numpy as np
    import pyqtgraph as pg
except ImportError:
    np = None  # type: ignore[assignment]
    pg = None  # type: ignore[assignment]

if TYPE_CHECKING:
    import pyqtgraph as _pg

from solidsheets.charts.kinds import KIND_TITLES, ChartKind, SortOrder, numeric_series, regression
from solidsheets.ui.theme import LIGHT, ThemeTokens


def _install_arm64_tbi_wrapinstance_compat(pg_mod) -> None:
    """Strip Android ARM64 TBI heap tag bytes if shiboken6.wrapInstance overflows signed 64-bit.

    On Android ARM64 (Scudo allocator with Top-Byte-Ignore), heap pointers carry a top tag byte
    such as ``0xb4`` (bit 63 set), which overflows ``PyLong_AsLong`` inside LP64 ``shiboken6``.
    ARM64 hardware ignores bits 56..63 during address translation, so masking to 56 bits on
    ``OverflowError`` keeps pyqtgraph's ``PrimitiveArray`` charts rendering natively.
    """
    if pg_mod is None:
        return
    qt_mod = getattr(pg_mod, "Qt", None)
    compat = getattr(qt_mod, "compat", None)
    orig = getattr(compat, "wrapinstance", None)
    if orig is None or getattr(orig, "_ss_tbi_safe", False):
        return

    is_android = sys.platform == "android" or bool(os.environ.get("ANDROID_ROOT"))
    mask_state = [is_android]

    def _safe_wrapinstance(address: int, klass):
        if isinstance(address, int) and address > 0x7FFF_FFFF_FFFF_FFFF:
            if mask_state[0]:
                return orig(address & 0x00FF_FFFF_FFFF_FFFF, klass)
            try:
                return orig(address, klass)
            except OverflowError:
                mask_state[0] = True
                return orig(address & 0x00FF_FFFF_FFFF_FFFF, klass)
        return orig(address, klass)

    _safe_wrapinstance._ss_tbi_safe = True  # type: ignore[attr-defined]
    compat.wrapinstance = _safe_wrapinstance


_install_arm64_tbi_wrapinstance_compat(pg)

_DECIMATE_THRESHOLD = 5000


@dataclass(slots=True)
class ChartResult:
    """A rendered chart ready to embed in the graph dock."""

    kind: ChartKind
    title: str
    widget: _pg.PlotWidget
    summary: str
    extra: dict[str, object] = field(default_factory=dict)


def _apply_theme(widget: pg.PlotWidget, tokens: ThemeTokens, title: str) -> None:
    widget.setBackground(tokens.chart_bg)
    widget.showGrid(x=True, y=True, alpha=0.25)
    widget.setTitle(title, color=tokens.chart_fg, size="10pt")
    widget.getPlotItem().getViewBox().setBorder(pg.mkPen(tokens.border))
    for axis_name in ("bottom", "left"):
        axis = widget.getPlotItem().getAxis(axis_name)
        axis.setPen(pg.mkPen(tokens.chart_grid))
        axis.setTextPen(pg.mkPen(tokens.chart_fg))


def _set_category_ticks(widget: pg.PlotWidget, labels: list[str] | None) -> None:
    if not labels:
        return
    n = len(labels)
    step = max(1, math.ceil(n / 10))
    ticks = [(float(i), labels[i][:14]) for i in range(0, n, step)]
    widget.getPlotItem().getAxis("bottom").setTicks([ticks])


def _decimate_minmax(ys: np.ndarray, max_points: int = 4000) -> tuple[np.ndarray, np.ndarray]:
    n = ys.size
    if n <= max_points:
        return np.arange(n, dtype=float), ys
    buckets = max_points // 2
    step = n / buckets
    out_x: list[float] = []
    out_y: list[float] = []
    for b in range(buckets):
        lo = int(b * step)
        hi = min(n, int((b + 1) * step))
        if hi <= lo:
            continue
        seg = ys[lo:hi]
        i_min = lo + int(np.argmin(seg))
        i_max = lo + int(np.argmax(seg))
        if i_min <= i_max:
            out_x.extend((float(i_min), float(i_max)))
            out_y.extend((float(ys[i_min]), float(ys[i_max])))
        else:
            out_x.extend((float(i_max), float(i_min)))
            out_y.extend((float(ys[i_max]), float(ys[i_min])))
    return np.asarray(out_x, dtype=float), np.asarray(out_y, dtype=float)


def _attach_hover_tooltip(widget: pg.PlotWidget, xs: np.ndarray, ys: np.ndarray, tokens: ThemeTokens) -> None:
    if xs.size == 0 or xs.size > 20_000:
        return
    label = pg.TextItem("", color=tokens.chart_fg, anchor=(0, 1))
    label.setVisible(False)
    widget.addItem(label, ignoreBounds=True)

    def _on_move(pos) -> None:
        vb = widget.getPlotItem().vb
        if not widget.sceneBoundingRect().contains(pos):
            label.setVisible(False)
            return
        pt = vb.mapSceneToView(pos)
        idx = int(np.argmin(np.abs(xs - pt.x())))
        label.setText(f"({xs[idx]:g}, {ys[idx]:g})")
        label.setPos(float(xs[idx]), float(ys[idx]))
        label.setVisible(True)

    proxy = pg.SignalProxy(widget.scene().sigMouseMoved, rateLimit=30, slot=lambda args: _on_move(args[0]))
    widget._hover_proxy = proxy


def _sorted_values(
    series: np.ndarray,
    labels: list[str] | None,
    sort_order: SortOrder,
) -> tuple[np.ndarray, list[str]]:
    lbls = list(labels) if labels and len(labels) == series.size else [f"#{i + 1}" for i in range(series.size)]
    if sort_order == "none":
        return series, lbls
    order = np.argsort(series)
    if sort_order == "desc":
        order = order[::-1]
    return series[order], [lbls[int(i)] for i in order]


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
    """Create an interactive, theme-aware chart widget for the requested kind."""
    if pg is None or np is None:
        raise ValueError("Charts require pyqtgraph and numpy on this platform.")
    active_series: list[tuple[str, np.ndarray]] = []
    if series_list:
        for s_name, s_vals in series_list:
            arr = numeric_series(s_vals)
            if arr.size > 0:
                active_series.append((s_name, arr))
    if not active_series:
        arr = numeric_series(values)
        if arr.size == 0:
            raise ValueError("No numeric values selected")
        active_series = [(series_name, arr)]

    primary_arr = active_series[0][1]
    title = title_override or KIND_TITLES[kind]
    widget = pg.PlotWidget()
    _apply_theme(widget, theme, title)
    if auto_range:
        widget.getPlotItem().enableAutoRange()
    widget.setLabel("bottom", x_label)
    widget.setLabel("left", y_label)
    legend = widget.addLegend(labelTextColor=theme.chart_fg)
    legend.setBrush(pg.mkBrush(theme.chart_bg))

    palette = theme.chart_palette

    if kind == "line":
        for idx, (s_name, s_arr) in enumerate(active_series):
            px, py = _decimate_minmax(s_arr) if s_arr.size > _DECIMATE_THRESHOLD else (np.arange(s_arr.size, dtype=float), s_arr)
            color = palette[idx % len(palette)]
            sym = "o" if show_points and s_arr.size <= 300 else None
            widget.plot(
                px, py,
                pen=pg.mkPen(color, width=max(1, min(5, int(line_width)))),
                symbol=sym, symbolSize=6 if sym else 0, symbolBrush=pg.mkBrush(color) if sym else None,
                name=s_name,
            )
        _set_category_ticks(widget, labels if len(active_series) == 1 or labels else None)
        _attach_hover_tooltip(widget, np.arange(primary_arr.size, dtype=float), primary_arr, theme)
        summary = f"{len(active_series)} series | {primary_arr.size} points, min {primary_arr.min():g}, max {primary_arr.max():g}"
        return ChartResult(kind, title, widget, summary)

    if kind == "point":
        for idx, (s_name, s_arr) in enumerate(active_series):
            color = palette[idx % len(palette)]
            xs = np.arange(s_arr.size, dtype=float)
            if s_arr.size > _DECIMATE_THRESHOLD:
                xs, s_arr_plot = _decimate_minmax(s_arr)
            else:
                s_arr_plot = s_arr
            widget.plot(
                xs,
                s_arr_plot,
                pen=None,
                symbol="o",
                symbolSize=8,
                symbolBrush=pg.mkBrush(color),
                symbolPen=pg.mkPen(theme.accent_alt),
                name=s_name,
            )
        _set_category_ticks(widget, labels)
        _attach_hover_tooltip(widget, np.arange(primary_arr.size, dtype=float), primary_arr, theme)
        summary = f"{primary_arr.size} points, mean {primary_arr.mean():.4g}"
        return ChartResult(kind, title, widget, summary)

    if kind == "bar":
        if len(active_series) > 1:
            n_groups = max(arr.size for _, arr in active_series)
            n_series = len(active_series)
            group_w = min(0.8 / n_series, 0.35)
            for idx, (s_name, s_arr) in enumerate(active_series):
                xs = np.arange(s_arr.size, dtype=float) + (idx - (n_series - 1) / 2.0) * group_w
                bars = pg.BarGraphItem(
                    x=xs,
                    height=s_arr,
                    width=group_w * 0.9,
                    brush=pg.mkBrush(palette[idx % len(palette)]),
                    pen=pg.mkPen(theme.chart_bg),
                    name=s_name,
                )
                widget.addItem(bars)
            _set_category_ticks(widget, labels)
            summary = f"{n_series} series x {n_groups} bars"
            return ChartResult(kind, title, widget, summary)

        sorted_s, sorted_lbls = _sorted_values(primary_arr, labels, sort_order)
        xs = np.arange(sorted_s.size, dtype=float)
        bars = pg.BarGraphItem(
            x=xs,
            height=sorted_s,
            width=0.65,
            brush=pg.mkBrush(palette[0]),
            pen=pg.mkPen(theme.accent_alt),
            name=active_series[0][0],
        )
        widget.addItem(bars)
        _set_category_ticks(widget, sorted_lbls)
        _attach_hover_tooltip(widget, xs, sorted_s, theme)
        summary = f"{sorted_s.size} bars from {sorted_s.min():g} to {sorted_s.max():g}"
        return ChartResult(kind, title, widget, summary)

    if kind == "pie":
        return _build_pie_chart(widget, primary_arr, labels, sort_order, theme, title)

    if kind == "histogram":
        counts, edges = np.histogram(primary_arr, bins="auto")
        centers = (edges[:-1] + edges[1:]) / 2.0
        widths = np.diff(edges) * 0.9
        bars = pg.BarGraphItem(
            x=centers,
            height=counts,
            width=widths,
            brush=pg.mkBrush(palette[0]),
            pen=pg.mkPen(theme.accent_alt),
            name=active_series[0][0],
        )
        widget.addItem(bars)
        widget.setLabel("left", "Frequency")
        summary = f"{primary_arr.size} samples, {len(counts)} bins"
        return ChartResult(kind, title, widget, summary, extra={"bins": int(len(counts))})

    if kind == "regression":
        if not pairs:
            raise ValueError("Regression needs paired X and Y values")
        xs = [pair[0] for pair in pairs]
        ys = [pair[1] for pair in pairs]
        slope, intercept, r_squared = regression(xs, ys)
        widget.plot(
            xs,
            ys,
            pen=None,
            symbol="o",
            symbolSize=8,
            symbolBrush=pg.mkBrush(palette[0]),
            name=active_series[0][0],
        )
        x_line = np.linspace(min(xs), max(xs), 100)
        widget.plot(
            x_line,
            slope * x_line + intercept,
            pen=pg.mkPen(palette[1 % len(palette)], width=2),
            name=f"Fit (R²={r_squared:.3f})",
        )
        summary = f"y = {slope:.3f}x + {intercept:.3f}  (R2 = {r_squared:.4f})"
        return ChartResult(
            kind,
            title,
            widget,
            summary,
            extra={"slope": slope, "intercept": intercept, "r_squared": r_squared},
        )

    raise ValueError(f"Unknown chart kind: {kind}")


def _build_pie_chart(
    widget: pg.PlotWidget,
    series: np.ndarray,
    labels: list[str] | None,
    sort_order: SortOrder,
    theme: ThemeTokens,
    title: str,
) -> ChartResult:
    widget.hideAxis("bottom")
    widget.hideAxis("left")
    widget.setAspectLocked(True)

    positive_mask = series > 0
    if not np.any(positive_mask):
        raise ValueError("Pie chart needs positive values")
    filtered = series[positive_mask]
    raw_labels = (
        [labels[i] for i, ok in enumerate(positive_mask) if ok]
        if labels and len(labels) == series.size
        else [f"#{i + 1}" for i in range(filtered.size)]
    )

    sorted_vals, sorted_labels = _sorted_values(filtered, raw_labels, sort_order)

    if sorted_vals.size > 10:
        head_vals = sorted_vals[:9]
        tail_sum = float(sorted_vals[9:].sum())
        sorted_vals = np.append(head_vals, tail_sum)
        sorted_labels = sorted_labels[:9] + ["Other"]

    total = float(sorted_vals.sum())
    if total <= 0:
        raise ValueError("Pie chart needs positive values")

    palette = theme.chart_palette
    start_deg = 90.0
    for idx, (value, lbl) in enumerate(zip(sorted_vals, sorted_labels, strict=True)):
        span = 360.0 * float(value) / total
        steps = max(12, int(abs(span) / 3))
        angles = np.deg2rad(np.linspace(start_deg, start_deg - span, steps))
        xs = np.concatenate(([0.0], np.cos(angles), [0.0]))
        ys = np.concatenate(([0.0], np.sin(angles), [0.0]))
        color = palette[idx % len(palette)]
        widget.plot(
            xs,
            ys,
            pen=pg.mkPen(theme.chart_bg, width=1.5),
            fillLevel=0,
            brush=pg.mkBrush(color),
            name=f"{lbl[:16]} ({value / total * 100:.1f}%)",
        )
        if span >= 14.0:
            mid = math.radians(start_deg - span / 2.0)
            text = pg.TextItem(
                f"{value / total * 100:.1f}%",
                color=theme.chart_fg,
                anchor=(0.5, 0.5),
            )
            text.setPos(0.62 * math.cos(mid), 0.62 * math.sin(mid))
            widget.addItem(text)
        start_deg -= span

    widget.setXRange(-1.25, 1.55)
    widget.setYRange(-1.2, 1.2)
    summary = f"{sorted_vals.size} slices, total {total:g}"
    return ChartResult("pie", title, widget, summary)
