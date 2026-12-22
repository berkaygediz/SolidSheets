"""Formatting toolbar: bold, italic, underline, colours, alignment, number formats, freeze."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import QColorDialog, QComboBox, QMenu, QToolBar, QToolButton

from solidsheets.core.formatting import VALID_NUMBER_FORMATS, CellFormat
from solidsheets.ui.actions import ActionRegistry
from solidsheets.ui.icons import chevron_icon
from solidsheets.ui.theme import LIGHT, ThemeTokens


def _swatch_icon(hex_color: str, border_color: str) -> QIcon:
    pix = QPixmap(14, 14)
    if hex_color:
        pix.fill(QColor(hex_color))
    else:
        pix.fill(QColor(border_color))
    return QIcon(pix)


class FormattingBar(QToolBar):
    """Compact cell formatting toolbar."""

    def __init__(
        self,
        registry: ActionRegistry,
        translator: Callable[[str], str],
        on_number_format: Callable[[str], None],
        on_fg_color: Callable[[str | None], None],
        on_bg_color: Callable[[str | None], None],
        tokens: ThemeTokens = LIGHT,
        parent=None,
    ) -> None:
        super().__init__(translator("toolbar_format"), parent)
        self.setObjectName("FormattingToolbar")
        self.setMovable(False)
        self._t = translator
        self._tokens = tokens
        self._on_fg = on_fg_color
        self._on_bg = on_bg_color

        for aid in (
            "fmt.bold",
            "fmt.italic",
            "fmt.underline",
            None,
            "fmt.align_left",
            "fmt.align_center",
            "fmt.align_right",
            None,
        ):
            if aid is None:
                self.addSeparator()
            else:
                self.addAction(registry.get(aid))

        self.fg_btn = QToolButton(self)
        self.fg_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.fg_btn.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.fg_btn.setIcon(chevron_icon(tokens.text))
        self.fg_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.fg_btn.setText(translator("fmt_text_color"))
        self.fg_btn.setAccessibleName(translator("fmt_text_color"))
        self.fg_menu = QMenu(self.fg_btn)
        self.fg_btn.setMenu(self.fg_menu)
        self.addWidget(self.fg_btn)

        self.bg_btn = QToolButton(self)
        self.bg_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.bg_btn.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.bg_btn.setIcon(chevron_icon(tokens.text))
        self.bg_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.bg_btn.setText(translator("fmt_fill_color"))
        self.bg_btn.setAccessibleName(translator("fmt_fill_color"))
        self.bg_menu = QMenu(self.bg_btn)
        self.bg_btn.setMenu(self.bg_menu)
        self.addWidget(self.bg_btn)

        self._rebuild_color_menus()
        self.addSeparator()

        self.num_fmt_combo = QComboBox(self)
        self.num_fmt_combo.setAccessibleName(translator("fmt_number_format"))
        self.num_fmt_combo.setToolTip(translator("fmt_number_format"))
        self._populate_number_formats()
        self._rebuild_color_menus()
        self.num_fmt_combo.currentIndexChanged.connect(
            lambda idx: on_number_format(str(self.num_fmt_combo.itemData(idx)))
        )
        self.addWidget(self.num_fmt_combo)

        self.addSeparator()
        self.addAction(registry.get("view.freeze_row"))
        self.addAction(registry.get("view.freeze_col"))

    def _pick_custom_color(self, cb: Callable[[str | None], None]) -> None:
        chosen = QColorDialog.getColor(parent=self)
        if chosen.isValid():
            cb(chosen.name())

    def _rebuild_color_menus(self) -> None:
        self.fg_menu.clear()
        for label, hex_val in self._tokens.cell_fg_swatches:
            act = self.fg_menu.addAction(_swatch_icon(hex_val, self._tokens.border), label)
            val = hex_val or None
            act.triggered.connect(lambda _c=False, v=val: self._on_fg(v))
        self.fg_menu.addSeparator()
        self.fg_menu.addAction(self._t("fmt_custom_color")).triggered.connect(
            lambda: self._pick_custom_color(self._on_fg)
        )

        self.bg_menu.clear()
        for label, hex_val in self._tokens.cell_bg_swatches:
            act = self.bg_menu.addAction(_swatch_icon(hex_val, self._tokens.border), label)
            val = hex_val or None
            act.triggered.connect(lambda _c=False, v=val: self._on_bg(v))
        self.bg_menu.addSeparator()
        self.bg_menu.addAction(self._t("fmt_custom_color")).triggered.connect(
            lambda: self._pick_custom_color(self._on_bg)
        )

    def _populate_number_formats(self) -> None:
        current = self.num_fmt_combo.currentData()
        self.num_fmt_combo.blockSignals(True)
        self.num_fmt_combo.clear()
        for nf in VALID_NUMBER_FORMATS:
            self.num_fmt_combo.addItem(self._t(f"nf_{nf}"), nf)
        idx = self.num_fmt_combo.findData(current)
        self.num_fmt_combo.setCurrentIndex(max(0, idx))
        self.num_fmt_combo.blockSignals(False)

    def sync_from_cell(self, fmt: CellFormat, registry: ActionRegistry) -> None:
        """Reflect active cell's formatting state onto toolbar controls."""
        registry.get("fmt.bold").setChecked(fmt.bold)
        registry.get("fmt.italic").setChecked(fmt.italic)
        registry.get("fmt.underline").setChecked(fmt.underline)
        idx = self.num_fmt_combo.findData(fmt.number_format)
        if idx >= 0:
            self.num_fmt_combo.blockSignals(True)
            self.num_fmt_combo.setCurrentIndex(idx)
            self.num_fmt_combo.blockSignals(False)

    def set_tokens(self, tokens: ThemeTokens) -> None:
        self._tokens = tokens
        self.fg_btn.setIcon(chevron_icon(tokens.text))
        self.bg_btn.setIcon(chevron_icon(tokens.text))
        self._rebuild_color_menus()

    def retranslate(self, translator: Callable[[str], str]) -> None:
        self._t = translator
        self.setWindowTitle(translator("toolbar_format"))
        self.fg_btn.setText(translator("fmt_text_color"))
        self.fg_btn.setAccessibleName(translator("fmt_text_color"))
        self.bg_btn.setText(translator("fmt_fill_color"))
        self.bg_btn.setAccessibleName(translator("fmt_fill_color"))
        self.num_fmt_combo.setAccessibleName(translator("fmt_number_format"))
        self.num_fmt_combo.setToolTip(translator("fmt_number_format"))
        self._populate_number_formats()
        self._rebuild_color_menus()
