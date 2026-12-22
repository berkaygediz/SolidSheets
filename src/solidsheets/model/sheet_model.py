"""QAbstractTableModel projecting a sparse Sheet with bounded viewport memoization."""

from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QColor, QFont

from solidsheets.core.cell import cell_from_raw
from solidsheets.core.commands import CommandResult, SetCells
from solidsheets.core.document import Document
from solidsheets.core.formatting import resolve_alignment
from solidsheets.core.selection import col_to_letters
from solidsheets.core.sheet import Sheet
from solidsheets.ui.theme import LIGHT, ThemeTokens

RAW_ROLE = Qt.ItemDataRole.UserRole + 1
CELL_FORMAT_ROLE = Qt.ItemDataRole.UserRole + 2
ERROR_ROLE = Qt.ItemDataRole.UserRole + 3
SEARCH_MATCH_ROLE = Qt.ItemDataRole.UserRole + 4

_DISPLAY_CACHE_MAX = 8192


class SheetModel(QAbstractTableModel):
    """Virtualised Qt table model backed by a sparse core Sheet with memoized view roles."""

    documentMutated = Signal()

    def __init__(
        self,
        document: Document | None = None,
        sheet_index: int = 0,
        tokens: ThemeTokens = LIGHT,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._document = document or Document()
        self._sheet_index = sheet_index
        self._tokens = tokens
        self._matches: set[tuple[int, int]] = set()
        self._current_match: tuple[int, int] | None = None
        self._decimal_mode: str = "auto"
        self._decimal_places: int = -1
        self._hide_zeros: bool = False
        self._display_cache: dict[tuple[int, int], str] = {}
        self._font_cache: dict[tuple[bool, bool, bool], QFont] = {}
        self._color_cache: dict[str, QColor] = {}
        self._rebuild_token_colors()

    def _rebuild_token_colors(self) -> None:
        self._err_color = QColor(self._tokens.error_text)
        self._match_color = QColor(self._tokens.match_bg)
        self._match_cur_color = QColor(self._tokens.match_current_bg)

    def _get_color(self, hex_str: str) -> QColor:
        color = self._color_cache.get(hex_str)
        if color is None:
            color = QColor(hex_str)
            self._color_cache[hex_str] = color
        return color

    def _get_font(self, bold: bool, italic: bool, underline: bool) -> QFont:
        key = (bold, italic, underline)
        font = self._font_cache.get(key)
        if font is None:
            font = QFont()
            font.setBold(bold)
            font.setItalic(italic)
            font.setUnderline(underline)
            self._font_cache[key] = font
        return font

    def clear_view_cache(self) -> None:
        self._display_cache.clear()

    def set_decimal_mode(self, mode: str) -> None:
        self._decimal_mode = mode

    def set_display_options(self, decimal_places: int = -1, hide_zeros: bool = False) -> None:
        """Apply global general decimal precision and hide-zero display options."""
        dp = max(-1, min(6, int(decimal_places)))
        hz = bool(hide_zeros)
        if dp != self._decimal_places or hz != self._hide_zeros:
            self._decimal_places = dp
            self._hide_zeros = hz
            self._display_cache.clear()
            if self.rowCount() > 0 and self.columnCount() > 0:
                self.dataChanged.emit(self.index(0, 0), self.index(self.rowCount() - 1, self.columnCount() - 1))

    @property
    def document(self) -> Document:
        return self._document

    @property
    def sheet_index(self) -> int:
        return self._sheet_index

    @property
    def sheet(self) -> Sheet:
        idx = max(0, min(len(self._document.sheets) - 1, self._sheet_index))
        return self._document.sheets[idx]

    def set_document(self, document: Document, sheet_index: int = 0) -> None:
        self.beginResetModel()
        self._document = document
        self._sheet_index = sheet_index
        self._matches.clear()
        self._current_match = None
        self._display_cache.clear()
        self.endResetModel()
        self.documentMutated.emit()

    def set_sheet_index(self, sheet_index: int) -> None:
        if 0 <= sheet_index < len(self._document.sheets):
            self.beginResetModel()
            self._sheet_index = sheet_index
            self._document.set_active_index(sheet_index)
            self._display_cache.clear()
            self.endResetModel()
            self.documentMutated.emit()

    def set_tokens(self, tokens: ThemeTokens) -> None:
        self._tokens = tokens
        self._rebuild_token_colors()
        if self.rowCount() > 0 and self.columnCount() > 0:
            self.dataChanged.emit(
                self.index(0, 0),
                self.index(self.rowCount() - 1, self.columnCount() - 1),
            )

    def set_search_matches(
        self,
        matches: set[tuple[int, int]],
        current: tuple[int, int] | None = None,
    ) -> None:
        self._matches = set(matches)
        self._current_match = current
        if self.rowCount() > 0 and self.columnCount() > 0:
            self.dataChanged.emit(
                self.index(0, 0),
                self.index(self.rowCount() - 1, self.columnCount() - 1),
            )

    def apply_command_result(self, result: CommandResult | None) -> None:
        """Synchronise Qt model notifications after a Document command/undo/redo."""
        if result is None:
            return
        self._display_cache.clear()
        if result.structural or result.sheet_list_changed:
            self.beginResetModel()
            self._sheet_index = self._document.active_index
            self.endResetModel()
        elif result.sheet_index == self._sheet_index and result.rect is not None:
            rect = result.rect.normalized()
            top_left = self.index(0, 0)
            bot_right = self.index(
                max(rect.bottom, self.rowCount() - 1),
                max(rect.right, self.columnCount() - 1),
            )
            self.dataChanged.emit(top_left, bot_right)
        else:
            if self.rowCount() > 0 and self.columnCount() > 0:
                self.dataChanged.emit(
                    self.index(0, 0),
                    self.index(self.rowCount() - 1, self.columnCount() - 1),
                )
        self.documentMutated.emit()

    # ------------------------------------------------------------ Qt model API
    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802, B008
        if parent.isValid():
            return 0
        return self.sheet.row_count

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802, B008
        if parent.isValid():
            return 0
        return self.sheet.col_count

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        return (
            Qt.ItemFlag.ItemIsSelectable
            | Qt.ItemFlag.ItemIsEditable
            | Qt.ItemFlag.ItemIsEnabled
        )

    def headerData(  # noqa: N802
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> object:
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal:
            return col_to_letters(section)
        return str(section + 1)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> object:  # noqa: B008
        if not index.isValid():
            return None
        row, col = index.row(), index.column()
        sheet = self.sheet

        if role == SEARCH_MATCH_ROLE:
            if (row, col) == self._current_match:
                return 2
            return 1 if (row, col) in self._matches else 0
        if role == Qt.ItemDataRole.BackgroundRole:
            if (row, col) == self._current_match:
                return self._match_cur_color
            if (row, col) in self._matches:
                return self._match_color
            fmt = sheet.format_at(row, col)
            return self._get_color(fmt.bg_color) if fmt.bg_color else None

        # Fast path for empty sparse cells so 60fps scrolling never allocates or queries unused roles.
        if sheet.raw_at(row, col) == "" and sheet.error_at(row, col) is None and sheet.format_at(row, col).is_default:
            if role == Qt.ItemDataRole.DisplayRole:
                return ""
            if role == Qt.ItemDataRole.TextAlignmentRole:
                return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            return None

        if role == Qt.ItemDataRole.DisplayRole:
            coord = (row, col)
            if (cached := self._display_cache.get(coord)) is not None:
                return cached
            val = sheet.value_at(row, col)
            fmt = sheet.format_at(row, col)
            if self._hide_zeros and isinstance(val, (int, float)) and not isinstance(val, bool) and val == 0:
                text = ""
            elif (
                self._decimal_places >= 0
                and fmt.number_format == "general"
                and isinstance(val, (int, float))
                and not isinstance(val, bool)
                and sheet.error_at(row, col) is None
            ):
                text = f"{float(val):,.{self._decimal_places}f}"
            else:
                text = sheet.display_at(row, col)
            if len(self._display_cache) >= _DISPLAY_CACHE_MAX:
                self._display_cache.clear()
            self._display_cache[coord] = text
            return text
        if role in (Qt.ItemDataRole.EditRole, RAW_ROLE):
            return sheet.raw_at(row, col)
        if role == CELL_FORMAT_ROLE:
            return sheet.format_at(row, col)
        if role == ERROR_ROLE:
            return sheet.error_at(row, col)
        if role == Qt.ItemDataRole.TextAlignmentRole:
            align = resolve_alignment(sheet.value_at(row, col), sheet.format_at(row, col))
            if align == "right":
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if align == "center":
                return int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        if role == Qt.ItemDataRole.FontRole:
            fmt = sheet.format_at(row, col)
            return self._get_font(fmt.bold, fmt.italic, fmt.underline) if (fmt.bold or fmt.italic or fmt.underline) else None
        if role == Qt.ItemDataRole.ForegroundRole:
            if sheet.error_at(row, col) is not None:
                return self._err_color
            fmt = sheet.format_at(row, col)
            return self._get_color(fmt.fg_color) if fmt.fg_color else None
        if role == Qt.ItemDataRole.ToolTipRole:
            raw = sheet.raw_at(row, col)
            err = sheet.error_at(row, col)
            if err:
                return f"{err} ({raw})" if raw else err
            return raw if raw.startswith("=") else None
        return None

    def setData(  # noqa: N802
        self,
        index: QModelIndex,
        value: object,
        role: int = Qt.ItemDataRole.EditRole,
    ) -> bool:
        if not index.isValid() or role != Qt.ItemDataRole.EditRole:
            return False
        row, col = index.row(), index.column()
        text = "" if value is None else str(value)
        current_raw = self.sheet.raw_at(row, col)
        if text == current_raw:
            return False
        fmt = self.sheet.format_at(row, col)
        cell = cell_from_raw(text, fmt=fmt)
        if self._decimal_mode == "comma" and not cell.is_formula:
            from solidsheets.core.cell import Cell, coerce_scalar

            cell = Cell(raw=text, value=coerce_scalar(text, "comma"), error=None, fmt=fmt)
        result = self._document.apply(SetCells(self._sheet_index, [(row, col, cell)]))
        self.apply_command_result(result)
        return True
