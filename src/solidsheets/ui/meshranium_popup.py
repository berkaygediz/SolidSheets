"""Meshranium v2 bottom-left consent popup / mobile bottom sheet for SolidSheets."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from solidsheets.ui.theme import THEMES, ThemeTokens


class MeshraniumConsentPopup(QFrame):
    """Non-blocking consent popup: bottom-left on desktop, compact bottom sheet on mobile."""

    def __init__(self, parent: QWidget, theme_name: str = "neutral_light") -> None:
        super().__init__(parent)
        self.setObjectName("ss-meshranium-consent-popup")
        self._on_apply: Callable[[str], str] | None = None
        self._on_undo: Callable[[], bool] | None = None
        self._applied = False

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(8)
        self._badge = QLabel("MESHRANIUM", self)
        self._badge.setObjectName("ss-mesh-consent-badge")
        bf = self._badge.font()
        bf.setPixelSize(10)
        bf.setWeight(QFont.Weight.Bold)
        self._badge.setFont(bf)
        self._title = QLabel("", self)
        self._title.setObjectName("ss-mesh-consent-title")
        tf = self._title.font()
        tf.setPixelSize(13)
        tf.setWeight(QFont.Weight.DemiBold)
        self._title.setFont(tf)
        self._title.setWordWrap(True)
        head.addWidget(self._badge, 0, Qt.AlignmentFlag.AlignTop)
        head.addWidget(self._title, 1)
        root.addLayout(head)

        self._preview = QLabel("", self)
        self._preview.setObjectName("ss-mesh-consent-preview")
        self._preview.setWordWrap(True)
        self._preview.setMaximumHeight(96)
        root.addWidget(self._preview)

        trow = QHBoxLayout()
        trow.setSpacing(8)
        trow.addWidget(QLabel("Target:", self))
        self._target = QComboBox(self)
        self._target.setObjectName("ss-mesh-consent-target")
        trow.addWidget(self._target, 1)
        root.addLayout(trow)

        self._status = QLabel("", self)
        self._status.setObjectName("ss-mesh-consent-status")
        self._status.setWordWrap(True)
        self._status.hide()
        root.addWidget(self._status)

        btns = QHBoxLayout()
        btns.setSpacing(6)
        self.apply_btn = QPushButton("Apply", self)
        self.apply_btn.setObjectName("ss-mesh-consent-apply")
        self.apply_btn.clicked.connect(self._do_apply)
        self.undo_btn = QPushButton("Undo", self)
        self.undo_btn.setObjectName("ss-mesh-consent-undo")
        self.undo_btn.setEnabled(False)
        self.undo_btn.clicked.connect(self._do_undo)
        self.cancel_btn = QPushButton("Cancel", self)
        self.cancel_btn.setObjectName("ss-mesh-consent-cancel")
        self.cancel_btn.clicked.connect(self.hide)
        btns.addWidget(self.apply_btn)
        btns.addWidget(self.undo_btn)
        btns.addStretch(1)
        btns.addWidget(self.cancel_btn)
        root.addLayout(btns)

        self.apply_theme(theme_name)
        self.hide()

    def apply_theme(self, theme_name: str) -> None:
        tok: ThemeTokens = THEMES.get(theme_name) or next(iter(THEMES.values()))
        self.setStyleSheet(
            f"QFrame#ss-meshranium-consent-popup {{ background: {tok.base}; color: {tok.text}; "
            f"border: 1px solid {tok.border}; border-radius: 8px; }}"
            f"QLabel#ss-mesh-consent-badge {{ background: {tok.selection_bg}; "
            f"color: {tok.selection_text}; border-radius: 4px; padding: 2px 6px; }}"
            f"QLabel#ss-mesh-consent-preview {{ background: {tok.alt_base}; color: {tok.text}; "
            f"border: 1px solid {tok.border}; border-radius: 4px; padding: 6px 8px; }}"
            f"QComboBox#ss-mesh-consent-target {{ background: {tok.input_bg}; color: {tok.text}; "
            f"border: 1px solid {tok.border}; border-radius: 4px; padding: 3px 8px; }}"
            f"QPushButton#ss-mesh-consent-apply {{ background: {tok.accent}; color: {tok.selection_text}; "
            f"border: none; border-radius: 4px; padding: 5px 12px; font-weight: 600; }}"
            f"QPushButton#ss-mesh-consent-undo, QPushButton#ss-mesh-consent-cancel {{ "
            f"background: {tok.button_bg}; color: {tok.text}; "
            f"border: 1px solid {tok.border}; border-radius: 4px; padding: 5px 10px; }}"
        )

    def present(
        self,
        *,
        action: str,
        title: str,
        preview_text: str,
        targets: tuple[tuple[str, str], ...],
        default_target: str,
        on_apply: Callable[[str], str],
        on_undo: Callable[[], bool] | None = None,
    ) -> None:
        self._on_apply = on_apply
        self._on_undo = on_undo
        self._applied = False
        self._badge.setText(f"MESHRANIUM · {action}")
        self._title.setText(title or "Incoming Table")
        self._preview.setText(preview_text.strip() or "(Empty table)")
        self._target.clear()
        for tid, label in targets:
            self._target.addItem(label, tid)
        idx = self._target.findData(default_target)
        if idx >= 0:
            self._target.setCurrentIndex(idx)
        self.apply_btn.setEnabled(True)
        self.undo_btn.setEnabled(False)
        self.cancel_btn.setText("Cancel")
        self._status.hide()
        self.reposition()
        self.show()
        self.raise_()

    def reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        pw = max(320, parent.width())
        ph = max(240, parent.height())
        if pw < 640:
            w = max(280, pw - 16)
            self.setFixedWidth(w)
            self.adjustSize()
            h = min(ph - 20, max(180, self.sizeHint().height()))
            self.resize(w, h)
            self.move(8, max(8, ph - h - 34))
        else:
            w = min(380, pw - 28)
            self.setFixedWidth(w)
            self.adjustSize()
            h = min(ph - 32, max(180, self.sizeHint().height()))
            self.resize(w, h)
            self.move(14, max(12, ph - h - 36))

    def _do_apply(self) -> None:
        if self._applied or self._on_apply is None:
            return
        target = str(self._target.currentData() or "new_sheet")
        msg = self._on_apply(target)
        self._applied = True
        self.apply_btn.setEnabled(False)
        self.undo_btn.setEnabled(self._on_undo is not None)
        self.cancel_btn.setText("Dismiss")
        self._status.setText(msg)
        self._status.show()
        self.reposition()

    def _do_undo(self) -> None:
        if not self._applied or self._on_undo is None:
            return
        if self._on_undo():
            self._applied = False
            self.apply_btn.setEnabled(True)
            self.undo_btn.setEnabled(False)
            self._status.setText("Undone.")
            self._status.show()
            self.reposition()
