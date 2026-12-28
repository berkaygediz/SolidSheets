"""Two-strip bottom chrome: sheet navigation/tabs strip + status, view modes, and zoom strip."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSlider,
    QTabBar,
    QToolButton,
    QVBoxLayout,
)

from solidsheets.core.document import Document
from solidsheets.ui.icons import line_icon
from solidsheets.ui.theme import LIGHT, ThemeTokens


class _CompactTabBar(QTabBar):
    """Tab bar whose minimum width stays small so '+' sits immediately after the last tab."""

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        hint = super().sizeHint()
        return QSize(min(hint.width(), 44), hint.height())


class SheetTabsBar(QFrame):
    """Two-strip bottom bar: top sheet tab strip (< > list | Sheet1 | +) + bottom status/view/zoom strip."""

    sheetSelected = Signal(int)
    addRequested = Signal()
    renameRequested = Signal(int)
    duplicateRequested = Signal(int)
    deleteRequested = Signal(int)
    reorderRequested = Signal(int, int)
    zoomChanged = Signal(int)
    viewModeChanged = Signal(str)

    def __init__(self, translator: Callable[[str], str], parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("SheetTabsBar")
        self._t = translator
        self._tokens = LIGHT
        self._view_mode = "normal"
        self.setFixedHeight(54)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Strip 1: < > ☰ | Sheet1 | +
        self._tab_strip = QFrame(self)
        self._tab_strip.setObjectName("SheetTabStrip")
        self._tab_strip.setFixedHeight(28)
        top_lay = QHBoxLayout(self._tab_strip)
        top_lay.setContentsMargins(6, 0, 8, 0)
        top_lay.setSpacing(2)

        self.prev_sheet_btn = QToolButton(self._tab_strip)
        self.prev_sheet_btn.setObjectName("SheetChromeBtn")
        self.prev_sheet_btn.setFixedSize(22, 22)
        self.prev_sheet_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.prev_sheet_btn.clicked.connect(self._select_prev_sheet)

        self.next_sheet_btn = QToolButton(self._tab_strip)
        self.next_sheet_btn.setObjectName("SheetChromeBtn")
        self.next_sheet_btn.setFixedSize(22, 22)
        self.next_sheet_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.next_sheet_btn.clicked.connect(self._select_next_sheet)

        self.sheet_list_btn = QToolButton(self._tab_strip)
        self.sheet_list_btn.setObjectName("SheetChromeBtn")
        self.sheet_list_btn.setFixedSize(22, 22)
        self.sheet_list_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sheet_list_btn.clicked.connect(self._show_sheet_list_menu)

        self.tab_bar = _CompactTabBar(self._tab_strip)
        self.tab_bar.setObjectName("SheetTabBar")
        self.tab_bar.setMovable(True)
        self.tab_bar.setExpanding(False)
        self.tab_bar.setDrawBase(False)
        self.tab_bar.setUsesScrollButtons(True)
        self.tab_bar.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.tab_bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tab_bar.currentChanged.connect(self._on_tab_changed)
        self.tab_bar.tabBarDoubleClicked.connect(self.renameRequested.emit)
        self.tab_bar.tabMoved.connect(self.reorderRequested.emit)
        self.tab_bar.customContextMenuRequested.connect(self._on_context_menu)

        self.add_btn = QPushButton("+", self._tab_strip)
        self.add_btn.setObjectName("SheetChromeBtn")
        self.add_btn.setFixedSize(24, 22)
        self.add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_btn.clicked.connect(self.addRequested.emit)

        top_lay.addWidget(self.prev_sheet_btn, 0)
        top_lay.addWidget(self.next_sheet_btn, 0)
        top_lay.addWidget(self.sheet_list_btn, 0)
        top_lay.addSpacing(4)
        top_lay.addWidget(self.tab_bar, 0)
        top_lay.addWidget(self.add_btn, 0)
        top_lay.addStretch(1)
        root.addWidget(self._tab_strip)

        # Strip 2: Ready ... | selection stats | [Normal][PageLayout][PageBreak] | - [slider] + 100%
        self._status_strip = QFrame(self)
        self._status_strip.setObjectName("StatusStrip")
        self._status_strip.setFixedHeight(26)
        bot_lay = QHBoxLayout(self._status_strip)
        bot_lay.setContentsMargins(10, 0, 10, 0)
        bot_lay.setSpacing(6)

        self.status_label = QLabel("", self._status_strip)
        self.status_label.setObjectName("BottomStatusLabel")

        self.progress_bar = QProgressBar(self._status_strip)
        self.progress_bar.setFixedSize(130, 14)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setVisible(False)

        self.cancel_io_btn = QPushButton(translator("cancel"), self._status_strip)
        self.cancel_io_btn.setFixedHeight(20)
        self.cancel_io_btn.setVisible(False)

        self.stats_label = QLabel("", self._status_strip)
        self.stats_label.setObjectName("BottomStatusLabel")
        self.stats_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self._view_btns: dict[str, QToolButton] = {}
        for mode_id, _icon_key, tip_key in (
            ("normal", "view_normal", "view_mode_normal"),
            ("page_layout", "view_page_layout", "view_mode_page_layout"),
            ("page_break", "view_page_break", "view_mode_page_break"),
        ):
            vb = QToolButton(self._status_strip)
            vb.setObjectName("SheetChromeBtn")
            vb.setCheckable(True)
            vb.setChecked(mode_id == "normal")
            vb.setFixedSize(24, 20)
            vb.setCursor(Qt.CursorShape.PointingHandCursor)
            vb.setToolTip(translator(tip_key))
            vb.setAccessibleName(translator(tip_key))
            vb.clicked.connect(lambda _c=False, m=mode_id: self.set_view_mode(m))
            self._view_btns[mode_id] = vb

        self.zoom_out_btn = QPushButton("-", self._status_strip)
        self.zoom_out_btn.setObjectName("SheetChromeBtn")
        self.zoom_out_btn.setFixedSize(20, 20)
        self.zoom_out_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.zoom_out_btn.clicked.connect(
            lambda: self.zoom_slider.setValue(max(10, self.zoom_slider.value() - 10))
        )

        self.zoom_slider = QSlider(Qt.Orientation.Horizontal, self._status_strip)
        self.zoom_slider.setRange(10, 400)
        self.zoom_slider.setSingleStep(5)
        self.zoom_slider.setPageStep(10)
        self.zoom_slider.setValue(100)
        self.zoom_slider.setFixedWidth(96)
        self.zoom_slider.valueChanged.connect(self._on_zoom_slider)

        self.zoom_in_btn = QPushButton("+", self._status_strip)
        self.zoom_in_btn.setObjectName("SheetChromeBtn")
        self.zoom_in_btn.setFixedSize(20, 20)
        self.zoom_in_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.zoom_in_btn.clicked.connect(
            lambda: self.zoom_slider.setValue(min(400, self.zoom_slider.value() + 10))
        )

        self.zoom_label = QLabel("100%", self._status_strip)
        self.zoom_label.setObjectName("BottomStatusLabel")
        self.zoom_label.setFixedWidth(40)
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        bot_lay.addWidget(self.status_label, 0)
        bot_lay.addWidget(self.progress_bar, 0)
        bot_lay.addWidget(self.cancel_io_btn, 0)
        bot_lay.addStretch(1)
        bot_lay.addWidget(self.stats_label, 0)
        bot_lay.addSpacing(8)
        for vb in self._view_btns.values():
            bot_lay.addWidget(vb, 0)
        bot_lay.addSpacing(6)
        bot_lay.addWidget(self.zoom_out_btn, 0)
        bot_lay.addWidget(self.zoom_slider, 0)
        bot_lay.addWidget(self.zoom_in_btn, 0)
        bot_lay.addWidget(self.zoom_label, 0)
        root.addWidget(self._status_strip)

        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.timeout.connect(lambda: self.status_label.setText(self._t("status_ready")))
        self._syncing = False
        self.set_tokens(LIGHT)
        self.retranslate(translator)
        self.status_label.setText(translator("status_ready"))

    def set_tokens(self, tokens: ThemeTokens) -> None:
        self._tokens = tokens
        fg = tokens.subtext
        self.prev_sheet_btn.setIcon(line_icon("chevron_left", fg, 12))
        self.next_sheet_btn.setIcon(line_icon("chevron_right", fg, 12))
        self.sheet_list_btn.setIcon(line_icon("sheet_list", fg, 13))
        for mode_id, icon_key in (
            ("normal", "view_normal"),
            ("page_layout", "view_page_layout"),
            ("page_break", "view_page_break"),
        ):
            color = tokens.selection_text if mode_id == self._view_mode else fg
            self._view_btns[mode_id].setIcon(line_icon(icon_key, color, 14))

    def set_view_mode(self, mode_id: str) -> None:
        if mode_id not in self._view_btns:
            return
        self._view_mode = mode_id
        for mid, btn in self._view_btns.items():
            btn.setChecked(mid == mode_id)
        self.set_tokens(self._tokens)
        self.viewModeChanged.emit(mode_id)

    def _select_prev_sheet(self) -> None:
        cur = self.tab_bar.currentIndex()
        if cur > 0:
            self.tab_bar.setCurrentIndex(cur - 1)

    def _select_next_sheet(self) -> None:
        cur = self.tab_bar.currentIndex()
        if cur >= 0 and cur + 1 < self.tab_bar.count():
            self.tab_bar.setCurrentIndex(cur + 1)

    def _show_sheet_list_menu(self) -> None:
        menu = QMenu(self)
        for i in range(self.tab_bar.count()):
            act = menu.addAction(self.tab_bar.tabText(i))
            act.setCheckable(True)
            act.setChecked(i == self.tab_bar.currentIndex())
            act.triggered.connect(lambda _c=False, idx=i: self.tab_bar.setCurrentIndex(idx))
        menu.exec(self.sheet_list_btn.mapToGlobal(self.sheet_list_btn.rect().topLeft()))

    def show_status_message(self, message: str, timeout_ms: int = 0) -> None:
        self._status_timer.stop()
        self.status_label.setText(message)
        if timeout_ms > 0:
            self._status_timer.start(timeout_ms)

    def _on_zoom_slider(self, value: int) -> None:
        self.zoom_label.setText(f"{value}%")
        self.zoomChanged.emit(value)

    def set_zoom_value(self, percent: int) -> None:
        clamped = max(10, min(400, int(round(percent))))
        self.zoom_slider.blockSignals(True)
        self.zoom_slider.setValue(clamped)
        self.zoom_slider.blockSignals(False)
        self.zoom_label.setText(f"{clamped}%")

    def set_mobile_mode(self, enabled: bool) -> None:
        """Use taller touch targets for the bottom sheet bar on mobile viewports."""
        self.setFixedHeight(64 if enabled else 54)
        self._tab_strip.setFixedHeight(36 if enabled else 28)
        self._status_strip.setFixedHeight(28 if enabled else 26)
        self.add_btn.setFixedSize(34 if enabled else 24, 30 if enabled else 22)
        for btn in self._view_btns.values():
            btn.setVisible(not enabled)

    def sync_from_document(self, doc: Document) -> None:
        self._syncing = True
        try:
            while self.tab_bar.count() > 0:
                self.tab_bar.removeTab(0)
            for sheet in doc.sheets:
                self.tab_bar.addTab(sheet.name)
            self.tab_bar.setCurrentIndex(doc.active_index)
        finally:
            self._syncing = False

    def _on_tab_changed(self, index: int) -> None:
        if not self._syncing and index >= 0:
            self.sheetSelected.emit(index)

    def _on_context_menu(self, pos) -> None:
        idx = self.tab_bar.tabAt(pos)
        if idx < 0:
            return
        menu = QMenu(self)
        menu.addAction(self._t("sheet_rename")).triggered.connect(
            lambda: self.renameRequested.emit(idx)
        )
        menu.addAction(self._t("sheet_duplicate")).triggered.connect(
            lambda: self.duplicateRequested.emit(idx)
        )
        del_act = menu.addAction(self._t("sheet_delete"))
        del_act.setEnabled(self.tab_bar.count() > 1)
        del_act.triggered.connect(lambda: self.deleteRequested.emit(idx))
        menu.exec(self.tab_bar.mapToGlobal(pos))

    def retranslate(self, translator: Callable[[str], str]) -> None:
        self._t = translator
        self.add_btn.setToolTip(translator("sheet_add"))
        self.add_btn.setAccessibleName(translator("sheet_add"))
        self.prev_sheet_btn.setToolTip(translator("sheet_prev"))
        self.next_sheet_btn.setToolTip(translator("sheet_next"))
        self.sheet_list_btn.setToolTip(translator("sheet_list"))
        self._view_btns["normal"].setToolTip(translator("view_mode_normal"))
        self._view_btns["page_layout"].setToolTip(translator("view_mode_page_layout"))
        self._view_btns["page_break"].setToolTip(translator("view_mode_page_break"))
        self.cancel_io_btn.setText(translator("cancel"))
        self.zoom_slider.setAccessibleName(translator("zoom_slider_name"))
        self.zoom_slider.setToolTip(translator("zoom_slider_name"))
