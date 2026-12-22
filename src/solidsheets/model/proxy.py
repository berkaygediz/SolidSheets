"""Sort and filter proxy model preserving header row 0 when filtering."""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, QSortFilterProxyModel, Qt


class SheetFilterProxyModel(QSortFilterProxyModel):
    """Numeric-aware sort and per-column substring filter over SheetModel."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._filter_col: int = -1
        self._filter_text: str = ""
        self._keep_header_row: bool = True
        self.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)

    @property
    def filter_active(self) -> bool:
        return self._filter_col >= 0 and bool(self._filter_text)

    def set_column_filter(self, col: int, query: str, keep_header_row: bool = True) -> None:
        self.beginFilterChange()
        self._filter_col = col
        self._filter_text = query.strip().casefold()
        self._keep_header_row = keep_header_row
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)

    def clear_filter(self) -> None:
        self.beginFilterChange()
        self._filter_col = -1
        self._filter_text = ""
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:  # noqa: N802
        if not self.filter_active:
            return True
        if self._keep_header_row and source_row == 0:
            return True
        model = self.sourceModel()
        if model is None:
            return True
        idx = model.index(source_row, self._filter_col, source_parent)
        text = str(model.data(idx, Qt.ItemDataRole.DisplayRole) or "").casefold()
        return self._filter_text in text

    def lessThan(self, source_left: QModelIndex, source_right: QModelIndex) -> bool:  # noqa: N802
        l_text = str(source_left.data(Qt.ItemDataRole.DisplayRole) or "").strip()
        r_text = str(source_right.data(Qt.ItemDataRole.DisplayRole) or "").strip()
        try:
            return float(l_text.replace(",", "")) < float(r_text.replace(",", ""))
        except ValueError:
            return l_text.casefold() < r_text.casefold()
