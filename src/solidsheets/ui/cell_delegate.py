"""Direct QPainter CellDelegate bypassing QSS item-style overhead for 60fps grid scrolling."""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem

from solidsheets.model.sheet_model import ERROR_ROLE, SEARCH_MATCH_ROLE
from solidsheets.ui.theme import LIGHT, ThemeTokens


class CellDelegate(QStyledItemDelegate):
    """Virtualised cell painter skipping QStyledItemDelegate QSS overhead on empty cells."""

    def __init__(self, tokens: ThemeTokens = LIGHT, parent=None) -> None:
        super().__init__(parent)
        self._tokens = tokens
        self._cache_colors(tokens)

    def _cache_colors(self, tokens: ThemeTokens) -> None:
        self._text_fg = QColor(tokens.text)
        self._sel_overlay = QColor(tokens.selection_bg)
        self._sel_overlay.setAlpha(105 if tokens.is_dark else 120)
        self._accent_pen = QPen(QColor(tokens.accent), 1.5)
        self._match_bg = QColor(tokens.match_bg)
        self._match_cur_bg = QColor(tokens.match_current_bg)
        self._err_fg = QColor(tokens.error_text)

    def set_tokens(self, tokens: ThemeTokens) -> None:
        self._tokens = tokens
        self._cache_colors(tokens)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex,
    ) -> None:
        state = option.state
        is_selected = bool(state & QStyle.StateFlag.State_Selected)
        has_focus = bool(state & QStyle.StateFlag.State_HasFocus)

        bg = index.data(Qt.ItemDataRole.BackgroundRole)
        if isinstance(bg, QColor):
            painter.fillRect(option.rect, bg)
        elif not is_selected:
            match_state = index.data(SEARCH_MATCH_ROLE)
            if match_state == 2:
                painter.fillRect(option.rect, self._match_cur_bg)
            elif match_state == 1:
                painter.fillRect(option.rect, self._match_bg)

        text = index.data(Qt.ItemDataRole.DisplayRole)
        if text:
            painter.save()
            err = index.data(ERROR_ROLE)
            if err:
                painter.setPen(self._err_fg)
            else:
                fg = index.data(Qt.ItemDataRole.ForegroundRole)
                painter.setPen(fg if isinstance(fg, QColor) else self._text_fg)
            custom_font = index.data(Qt.ItemDataRole.FontRole)
            if isinstance(custom_font, QFont):
                custom_font.setPointSizeF(option.font.pointSizeF())
                painter.setFont(custom_font)
            else:
                painter.setFont(option.font)
            align = index.data(Qt.ItemDataRole.TextAlignmentRole)
            flags = (int(align) if align is not None else int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)) | Qt.TextFlag.TextSingleLine
            painter.drawText(option.rect.adjusted(5, 0, -5, 0), flags, str(text))
            painter.restore()

        if is_selected:
            painter.fillRect(option.rect, self._sel_overlay)
            if has_focus:
                painter.save()
                painter.setPen(self._accent_pen)
                painter.drawRect(option.rect.adjusted(1, 1, -1, -1))
                painter.restore()
