"""Pure Python undoable command objects for Document mutations."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol

from solidsheets.core.cell import EMPTY_CELL, Cell, cell_from_raw
from solidsheets.core.selection import Rect
from solidsheets.core.sheet import Sheet

if TYPE_CHECKING:
    from solidsheets.core.document import Document


@dataclass(frozen=True, slots=True)
class CommandResult:
    """Describes the scope of a command execution for model/view refresh."""

    sheet_index: int
    rect: Rect | None = None
    structural: bool = False
    sheet_list_changed: bool = False


class Command(Protocol):
    """Protocol implemented by every undoable document command."""

    def do(self, doc: Document) -> CommandResult: ...
    def undo(self, doc: Document) -> CommandResult: ...


@dataclass(slots=True)
class SetCells:
    """Atomic batch edit of one or many cells (e.g. single edit or 20k paste)."""

    sheet_index: int
    edits: list[tuple[int, int, Cell]]
    _before: list[tuple[int, int, Cell]] = field(default_factory=list, init=False, repr=False)
    _prev_rows: int = field(default=0, init=False, repr=False)
    _prev_cols: int = field(default=0, init=False, repr=False)
    _rect: Rect | None = field(default=None, init=False, repr=False)

    def do(self, doc: Document) -> CommandResult:
        sheet = doc.sheets[self.sheet_index]
        if not self._before:
            self._prev_rows = sheet.row_count
            self._prev_cols = sheet.col_count
            self._before = [(r, c, sheet.get(r, c)) for r, c, _ in self.edits]
        self._rect = sheet.apply_bulk(self.edits)
        return CommandResult(
            sheet_index=self.sheet_index,
            rect=self._rect,
            structural=(sheet.row_count != self._prev_rows or sheet.col_count != self._prev_cols),
        )

    def undo(self, doc: Document) -> CommandResult:
        sheet = doc.sheets[self.sheet_index]
        structural = sheet.row_count != self._prev_rows or sheet.col_count != self._prev_cols
        rect = sheet.apply_bulk(self._before)
        sheet.row_count = self._prev_rows
        sheet.col_count = self._prev_cols
        return CommandResult(sheet_index=self.sheet_index, rect=rect, structural=structural)


@dataclass(slots=True)
class InsertRows:
    """Insert `count` blank rows at `index`."""

    sheet_index: int
    index: int
    count: int = 1

    def do(self, doc: Document) -> CommandResult:
        doc.sheets[self.sheet_index].insert_rows(self.index, self.count)
        return CommandResult(sheet_index=self.sheet_index, structural=True)

    def undo(self, doc: Document) -> CommandResult:
        doc.sheets[self.sheet_index].delete_rows(self.index, self.count)
        return CommandResult(sheet_index=self.sheet_index, structural=True)


@dataclass(slots=True)
class DeleteRows:
    """Delete `count` rows at `index`, preserving deleted cells for undo."""

    sheet_index: int
    index: int
    count: int = 1
    _snapshot: list[tuple[int, int, Cell]] = field(default_factory=list, init=False, repr=False)

    def do(self, doc: Document) -> CommandResult:
        sheet = doc.sheets[self.sheet_index]
        self._snapshot = sheet.delete_rows(self.index, self.count)
        return CommandResult(sheet_index=self.sheet_index, structural=True)

    def undo(self, doc: Document) -> CommandResult:
        sheet = doc.sheets[self.sheet_index]
        sheet.insert_rows(self.index, self.count)
        if self._snapshot:
            sheet.apply_bulk(self._snapshot)
        return CommandResult(sheet_index=self.sheet_index, structural=True)


@dataclass(slots=True)
class InsertColumns:
    """Insert `count` blank columns at `index`."""

    sheet_index: int
    index: int
    count: int = 1

    def do(self, doc: Document) -> CommandResult:
        doc.sheets[self.sheet_index].insert_cols(self.index, self.count)
        return CommandResult(sheet_index=self.sheet_index, structural=True)

    def undo(self, doc: Document) -> CommandResult:
        doc.sheets[self.sheet_index].delete_cols(self.index, self.count)
        return CommandResult(sheet_index=self.sheet_index, structural=True)


@dataclass(slots=True)
class DeleteColumns:
    """Delete `count` columns at `index`, preserving deleted cells for undo."""

    sheet_index: int
    index: int
    count: int = 1
    _snapshot: list[tuple[int, int, Cell]] = field(default_factory=list, init=False, repr=False)

    def do(self, doc: Document) -> CommandResult:
        sheet = doc.sheets[self.sheet_index]
        self._snapshot = sheet.delete_cols(self.index, self.count)
        return CommandResult(sheet_index=self.sheet_index, structural=True)

    def undo(self, doc: Document) -> CommandResult:
        sheet = doc.sheets[self.sheet_index]
        sheet.insert_cols(self.index, self.count)
        if self._snapshot:
            sheet.apply_bulk(self._snapshot)
        return CommandResult(sheet_index=self.sheet_index, structural=True)


@dataclass(slots=True)
class ClearRange:
    """Clear cell contents and/or formatting inside a rectangular range."""

    sheet_index: int
    rect: Rect
    clear_values: bool = True
    clear_formats: bool = False
    _before: list[tuple[int, int, Cell]] = field(default_factory=list, init=False, repr=False)

    def do(self, doc: Document) -> CommandResult:
        sheet = doc.sheets[self.sheet_index]
        norm = self.rect.normalized()
        if not self._before:
            self._before = []
            for r, c, cell in sheet.iter_populated():
                if norm.contains(r, c):
                    self._before.append((r, c, cell))
        edits: list[tuple[int, int, Cell]] = []
        for r, c, cell in self._before:
            if self.clear_values and self.clear_formats:
                new_cell = EMPTY_CELL
            elif self.clear_values:
                new_cell = EMPTY_CELL if cell.fmt.is_default() else Cell(raw="", fmt=cell.fmt)
            elif self.clear_formats:
                new_cell = cell_from_raw(cell.raw)
            else:
                new_cell = cell
            edits.append((r, c, new_cell))
        sheet.apply_bulk(edits)
        return CommandResult(sheet_index=self.sheet_index, rect=norm)

    def undo(self, doc: Document) -> CommandResult:
        sheet = doc.sheets[self.sheet_index]
        sheet.apply_bulk(self._before)
        return CommandResult(sheet_index=self.sheet_index, rect=self.rect.normalized())


@dataclass(slots=True)
class SetFormat:
    """Apply formatting attribute overrides across a rectangular range."""

    sheet_index: int
    rect: Rect
    changes: dict[str, object]
    _before: list[tuple[int, int, Cell]] = field(default_factory=list, init=False, repr=False)

    def do(self, doc: Document) -> CommandResult:
        sheet = doc.sheets[self.sheet_index]
        norm = self.rect.normalized()
        if not self._before:
            self._before = [(r, c, sheet.get(r, c)) for r, c in norm.iter_coords()]
        edits = [
            (r, c, Cell(raw=cell.raw, value=cell.value, error=cell.error, fmt=cell.fmt.merged(**self.changes)))
            for r, c, cell in self._before
        ]
        sheet.apply_bulk(edits)
        return CommandResult(sheet_index=self.sheet_index, rect=norm)

    def undo(self, doc: Document) -> CommandResult:
        sheet = doc.sheets[self.sheet_index]
        sheet.apply_bulk(self._before)
        return CommandResult(sheet_index=self.sheet_index, rect=self.rect.normalized())


def _detect_sort_start_row(sheet: Sheet, col: int, used_r: int, used_c: int) -> int:
    """Find the first data row below the table header so title/header rows never shift."""
    limit = min(used_r, 30)
    for r in range(limit):
        non_empty = sum(1 for c in range(used_c) if sheet.raw_at(r, c).strip())
        if non_empty >= 2 and sheet.raw_at(r, col).strip():
            # Treat this row as the header if the next row also has data
            if r + 1 < used_r and any(sheet.raw_at(r + 1, c).strip() for c in range(used_c)):
                return r + 1
            return r
    return 1


@dataclass(slots=True)
class SortRows:
    """Sort used data rows by a single column without shifting leading title/header rows."""

    sheet_index: int
    col: int
    ascending: bool = True
    start_row: int | None = None
    _resolved_start: int = field(default=1, init=False, repr=False)
    _before: list[tuple[int, int, Cell]] = field(default_factory=list, init=False, repr=False)

    def do(self, doc: Document) -> CommandResult:
        sheet = doc.sheets[self.sheet_index]
        used_r, used_c = sheet.used_bounds()
        start = (
            self.start_row
            if self.start_row is not None
            else _detect_sort_start_row(sheet, self.col, used_r, used_c)
        )
        self._resolved_start = start
        if used_r <= start:
            return CommandResult(sheet_index=self.sheet_index)

        if not self._before:
            self._before = [
                (r, c, sheet.get(r, c))
                for r in range(start, used_r)
                for c in range(used_c)
            ]

        rows_data: list[tuple[tuple[int, float, str], list[Cell]]] = []
        for r in range(start, used_r):
            row_cells = [sheet.get(r, c) for c in range(used_c)]
            key_cell = row_cells[self.col] if self.col < len(row_cells) else EMPTY_CELL
            val = key_cell.value
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                sort_key = (0, float(val), "")
            elif key_cell.display_text:
                sort_key = (1, 0.0, key_cell.display_text.casefold())
            else:
                sort_key = (2, 0.0, "")
            rows_data.append((sort_key, row_cells))

        non_empty = [item for item in rows_data if item[0][0] != 2]
        empty = [item for item in rows_data if item[0][0] == 2]
        non_empty.sort(key=lambda item: item[0], reverse=not self.ascending)
        ordered = non_empty + empty

        edits: list[tuple[int, int, Cell]] = []
        for offset, (_, row_cells) in enumerate(ordered):
            target_r = start + offset
            for c, cell in enumerate(row_cells):
                edits.append((target_r, c, cell))
        rect = sheet.apply_bulk(edits)
        return CommandResult(sheet_index=self.sheet_index, rect=rect)

    def undo(self, doc: Document) -> CommandResult:
        if not self._before:
            return CommandResult(sheet_index=self.sheet_index)
        rect = doc.sheets[self.sheet_index].apply_bulk(self._before)
        return CommandResult(sheet_index=self.sheet_index, rect=rect)


@dataclass(slots=True)
class AddSheet:
    """Append a new sheet to the document."""

    name: str
    index: int | None = None
    _inserted_index: int = field(default=0, init=False, repr=False)
    _prev_active: int = field(default=0, init=False, repr=False)

    def do(self, doc: Document) -> CommandResult:
        self._prev_active = doc.active_index
        sheet = Sheet(name=doc.unique_sheet_name(self.name))
        idx = len(doc.sheets) if self.index is None else max(0, min(len(doc.sheets), self.index))
        doc.sheets.insert(idx, sheet)
        self._inserted_index = idx
        doc.active_index = idx
        return CommandResult(sheet_index=idx, sheet_list_changed=True)

    def undo(self, doc: Document) -> CommandResult:
        doc.sheets.pop(self._inserted_index)
        doc.active_index = max(0, min(len(doc.sheets) - 1, self._prev_active))
        return CommandResult(sheet_index=doc.active_index, sheet_list_changed=True)


@dataclass(slots=True)
class DeleteSheet:
    """Remove a sheet by index (document always retains at least one sheet)."""

    index: int
    _removed: Sheet | None = field(default=None, init=False, repr=False)
    _prev_active: int = field(default=0, init=False, repr=False)

    def do(self, doc: Document) -> CommandResult:
        if len(doc.sheets) <= 1:
            return CommandResult(sheet_index=doc.active_index)
        self._prev_active = doc.active_index
        self._removed = doc.sheets.pop(self.index)
        doc.active_index = max(0, min(len(doc.sheets) - 1, self.index))
        return CommandResult(sheet_index=doc.active_index, sheet_list_changed=True)

    def undo(self, doc: Document) -> CommandResult:
        if self._removed is not None:
            doc.sheets.insert(self.index, self._removed)
            doc.active_index = self._prev_active
        return CommandResult(sheet_index=doc.active_index, sheet_list_changed=True)


@dataclass(slots=True)
class RenameSheet:
    """Rename a sheet."""

    index: int
    new_name: str
    _old_name: str = field(default="", init=False, repr=False)

    def do(self, doc: Document) -> CommandResult:
        sheet = doc.sheets[self.index]
        if not self._old_name:
            self._old_name = sheet.name
        sheet.name = self.new_name.strip() or sheet.name
        return CommandResult(sheet_index=self.index, sheet_list_changed=True)

    def undo(self, doc: Document) -> CommandResult:
        doc.sheets[self.index].name = self._old_name
        return CommandResult(sheet_index=self.index, sheet_list_changed=True)


@dataclass(slots=True)
class DuplicateSheet:
    """Duplicate an existing sheet immediately after the source sheet."""

    index: int
    _inserted_index: int = field(default=0, init=False, repr=False)
    _prev_active: int = field(default=0, init=False, repr=False)

    def do(self, doc: Document) -> CommandResult:
        self._prev_active = doc.active_index
        src = doc.sheets[self.index]
        copy = src.clone(doc.unique_sheet_name(f"{src.name} (2)"))
        self._inserted_index = self.index + 1
        doc.sheets.insert(self._inserted_index, copy)
        doc.active_index = self._inserted_index
        return CommandResult(sheet_index=self._inserted_index, sheet_list_changed=True)

    def undo(self, doc: Document) -> CommandResult:
        doc.sheets.pop(self._inserted_index)
        doc.active_index = self._prev_active
        return CommandResult(sheet_index=doc.active_index, sheet_list_changed=True)


@dataclass(slots=True)
class ReorderSheet:
    """Move a sheet from `from_index` to `to_index`."""

    from_index: int
    to_index: int

    def do(self, doc: Document) -> CommandResult:
        sheet = doc.sheets.pop(self.from_index)
        doc.sheets.insert(self.to_index, sheet)
        doc.active_index = self.to_index
        return CommandResult(sheet_index=self.to_index, sheet_list_changed=True)

    def undo(self, doc: Document) -> CommandResult:
        sheet = doc.sheets.pop(self.to_index)
        doc.sheets.insert(self.from_index, sheet)
        doc.active_index = self.from_index
        return CommandResult(sheet_index=self.from_index, sheet_list_changed=True)
