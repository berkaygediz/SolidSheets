"""Multi-level Custom Sort dialog and execution helper for SolidSheets."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from solidsheets.core.cell import CellValue
from solidsheets.core.sheet import Sheet

__all__ = ["CustomSortDialog", "SortLevel", "apply_multi_sort"]


@dataclass(frozen=True, slots=True)
class SortLevel:
    """One sort key (0-indexed column + ascending flag)."""

    col: int
    ascending: bool = True


def _cell_sort_key(val: CellValue) -> tuple[int, float, str]:
    if val is None or val == "":
        return (3, 0.0, "")
    if isinstance(val, bool):
        return (2, 1.0 if val else 0.0, "")
    if isinstance(val, (int, float)):
        return (0, float(val), "")
    return (1, 0.0, str(val).casefold())


def apply_multi_sort(
    sheet: Sheet,
    levels: list[SortLevel],
    *,
    has_header: bool = True,
) -> int:
    """Sort used rows of `sheet` by multiple `SortLevel` keys in-place."""
    if not levels:
        return 0
    used_r, used_c = sheet.used_bounds()
    start_r = 1 if has_header else 0
    if used_r <= start_r + 1 or used_c == 0:
        return 0

    row_indices = list(range(start_r, used_r))
    snapshots = {
        r: [sheet.get(r, c) for c in range(used_c)]
        for r in row_indices
    }

    # Python's Timsort is stable: sort from least-significant level to most-significant.
    for lvl in reversed(levels):
        if not (0 <= lvl.col < used_c):
            continue
        row_indices.sort(
            key=lambda r, col=lvl.col: _cell_sort_key(snapshots[r][col].value),
            reverse=not lvl.ascending,
        )

    for dest_r, src_r in enumerate(row_indices, start=start_r):
        for c, cell in enumerate(snapshots[src_r]):
            sheet.set(dest_r, c, cell)
    return len(row_indices)


class CustomSortDialog(QDialog):
    """Multi-level Custom Sort dialog with Add/Delete Level and header toggle."""

    def __init__(self, headers: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Custom Sort")
        self.setMinimumWidth(420)
        self._headers = headers or ["Column A"]
        self._rows: list[tuple[QWidget, QComboBox, QComboBox]] = []

        root = QVBoxLayout(self)
        top = QHBoxLayout()
        add_btn = QPushButton("+ Add Level", self)
        add_btn.clicked.connect(self._add_level)
        del_btn = QPushButton("- Delete Level", self)
        del_btn.clicked.connect(self._delete_level)
        self._header_chk = QCheckBox("My data has headers", self)
        self._header_chk.setChecked(True)
        top.addWidget(add_btn)
        top.addWidget(del_btn)
        top.addStretch(1)
        top.addWidget(self._header_chk)
        root.addLayout(top)

        self._levels_layout = QVBoxLayout()
        root.addLayout(self._levels_layout)
        self._add_level()

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _add_level(self) -> None:
        row_w = QWidget(self)
        h = QHBoxLayout(row_w)
        h.setContentsMargins(0, 2, 0, 2)
        col_combo = QComboBox(row_w)
        for idx, name in enumerate(self._headers):
            col_combo.addItem(name, idx)
        ord_combo = QComboBox(row_w)
        ord_combo.addItem("A to Z / Smallest to Largest", True)
        ord_combo.addItem("Z to A / Largest to Smallest", False)
        h.addWidget(col_combo, 2)
        h.addWidget(ord_combo, 2)
        self._levels_layout.addWidget(row_w)
        self._rows.append((row_w, col_combo, ord_combo))

    def _delete_level(self) -> None:
        if len(self._rows) <= 1:
            return
        row_w, _, _ = self._rows.pop()
        self._levels_layout.removeWidget(row_w)
        row_w.deleteLater()

    def levels(self) -> list[SortLevel]:
        return [
            SortLevel(
                col=int(col_c.currentData() or 0),
                ascending=bool(ord_c.currentData()),
            )
            for _, col_c, ord_c in self._rows
        ]

    def has_header(self) -> bool:
        return self._header_chk.isChecked()
