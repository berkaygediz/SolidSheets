"""Unified window-bounded spotlight Command Palette matching SolidWriting's UX."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QColor, QKeySequence, QMouseEvent, QPainter, QPaintEvent, QPalette, QPen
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


class _VectorCloseButton(QPushButton):
    """Crisp vector close button whose stroke tracks the active theme palette."""

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        ink = self.palette().color(QPalette.ColorRole.ButtonText)
        pen = QPen(ink, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        cx = self.width() / 2.0
        cy = self.height() / 2.0
        d = 4.2
        painter.drawLine(int(cx - d), int(cy - d), int(cx + d), int(cy + d))
        painter.drawLine(int(cx + d), int(cy - d), int(cx - d), int(cy + d))
        painter.end()


class CommandPaletteDialog(QDialog):
    """Window-bounded spotlight command palette with multi-token filter and dynamic height."""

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
        self._bounded_overlay = parent is not None
        self.setObjectName("CommandPaletteBackdrop")
        self.setWindowTitle(strip_mnemonic(translator("command_palette")))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, self._bounded_overlay)

        parent_w = parent.width() if parent is not None and parent.width() > 0 else 960
        parent_h = parent.height() if parent is not None and parent.height() > 0 else 680
        self._mobile = parent_w < 600
        if self._bounded_overlay:
            self._target_w = (
                max(260, parent_w - 16)
                if self._mobile
                else min(560, max(320, int(parent_w * 0.92)))
            )
            self._max_h = max(200, int(parent_h * (0.72 if self._mobile else 0.64)))
        else:
            self._target_w = 560
            self._max_h = 440

        outer = QVBoxLayout(self)
        outer.setSpacing(0)

        self.card = QFrame(self)
        self.card.setObjectName("CommandPaletteCard")
        self.card.setFixedWidth(self._target_w)
        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        hdr_row = QHBoxLayout()
        hdr_row.setContentsMargins(2, 0, 0, 0)
        header = QLabel(strip_mnemonic(translator("command_palette")), self.card)
        header.setObjectName("CommandPaletteTitle")
        self.close_btn = _VectorCloseButton("", self.card)
        self.close_btn.setObjectName("CommandPaletteCloseBtn")
        btn_dim = 40 if self._mobile else 28
        self.close_btn.setFixedSize(btn_dim, btn_dim)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setToolTip(strip_mnemonic(translator("cancel")))
        self.close_btn.setAccessibleName(strip_mnemonic(translator("cancel")))
        self.close_btn.clicked.connect(self.reject)
        hdr_row.addWidget(header, 1)
        hdr_row.addWidget(self.close_btn, 0)

        self.search = QLineEdit(self.card)
        self.search.setObjectName("CommandPaletteSearch")
        self.search.setPlaceholderText(translator("command_palette_placeholder"))
        self.search.setMinimumHeight(44 if self._mobile else 38)
        self.search.textChanged.connect(self._populate)

        self.list_widget = QListWidget(self.card)
        self.list_widget.setObjectName("CommandPaletteList")
        self.list_widget.setFrameShape(QFrame.Shape.NoFrame)
        self.list_widget.setSpacing(2)
        self.list_widget.setMouseTracking(True)
        self.list_widget.setCursor(Qt.CursorShape.PointingHandCursor)
        self.list_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list_widget.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list_widget.currentItemChanged.connect(lambda *_: self._sync_row_colors())
        self.list_widget.itemActivated.connect(self._run_item)
        self.list_widget.itemClicked.connect(self._run_item)
        self.list_widget.entered.connect(
            lambda idx: self.list_widget.setCurrentRow(idx.row()) if idx.isValid() else None
        )
        install_touch_scroll(self.list_widget, horizontal=False, vertical=True)

        self._empty_label = QLabel(translator("no_results"), self.card)
        self._empty_label.setObjectName("CommandPaletteEmpty")
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setVisible(False)

        layout.addLayout(hdr_row)
        layout.addWidget(self.search)
        layout.addWidget(self.list_widget, 1)
        layout.addWidget(self._empty_label)

        if self._bounded_overlay:
            top_pad = 12 if self._mobile else max(48, int(parent_h * 0.11))
            side_pad = 8 if self._mobile else 12
            outer.setContentsMargins(side_pad, top_pad, side_pad, 12)
            outer.addWidget(self.card, 0, Qt.AlignmentFlag.AlignHCenter)
            outer.addStretch(1)
            self._sync_overlay_bounds()
        else:
            outer.setContentsMargins(0, 0, 0, 0)
            outer.addWidget(self.card)
            self.setFixedWidth(self._target_w)

        self._populate("")
        if not self._bounded_overlay:
            position_dialog_in_parent(self, top_spotlight=True)

    def _sync_overlay_bounds(self) -> None:
        """Bound the translucent backdrop tightly inside the parent MainWindow."""
        par = self._parent_ref
        if par is None:
            return
        geo = par.geometry()
        w = max(280, geo.width())
        h = max(220, geo.height())
        self.setFixedSize(w, h)
        self.move(geo.topLeft())

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._bounded_overlay:
            self._sync_overlay_bounds()
        else:
            position_dialog_in_parent(self, top_spotlight=True)
        self.search.setFocus()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        if self._bounded_overlay:
            painter = QPainter(self)
            scrim = QColor(self.palette().color(QPalette.ColorRole.Shadow))
            scrim.setAlpha(72)
            painter.fillRect(self.rect(), scrim)
            painter.end()
            return
        super().paintEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._bounded_overlay and event.button() == Qt.MouseButton.LeftButton:
            pos = QPoint(int(event.position().x()), int(event.position().y()))
            if not self.card.geometry().contains(pos):
                self.reject()
                event.accept()
                return
        super().mousePressEvent(event)

    def _sync_dynamic_height(self) -> None:
        """Shrink the card tightly to visible command rows with zero dead space."""
        count = self.list_widget.count()
        chrome_h = 104 if self._mobile else 92
        row_h = 46 if self._mobile else 44
        if count == 0:
            self.list_widget.setVisible(False)
            self._empty_label.setVisible(True)
            target_h = min(self._max_h, chrome_h + 44)
        else:
            self._empty_label.setVisible(False)
            self.list_widget.setVisible(True)
            list_h = min(self._max_h - chrome_h, count * row_h + 8)
            self.list_widget.setFixedHeight(max(row_h + 4, list_h))
            target_h = min(self._max_h, chrome_h + max(row_h + 4, list_h) + 4)
        self.card.setFixedHeight(target_h)
        if not self._bounded_overlay:
            self.setFixedHeight(target_h)

    def _populate(self, query: str) -> None:
        tokens = [tok for tok in query.strip().casefold().split() if tok]
        self.list_widget.clear()
        row_h = 44 if self._mobile else 42
        for spec in self._reg.all_specs():
            cat = strip_mnemonic(self._t(spec.category_key))
            lbl = strip_mnemonic(self._t(spec.label_key)).rstrip(".")
            sc = spec.action.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
            searchable = f"{cat} {lbl} {sc} {spec.action_id}".casefold()
            if tokens and not all(tok in searchable for tok in tokens):
                continue
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, spec)
            item.setSizeHint(QSize(0, row_h))
            self.list_widget.addItem(item)

            row = QWidget(self.list_widget)
            row.setCursor(Qt.CursorShape.PointingHandCursor)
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
                    "font-size: 11px; font-family: monospace; opacity: 0.8; "
                    "background: transparent;"
                )
                row_lay.addWidget(
                    sc_lbl, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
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
                        f"color: {c}; font-size: 11px; font-family: monospace; opacity: 0.85; "
                        "background: transparent;"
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
