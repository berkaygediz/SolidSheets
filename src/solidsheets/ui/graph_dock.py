"""Smoothly animated collapsible Charts drawer with quick-create bar and pop-out dialog."""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from solidsheets.charts.engine import ChartResult
from solidsheets.charts.kinds import SortOrder
from solidsheets.ui.touch_scroll import install_touch_scroll
from solidsheets.ui.window_utils import position_dialog_in_parent

MIN_DOCK_WIDTH = 380
DRAWER_WIDTH = 420
BOTTOM_DRAWER_HEIGHT = 350
MAX_CHART_HISTORY = 20

_QUICK_CHART_KINDS: tuple[tuple[str, str], ...] = (
    ("line", "chart_short_line"),
    ("bar", "chart_short_bar"),
    ("pie", "chart_short_pie"),
    ("point", "chart_short_point"),
    ("histogram", "chart_short_histogram"),
    ("regression", "chart_short_regression"),
)


class GraphDock(QFrame):
    """60fps slide-over right/bottom drawer displaying interactive charts and quick-create strip."""

    sortChanged = Signal(str)
    chartRequested = Signal(str)

    def __init__(
        self,
        translator: Callable[[str], str] | None = None,
        parent=None,
    ) -> None:
        t = translator or (lambda k: k)
        super().__init__(parent)
        self._t = t
        self._max_history = MAX_CHART_HISTORY
        self._placement: Literal["right", "bottom"] = "right"
        self._is_open = False
        self._animations_enabled = True
        self.setObjectName("GraphLogDock")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setMinimumWidth(MIN_DOCK_WIDTH)

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(10, 8, 10, 10)
        outer_layout.setSpacing(8)

        hdr = QHBoxLayout()
        hdr.setSpacing(6)
        self._title_lbl = QLabel(f"<b>{t('graph_log')}</b>", self)
        self.close_btn = QPushButton("×", self)
        self.close_btn.setFixedSize(24, 22)
        self.close_btn.setToolTip(t("close_panel"))
        self.close_btn.setAccessibleName(t("close_panel"))
        self.close_btn.clicked.connect(lambda: self.close_drawer(animate=True))
        hdr.addWidget(self._title_lbl, 1)
        hdr.addWidget(self.close_btn)
        outer_layout.addLayout(hdr)

        quick_bar = QHBoxLayout()
        quick_bar.setSpacing(4)
        self._quick_btns: list[tuple[QPushButton, str, str]] = []
        for kind, short_key in _QUICK_CHART_KINDS:
            btn = QPushButton(t(short_key), self)
            btn.setToolTip(t(f"chart_{kind}"))
            btn.setAccessibleName(t(f"chart_{kind}"))
            btn.clicked.connect(lambda _checked=False, k=kind: self.chartRequested.emit(k))
            quick_bar.addWidget(btn, 1)
            self._quick_btns.append((btn, kind, short_key))
        self.clear_btn = QPushButton(t("chart_short_clear"), self)
        self.clear_btn.setToolTip(t("clear_charts"))
        self.clear_btn.clicked.connect(self.clear_charts)
        quick_bar.addWidget(self.clear_btn)
        outer_layout.addLayout(quick_bar)

        controls = QHBoxLayout()
        self._sort_label = QLabel(t("chart_sort_label"), self)
        self.sort_combo = QComboBox(self)
        self.sort_combo.setAccessibleName(t("chart_sort_label"))
        self._populate_sort_combo()
        self.sort_combo.currentIndexChanged.connect(
            lambda idx: self.sortChanged.emit(str(self.sort_combo.itemData(idx)))
        )
        controls.addWidget(self._sort_label)
        controls.addWidget(self.sort_combo, 1)
        outer_layout.addLayout(controls)

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        install_touch_scroll(self._scroll, horizontal=False, vertical=True)

        self._container = QWidget()
        self._layout = QVBoxLayout(self._container)
        self._layout.setContentsMargins(4, 4, 4, 4)
        self._layout.setSpacing(10)
        self._layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._layout.addStretch(1)
        self._scroll.setWidget(self._container)
        outer_layout.addWidget(self._scroll, 1)

        # Slide purely by widget position so neither QTableView nor PlotWidgets relayout mid-frame.
        self._anim = QPropertyAnimation(self, b"pos", self)
        self._anim.setDuration(210)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.finished.connect(self._on_anim_finished)

        self._cards: list[QWidget] = []
        self._chart_widgets: list[QWidget] = []

    def set_animations_enabled(self, enabled: bool) -> None:
        self._animations_enabled = bool(enabled)

    @property
    def drawer_placement(self) -> Literal["right", "bottom"]:
        return self._placement

    def _compute_slots(self) -> tuple[int, int, QPoint, QPoint]:
        host = self.parentWidget()
        if host is None:
            return DRAWER_WIDTH, 480, QPoint(0, 0), QPoint(DRAWER_WIDTH, 0)
        hw, hh = max(1, host.width()), max(1, host.height())
        if self._placement == "bottom":
            w = hw
            h = min(BOTTOM_DRAWER_HEIGHT, max(190, hh - 40))
            return w, h, QPoint(0, max(0, hh - h)), QPoint(0, hh)
        w = min(DRAWER_WIDTH, max(MIN_DOCK_WIDTH, hw - 48)) if hw >= MIN_DOCK_WIDTH + 48 else hw
        h = hh
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        open_x = 0 if rtl else hw - w
        closed_x = -w if rtl else hw
        return w, h, QPoint(open_x, 0), QPoint(closed_x, 0)

    def sync_host_geometry(self) -> None:
        """Keep drawer dimensions flush with workspace edge after resize."""
        if self.parentWidget() is None:
            return
        w, h, open_pos, closed_pos = self._compute_slots()
        self.resize(w, h)
        if self._anim.state() != QPropertyAnimation.State.Running:
            self.move(open_pos if self._is_open else closed_pos)

    def _apply_chart_touch_policy(self, chart_widget: QWidget, *, in_dialog: bool = False) -> None:
        """Let mobile drawer swipes scroll GraphDock smoothly; keep full pan/zoom in Expand dialog."""
        passthrough = (self._placement == "bottom") and not in_dialog
        chart_widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, passthrough)
        if hasattr(chart_widget, "setInteractive"):
            chart_widget.setInteractive(not passthrough)
        if hasattr(chart_widget, "viewport"):
            vp = chart_widget.viewport()
            if vp is not None:
                vp.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, passthrough)
        if hasattr(chart_widget, "getPlotItem"):
            try:
                vb = chart_widget.getPlotItem().getViewBox()
                if vb is not None:
                    vb.setMouseEnabled(x=not passthrough, y=not passthrough)
            except Exception:  # noqa: BLE001
                pass

    def set_placement(self, placement: Literal["right", "bottom"]) -> None:
        self._placement = placement
        self.setMinimumWidth(0 if placement == "bottom" else MIN_DOCK_WIDTH)
        for cw in self._chart_widgets:
            self._apply_chart_touch_policy(cw, in_dialog=False)
        self.sync_host_geometry()

    def set_open(self, open_state: bool, animate: bool = True) -> None:
        self._is_open = open_state
        self._anim.stop()
        if self.parentWidget() is None:
            self.setVisible(open_state)
            return

        w, h, open_pos, closed_pos = self._compute_slots()
        self.resize(w, h)
        self.raise_()
        if not animate or not self._animations_enabled:
            self.move(open_pos if open_state else closed_pos)
            self.setVisible(open_state)
            return

        if open_state:
            if not self.isVisible():
                self.move(closed_pos)
                self.setVisible(True)
            self._anim.setStartValue(self.pos())
            self._anim.setEndValue(open_pos)
        else:
            self._anim.setStartValue(self.pos())
            self._anim.setEndValue(closed_pos)
        self._anim.start()

    def _on_anim_finished(self) -> None:
        if self._is_open:
            self.sync_host_geometry()
        else:
            self.setVisible(False)

    def open_drawer(self, animate: bool = True) -> None:
        if not self.isVisible() or not self._is_open:
            self.set_open(True, animate=animate)

    def close_drawer(self, animate: bool = True) -> None:
        self.set_open(False, animate=animate)

    def toggle_drawer(self) -> None:
        self.set_open(not (self.isVisible() and self._is_open), animate=True)

    def set_max_history(self, limit: int) -> None:
        self._max_history = max(5, min(50, limit))
        while len(self._cards) > self._max_history:
            oldest = self._cards.pop(0)
            if self._chart_widgets:
                self._chart_widgets.pop(0)
            self._layout.removeWidget(oldest)
            oldest.deleteLater()

    def set_sort_order(self, order: str) -> None:
        idx = self.sort_combo.findData(order)
        if idx >= 0:
            self.sort_combo.setCurrentIndex(idx)

    def current_sort_order(self) -> SortOrder:
        val = str(self.sort_combo.currentData() or "none")
        if val in ("none", "asc", "desc"):
            return val  # type: ignore[return-value]
        return "none"

    def _populate_sort_combo(self) -> None:
        current = self.sort_combo.currentData() if hasattr(self, "sort_combo") else "none"
        self.sort_combo.blockSignals(True)
        self.sort_combo.clear()
        for key, code in (
            ("chart_sort_none", "none"),
            ("chart_sort_asc", "asc"),
            ("chart_sort_desc", "desc"),
        ):
            self.sort_combo.addItem(self._t(key), code)
        idx = self.sort_combo.findData(current)
        self.sort_combo.setCurrentIndex(max(0, idx))
        self.sort_combo.blockSignals(False)

    def add_chart(
        self,
        result: ChartResult,
        on_save_png: Callable[[ChartResult], None] | None = None,
        on_save_svg: Callable[[ChartResult], None] | None = None,
        chart_height: int = 260,
    ) -> QWidget:
        """Append a proportional chart card, evicting the oldest card beyond history limit."""
        while len(self._cards) >= self._max_history:
            oldest = self._cards.pop(0)
            if self._chart_widgets:
                self._chart_widgets.pop(0)
            self._layout.removeWidget(oldest)
            oldest.deleteLater()

        card = QFrame()
        card.setObjectName("GraphChartCard")
        card.setFrameShape(QFrame.Shape.StyledPanel)
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(8, 8, 8, 8)
        card_layout.setSpacing(6)

        heading = QLabel(f"<b>{result.title}</b>")
        heading.setStyleSheet("font-size: 13px;")
        card_layout.addWidget(heading)

        h = max(180, min(380, int(chart_height)))
        result.widget.setFixedHeight(h)
        result.widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._apply_chart_touch_policy(result.widget, in_dialog=False)
        card_layout.addWidget(result.widget)

        summary = QLabel(result.summary)
        summary.setWordWrap(True)
        summary.setStyleSheet("font-size: 12px;")
        card_layout.addWidget(summary)

        buttons = QHBoxLayout()
        buttons.addStretch(1)

        expand_btn = QPushButton(self._t("chart_expand"))
        expand_btn.clicked.connect(lambda: self._expand_chart(result, card_layout, h))
        buttons.addWidget(expand_btn)

        if on_save_png is not None:
            btn_png = QPushButton(self._t("save_png"))
            btn_png.clicked.connect(lambda: on_save_png(result))
            buttons.addWidget(btn_png)

        if on_save_svg is not None:
            btn_svg = QPushButton(self._t("save_svg"))
            btn_svg.clicked.connect(lambda: on_save_svg(result))
            buttons.addWidget(btn_svg)

        remove_button = QPushButton(self._t("remove"))
        remove_button.clicked.connect(lambda: self._remove_card(card, result.widget))
        buttons.addWidget(remove_button)

        card_layout.addLayout(buttons)

        self._cards.append(card)
        self._chart_widgets.append(result.widget)
        self._layout.insertWidget(self._layout.count() - 1, card)
        self._scroll.ensureWidgetVisible(card)
        return card

    def _expand_chart(self, result: ChartResult, card_layout: QVBoxLayout, base_h: int = 260) -> None:
        card = card_layout.parentWidget()
        host = self.window() if self.window() is not None else self
        dlg = QDialog(host)
        dlg.setWindowTitle(result.title)
        dlg.resize(860, 560)
        lay = QVBoxLayout(dlg)
        self._apply_chart_touch_policy(result.widget, in_dialog=True)
        result.widget.setMinimumHeight(380)
        result.widget.setMaximumHeight(16777215)
        result.widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        lay.addWidget(result.widget, 1)
        result.widget.show()
        summary = QLabel(result.summary, dlg)
        summary.setWordWrap(True)
        lay.addWidget(summary)
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, dlg)
        box.rejected.connect(dlg.reject)
        box.accepted.connect(dlg.accept)
        lay.addWidget(box)
        position_dialog_in_parent(dlg)
        try:
            dlg.exec()
        finally:
            lay.removeWidget(result.widget)
            if card is not None:
                result.widget.setParent(card)
            result.widget.setFixedHeight(base_h)
            result.widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self._apply_chart_touch_policy(result.widget, in_dialog=False)
            card_layout.insertWidget(1, result.widget)
            result.widget.setVisible(True)
            result.widget.show()
            card_layout.activate()
            if card is not None:
                card.updateGeometry()

    def _remove_card(self, card: QWidget, chart_widget: QWidget | None = None) -> None:
        if card in self._cards:
            self._cards.remove(card)
        if chart_widget is not None and chart_widget in self._chart_widgets:
            self._chart_widgets.remove(chart_widget)
        self._layout.removeWidget(card)
        card.deleteLater()

    def clear_charts(self) -> None:
        for card in self._cards:
            self._layout.removeWidget(card)
            card.deleteLater()
        self._cards.clear()
        self._chart_widgets.clear()

    def chart_count(self) -> int:
        return len(self._cards)

    def retranslate(self, translator: Callable[[str], str]) -> None:
        self._t = translator
        self._title_lbl.setText(f"<b>{translator('graph_log')}</b>")
        self.close_btn.setToolTip(translator("close_panel"))
        self.close_btn.setAccessibleName(translator("close_panel"))
        for btn, kind, short_key in self._quick_btns:
            btn.setText(translator(short_key))
            btn.setToolTip(translator(f"chart_{kind}"))
            btn.setAccessibleName(translator(f"chart_{kind}"))
        self.clear_btn.setText(translator("chart_short_clear"))
        self.clear_btn.setToolTip(translator("clear_charts"))
        self._sort_label.setText(translator("chart_sort_label"))
        self.sort_combo.setAccessibleName(translator("chart_sort_label"))
        self._populate_sort_combo()
