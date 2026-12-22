"""Unified single-row bottom bar: compact sheet tabs, status, progress, selection stats, zoom."""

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
)

from solidsheets.core.document import Document


class _CompactTabBar(QTabBar):
    """Tab bar whose minimum width stays small so '+' sits immediately after the last tab."""

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        hint = super().sizeHint()
        return QSize(min(hint.width(), 44), hint.height())


class SheetTabsBar(QFrame):
    """Unified single-row bottom bar replacing duplicate QStatusBar + tab strip gaps."""

    sheetSelected = Signal(int)
    addRequested = Signal()
    renameRequested = Signal(int)
    duplicateRequested = Signal(int)
    deleteRequested = Signal(int)
    reorderRequested = Signal(int, int)
    zoomChanged = Signal(int)

    def __init__(self, translator: Callable[[str], str], parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("SheetTabsBar")
        self._t = translator
        self.setFixedHeight(30)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 2, 8, 2)
        layout.setSpacing(4)

        self.tab_bar = _CompactTabBar(self)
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

        self.add_btn = QPushButton("+", self)
        self.add_btn.setFixedSize(24, 22)
        self.add_btn.clicked.connect(self.addRequested.emit)

        self.status_label = QLabel("", self)
        self.status_label.setObjectName("BottomStatusLabel")
        self.status_label.setContentsMargins(10, 0, 6, 0)

        self.progress_bar = QProgressBar(self)
        self.progress_bar.setFixedSize(130, 14)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setVisible(False)

        self.cancel_io_btn = QPushButton(translator("cancel"), self)
        self.cancel_io_btn.setFixedHeight(20)
        self.cancel_io_btn.setVisible(False)

        self.stats_label = QLabel("", self)
        self.stats_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.zoom_slider = QSlider(Qt.Orientation.Horizontal, self)
        self.zoom_slider.setRange(50, 200)
        self.zoom_slider.setSingleStep(5)
        self.zoom_slider.setPageStep(10)
        self.zoom_slider.setValue(100)
        self.zoom_slider.setFixedWidth(96)
        self.zoom_slider.valueChanged.connect(self._on_zoom_slider)

        self.zoom_label = QLabel("100%", self)
        self.zoom_label.setFixedWidth(36)
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        layout.addWidget(self.tab_bar, 0)
        layout.addWidget(self.add_btn, 0)
        layout.addWidget(self.status_label, 0)
        layout.addWidget(self.progress_bar, 0)
        layout.addWidget(self.cancel_io_btn, 0)
        layout.addStretch(1)
        layout.addWidget(self.stats_label, 0)
        layout.addWidget(self.zoom_slider, 0)
        layout.addWidget(self.zoom_label, 0)

        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.timeout.connect(lambda: self.status_label.setText(self._t("status_ready")))
        self._syncing = False
        self.retranslate(translator)
        self.status_label.setText(translator("status_ready"))

    def show_status_message(self, message: str, timeout_ms: int = 0) -> None:
        self._status_timer.stop()
        self.status_label.setText(message)
        if timeout_ms > 0:
            self._status_timer.start(timeout_ms)

    def _on_zoom_slider(self, value: int) -> None:
        self.zoom_label.setText(f"{value}%")
        self.zoomChanged.emit(value)

    def set_zoom_value(self, percent: int) -> None:
        clamped = max(50, min(200, int(round(percent))))
        self.zoom_slider.blockSignals(True)
        self.zoom_slider.setValue(clamped)
        self.zoom_slider.blockSignals(False)
        self.zoom_label.setText(f"{clamped}%")

    def set_mobile_mode(self, enabled: bool) -> None:
        """Use taller touch targets for the bottom sheet bar on mobile viewports."""
        self.setFixedHeight(38 if enabled else 30)
        self.add_btn.setFixedSize(34 if enabled else 24, 30 if enabled else 22)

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
        self.cancel_io_btn.setText(translator("cancel"))
        self.zoom_slider.setAccessibleName(translator("zoom_slider_name"))
        self.zoom_slider.setToolTip(translator("zoom_slider_name"))
