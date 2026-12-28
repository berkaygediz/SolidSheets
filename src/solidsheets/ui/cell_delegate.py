"""Direct QPainter CellDelegate with smart text overflow and clean range tinting."""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTableView

from solidsheets.model.sheet_model import ERROR_ROLE, SEARCH_MATCH_ROLE, VISUAL_ROLE
from solidsheets.ui.cell_visuals import (
    ColorScaleRule,
    DataBarRule,
    IconSetRule,
    SparklineSpec,
    paint_color_scale,
    paint_data_bar,
    paint_icon_set,
    paint_sparkline,
)
from solidsheets.ui.theme import LIGHT, ThemeTokens


class CellDelegate(QStyledItemDelegate):
    """Virtualised cell painter skipping QSS overhead while supporting text overflow into empty neighbors."""

    def __init__(self, tokens: ThemeTokens = LIGHT, parent=None) -> None:
        super().__init__(parent)
        self._tokens = tokens
        self._cache_colors(tokens)

    def _cache_colors(self, tokens: ThemeTokens, chrome_tokens: ThemeTokens | None = None) -> None:
        accent_src = chrome_tokens or tokens
        self._text_fg = QColor(tokens.text)
        self._sel_overlay = QColor(accent_src.selection_bg)
        self._sel_overlay.setAlpha(72 if tokens.is_dark else 90)
        self._match_bg = QColor(tokens.match_bg)
        self._match_cur_bg = QColor(tokens.match_current_bg)
        self._err_fg = QColor(tokens.error_text)

    def set_tokens(self, tokens: ThemeTokens, chrome_tokens: ThemeTokens | None = None) -> None:
        self._tokens = tokens
        self._cache_colors(tokens, chrome_tokens=chrome_tokens)

    def _overflow_rect(
        self,
        rect: QRect,
        index: QModelIndex,
        text: str,
        font: QFont,
        left_pad: int,
    ) -> QRect:
        """Extend left-aligned text cleanly across empty adjacent cells on the right."""
        view = self.parent()
        if not isinstance(view, QTableView) or not text:
            return rect.adjusted(left_pad, 0, -5, 0)
        needed = QFontMetrics(font).horizontalAdvance(text) + left_pad + 6
        if needed <= rect.width():
            return rect.adjusted(left_pad, 0, -5, 0)
        model = index.model()
        if model is None:
            return rect.adjusted(left_pad, 0, -5, 0)
        row = index.row()
        col = index.column()
        max_col = min(model.columnCount() - 1, col + 12)
        extra_w = 0
        c = col + 1
        while c <= max_col and rect.width() + extra_w < needed:
            neighbor = model.index(row, c)
            if neighbor.data(Qt.ItemDataRole.DisplayRole):
                break
            extra_w += view.columnWidth(c)
            c += 1
        return QRect(rect.left() + left_pad, rect.top(), rect.width() + extra_w - left_pad - 4, rect.height())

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

        visual_payload = index.data(VISUAL_ROLE)
        left_pad = 5
        if isinstance(visual_payload, tuple) and len(visual_payload) == 2:
            vis, num = visual_payload
            rectf = QRectF(option.rect)
            if isinstance(vis, ColorScaleRule) and num is not None:
                paint_color_scale(painter, rectf, num, vis)
            elif isinstance(vis, DataBarRule) and num is not None:
                paint_data_bar(painter, rectf, num, vis)
            elif isinstance(vis, IconSetRule) and num is not None:
                paint_icon_set(painter, rectf, num, vis)
                left_pad = 20
            elif isinstance(vis, SparklineSpec):
                paint_sparkline(painter, rectf, vis)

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
                draw_font = QFont(custom_font)
                draw_font.setPointSizeF(option.font.pointSizeF())
            else:
                draw_font = option.font
            painter.setFont(draw_font)
            align = index.data(Qt.ItemDataRole.TextAlignmentRole)
            flags = (
                int(align)
                if align is not None
                else int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            ) | Qt.TextFlag.TextSingleLine
            is_left = bool(flags & int(Qt.AlignmentFlag.AlignLeft)) and not bool(
                flags & int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignHCenter)
            )
            text_str = str(text)
            if is_left and visual_payload is None:
                draw_rect = self._overflow_rect(option.rect, index, text_str, draw_font, left_pad)
                if draw_rect.right() > option.rect.right():
                    painter.setClipping(False)
            else:
                draw_rect = option.rect.adjusted(left_pad, 0, -5, 0)
            painter.drawText(draw_rect, flags, text_str)
            painter.restore()

        # Tint selected range while keeping the active anchor cell clean white (unified border painted by SheetView)
        if is_selected and not has_focus:
            painter.fillRect(option.rect, self._sel_overlay)
