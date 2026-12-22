"""Dynamic-height Command Palette overlay matching  compact command list."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from solidsheets.ui.actions import ActionRegistry, ActionSpec
from solidsheets.ui.shortcuts import strip_mnemonic
from solidsheets.ui.touch_scroll import install_touch_scroll
from solidsheets.ui.window_utils import position_dialog_in_parent


class CommandPaletteDialog(QDialog):
    """Frameless searchable command overlay whose height adapts cleanly to matched commands."""

    def __init__(
        self,
        registry: ActionRegistry,
        translator: Callable[[str], str],
        parent=None,
    ) -> None:
        flags = (
            Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
            if parent is not None
            else Qt.WindowType.Dialog
        )
        super().__init__(parent, flags)
        self._reg = registry
        self._t = translator
        self._parent_ref = parent
        self.setWindowTitle(strip_mnemonic(translator("command_palette")))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, parent is not None)
        if parent is not None:
            self._target_w = min(560, max(300, parent.width() - 24))
            self._max_h = min(440, max(220, int(parent.height() * 0.64)))
        else:
            self._target_w = 560
            self._max_h = 420
        self.setFixedWidth(self._target_w)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        card = QFrame(self)
        card.setObjectName("CommandPaletteCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        hdr_row = QHBoxLayout()
        hdr_row.setContentsMargins(2, 0, 0, 0)
        header = QLabel(strip_mnemonic(translator("command_palette")), card)
        header.setStyleSheet("font-weight: 600; font-size: 13px;")
        self.close_btn = QPushButton("\u00d7", card)
        self.close_btn.setFixedSize(28, 28)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setToolTip(strip_mnemonic(translator("cancel")))
        self.close_btn.setAccessibleName(strip_mnemonic(translator("cancel")))
        self.close_btn.clicked.connect(self.reject)
        hdr_row.addWidget(header, 1)
        hdr_row.addWidget(self.close_btn, 0)

        self.search = QLineEdit(card)
        self.search.setPlaceholderText(translator("command_palette_placeholder"))
        self.search.setMinimumHeight(38)
        self.search.textChanged.connect(self._populate)

        self.list_widget = QListWidget(card)
        self.list_widget.setFrameShape(QFrame.Shape.NoFrame)
        self.list_widget.setSpacing(2)
        self.list_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list_widget.currentItemChanged.connect(lambda *_: self._sync_row_colors())
        self.list_widget.itemActivated.connect(self._run_item)
        self.list_widget.itemClicked.connect(self._run_item)
        install_touch_scroll(self.list_widget, horizontal=False, vertical=True)

        self._empty_label = QLabel(translator("no_results"), card)
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setVisible(False)
        self._empty_label.setStyleSheet("font-size: 12px; padding: 10px 4px;")

        layout.addLayout(hdr_row)
        layout.addWidget(self.search)
        layout.addWidget(self.list_widget, 1)
        layout.addWidget(self._empty_label)
        outer.addWidget(card)

        self._populate("")
        position_dialog_in_parent(self, top_spotlight=True)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        position_dialog_in_parent(self, top_spotlight=True)

    def _sync_dynamic_height(self) -> None:
        """Shrink dialog tightly to visible command rows so 1 match never leaves dead space."""
        count = self.list_widget.count()
        chrome_h = 92  # header + search input + card padding
        if count == 0:
            self.list_widget.setVisible(False)
            self._empty_label.setVisible(True)
            target_h = min(self._max_h, chrome_h + 44)
        else:
            self._empty_label.setVisible(False)
            self.list_widget.setVisible(True)
            row_h = 44  # 42px row + 2px spacing
            list_h = min(self._max_h - chrome_h, count * row_h + 8)
            self.list_widget.setFixedHeight(max(row_h + 4, list_h))
            target_h = min(self._max_h, chrome_h + max(row_h + 4, list_h) + 4)
        self.setFixedHeight(target_h)

    def _populate(self, query: str) -> None:
        q = query.strip().casefold()
        self.list_widget.clear()
        for spec in self._reg.all_specs():
            cat = strip_mnemonic(self._t(spec.category_key))
            lbl = strip_mnemonic(self._t(spec.label_key)).rstrip(".")
            sc = spec.action.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
            searchable = f"{cat} {lbl} {sc} {spec.action_id}".casefold()
            if q and q not in searchable:
                continue
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, spec)
            item.setSizeHint(QSize(0, 42))
            self.list_widget.addItem(item)

            row = QWidget(self.list_widget)
            row_lay = QHBoxLayout(row)
            row_lay.setContentsMargins(10, 4, 10, 4)
            row_lay.setSpacing(8)

            text_col = QVBoxLayout()
            text_col.setContentsMargins(0, 0, 0, 0)
            text_col.setSpacing(0)
            act_lbl = QLabel(lbl, row)
            act_lbl.setStyleSheet("font-size: 13px; font-weight: 500; background: transparent;")
            cat_lbl = QLabel(cat, row)
            cat_lbl.setStyleSheet("font-size: 11px; opacity: 0.72; background: transparent;")
            text_col.addWidget(act_lbl)
            text_col.addWidget(cat_lbl)
            row_lay.addLayout(text_col, 1)

            labels: list[QLabel] = [act_lbl, cat_lbl]
            if sc:
                sc_lbl = QLabel(sc, row)
                sc_lbl.setStyleSheet(
                    "font-size: 11px; font-family: monospace; opacity: 0.8; background: transparent;"
                )
                row_lay.addWidget(sc_lbl, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                labels.append(sc_lbl)
            row.setProperty("_labels", labels)
            self.list_widget.setItemWidget(item, row)
        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)
            self._sync_row_colors()
        self._sync_dynamic_height()

    def _sync_row_colors(self) -> None:
        cur = self.list_widget.currentItem()
        sel_col = self.palette().highlightedText().color().name()
        txt_col = self.palette().text().color().name()
        for idx in range(self.list_widget.count()):
            item = self.list_widget.item(idx)
            w = self.list_widget.itemWidget(item)
            if w is None:
                continue
            labels = w.property("_labels")
            if not isinstance(labels, list):
                continue
            c = sel_col if item is cur else txt_col
            for i, lbl in enumerate(labels):
                if not isinstance(lbl, QLabel):
                    continue
                if i == 0:
                    lbl.setStyleSheet(
                        f"color: {c}; font-size: 13px; font-weight: 500; background: transparent;"
                    )
                elif i == 1:
                    lbl.setStyleSheet(
                        f"color: {c}; font-size: 11px; opacity: 0.75; background: transparent;"
                    )
                else:
                    lbl.setStyleSheet(
                        f"color: {c}; font-size: 11px; font-family: monospace; opacity: 0.85; background: transparent;"
                    )

    def _run_item(self, item: QListWidgetItem) -> None:
        spec: ActionSpec | None = item.data(Qt.ItemDataRole.UserRole)
        self.accept()
        if spec is not None:
            spec.action.trigger()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            cur = self.list_widget.currentItem()
            if cur is not None:
                self._run_item(cur)
                return
        if event.key() == Qt.Key.Key_Down and self.search.hasFocus():
            self.list_widget.setCurrentRow(
                min(self.list_widget.count() - 1, self.list_widget.currentRow() + 1)
            )
            return
        if event.key() == Qt.Key.Key_Up and self.search.hasFocus():
            self.list_widget.setCurrentRow(max(0, self.list_widget.currentRow() - 1))
            return
        super().keyPressEvent(event)
