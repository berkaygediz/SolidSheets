"""Modern searchable fx Formula Panel with category chips and live calculated result preview."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPoint, QSize, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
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

from solidsheets.core.document import Document
from solidsheets.ui.formula_presets import FxPreset, build_fx_presets, preview_formula


class FxPopup(QFrame):
    """Floating searchable fx panel showing categories, descriptions, and live result previews."""

    formulaPicked = Signal(str, object, object)  # (formula, target_row | None, target_col | None)
    allFormulasRequested = Signal()

    def __init__(self, translator: Callable[[str], str], parent=None) -> None:
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self._t = translator
        self.setObjectName("CommandPaletteCard")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setFixedSize(460, 390)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 10)
        root.setSpacing(8)

        self.header_lbl = QLabel("", self)
        self.header_lbl.setStyleSheet("font-weight: 600; font-size: 13px;")
        self.search_box = QLineEdit(self)
        self.search_box.setPlaceholderText(translator("fx_search_placeholder"))
        self.search_box.textChanged.connect(self._render_list)

        cat_row = QHBoxLayout()
        cat_row.setSpacing(4)
        self._active_cat = "all"
        self._cat_btns: list[tuple[QPushButton, str, str]] = []
        for cat_id, key in (
            ("all", "fx_cat_all"),
            ("quick", "fx_cat_quick"),
            ("stats", "fx_cat_stats"),
            ("math", "fx_cat_math"),
            ("logic", "fx_cat_logic"),
            ("text", "fx_cat_text"),
        ):
            btn = QPushButton(translator(key), self)
            btn.setCheckable(True)
            btn.setChecked(cat_id == "all")
            btn.clicked.connect(lambda _c=False, cid=cat_id: self._select_category(cid))
            cat_row.addWidget(btn)
            self._cat_btns.append((btn, cat_id, key))

        self.list_widget = QListWidget(self)
        self.list_widget.setFrameShape(QFrame.Shape.NoFrame)
        self.list_widget.setSpacing(2)
        self.list_widget.itemActivated.connect(self._emit_item)
        self.list_widget.itemClicked.connect(self._emit_item)

        footer = QHBoxLayout()
        self.all_btn = QPushButton(translator("fx_all_formulas"), self)
        self.all_btn.clicked.connect(lambda: (self.close(), self.allFormulasRequested.emit()))
        self.close_btn = QPushButton(translator("close_panel"), self)
        self.close_btn.clicked.connect(self.close)
        footer.addWidget(self.all_btn)
        footer.addStretch(1)
        footer.addWidget(self.close_btn)

        root.addWidget(self.header_lbl)
        root.addWidget(self.search_box)
        root.addLayout(cat_row)
        root.addWidget(self.list_widget, 1)
        root.addLayout(footer)

        self._presets: list[FxPreset] = []
        self._previews: dict[str, str] = {}

    def open_for_context(
        self,
        anchor_global: QPoint,
        doc: Document,
        sheet_index: int,
        rect,
        cur_r: int,
        cur_c: int,
        lang_tag: str,
    ) -> None:
        self._presets = build_fx_presets(doc, sheet_index, rect, cur_r, cur_c, lang_tag=lang_tag)
        self._previews.clear()
        for p in self._presets:
            try:
                res = preview_formula(doc, sheet_index, p.formula, (p.target_row or cur_r, p.target_col or cur_c))
            except Exception:  # noqa: BLE001
                res = ""
            self._previews[p.formula] = res
        ref_info = ""
        if self._presets and ":" in self._presets[0].formula:
            ref_info = self._presets[0].formula.split("(", 1)[1].rstrip(")")
        self.header_lbl.setText(
            f"fx  ·  {ref_info}" if ref_info else "fx"
        )
        self.search_box.clear()
        self._active_cat = "all"
        for btn, cid, _ in self._cat_btns:
            btn.setChecked(cid == "all")
        self._render_list("")

        if (scr := QGuiApplication.screenAt(anchor_global) or QGuiApplication.primaryScreen()) is not None:
            geom = scr.availableGeometry()
            x = max(geom.left() + 8, min(anchor_global.x(), geom.right() - self.width() - 8))
            y = max(geom.top() + 8, min(anchor_global.y(), geom.bottom() - self.height() - 8))
            self.move(x, y)
        self.show()
        self.search_box.setFocus()

    def _select_category(self, cat_id: str) -> None:
        self._active_cat = cat_id
        for btn, cid, _ in self._cat_btns:
            btn.setChecked(cid == cat_id)
        self._render_list(self.search_box.text())

    def _render_list(self, query: str) -> None:
        q = query.strip().casefold()
        self.list_widget.clear()
        for preset in self._presets:
            if self._active_cat != "all":
                if self._active_cat == "quick" and preset.category != "quick":
                    continue
                if self._active_cat != "quick" and preset.category != self._active_cat:
                    continue
            searchable = f"{preset.name} {preset.formula} {preset.description}".casefold()
            if q and q not in searchable:
                continue
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, preset)
            item.setSizeHint(QSize(0, 44))
            self.list_widget.addItem(item)

            row = QWidget(self.list_widget)
            lay = QVBoxLayout(row)
            lay.setContentsMargins(8, 3, 8, 3)
            lay.setSpacing(1)
            top = QHBoxLayout()
            top.setContentsMargins(0, 0, 0, 0)
            lbl_formula = QLabel(f"<b>{preset.name}</b>  <code>{preset.formula}</code>", row)
            prev = self._previews.get(preset.formula, "")
            lbl_prev = QLabel(f"= {prev}" if prev else "", row)
            lbl_prev.setStyleSheet("font-size: 11px; font-weight: 600; opacity: 0.85;")
            top.addWidget(lbl_formula, 1)
            top.addWidget(lbl_prev)
            lbl_desc = QLabel(preset.description, row)
            lbl_desc.setStyleSheet("font-size: 11px; opacity: 0.78;")
            lay.addLayout(top)
            lay.addWidget(lbl_desc)
            self.list_widget.setItemWidget(item, row)
        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)

    def _emit_item(self, item: QListWidgetItem) -> None:
        preset: FxPreset | None = item.data(Qt.ItemDataRole.UserRole)
        self.close()
        if preset is not None:
            self.formulaPicked.emit(preset.formula, preset.target_row, preset.target_col)
