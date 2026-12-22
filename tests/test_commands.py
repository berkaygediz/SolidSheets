"""Do/undo round-trip tests for every Command class."""

from __future__ import annotations

from solidsheets.core.cell import cell_from_raw
from solidsheets.core.commands import (
    AddSheet,
    ClearRange,
    DeleteColumns,
    DeleteRows,
    DeleteSheet,
    DuplicateSheet,
    InsertColumns,
    InsertRows,
    RenameSheet,
    ReorderSheet,
    SetCells,
    SetFormat,
    SortRows,
)
from solidsheets.core.document import Document
from solidsheets.core.selection import Rect


def test_set_cells_paste_single_undo_step() -> None:
    doc = Document()
    edits = [(r, c, cell_from_raw(f"{r},{c}")) for r in range(100) for c in range(10)]
    doc.apply(SetCells(0, edits))
    assert len(doc.undo_stack) == 1
    assert doc.active_sheet.populated_count() == 1000
    doc.undo()
    assert doc.active_sheet.populated_count() == 0
    doc.redo()
    assert doc.active_sheet.populated_count() == 1000


def test_insert_and_delete_rows_round_trip() -> None:
    doc = Document()
    doc.apply(SetCells(0, [(0, 0, cell_from_raw("A")), (1, 0, cell_from_raw("B"))]))
    doc.apply(InsertRows(0, 1, 2))
    assert doc.active_sheet.raw_at(3, 0) == "B"
    doc.undo()
    assert doc.active_sheet.raw_at(1, 0) == "B"

    doc.apply(DeleteRows(0, 1, 1))
    assert doc.active_sheet.raw_at(1, 0) == ""
    doc.undo()
    assert doc.active_sheet.raw_at(1, 0) == "B"


def test_insert_and_delete_columns_round_trip() -> None:
    doc = Document()
    doc.apply(SetCells(0, [(0, 0, cell_from_raw("X")), (0, 1, cell_from_raw("Y"))]))
    doc.apply(InsertColumns(0, 1, 1))
    assert doc.active_sheet.raw_at(0, 2) == "Y"
    doc.undo()
    assert doc.active_sheet.raw_at(0, 1) == "Y"

    doc.apply(DeleteColumns(0, 1, 1))
    assert doc.active_sheet.raw_at(0, 1) == ""
    doc.undo()
    assert doc.active_sheet.raw_at(0, 1) == "Y"


def test_set_format_and_clear_range_round_trip() -> None:
    doc = Document()
    doc.apply(SetCells(0, [(0, 0, cell_from_raw("123"))]))
    doc.apply(SetFormat(0, Rect(0, 0, 0, 0), {"bold": True, "number_format": "currency"}))
    assert doc.active_sheet.format_at(0, 0).bold is True
    assert doc.active_sheet.display_at(0, 0) == "$123.00"

    doc.apply(ClearRange(0, Rect(0, 0, 0, 0), clear_values=True, clear_formats=True))
    assert doc.active_sheet.raw_at(0, 0) == ""
    assert doc.active_sheet.format_at(0, 0).bold is False

    doc.undo()
    assert doc.active_sheet.raw_at(0, 0) == "123"
    assert doc.active_sheet.format_at(0, 0).bold is True
    doc.undo()
    assert doc.active_sheet.format_at(0, 0).bold is False


def test_sort_rows_round_trip() -> None:
    doc = Document()
    doc.apply(
        SetCells(
            0,
            [
                (0, 0, cell_from_raw("Name")),
                (0, 1, cell_from_raw("Score")),
                (1, 0, cell_from_raw("Alice")),
                (1, 1, cell_from_raw("10")),
                (2, 0, cell_from_raw("Bob")),
                (2, 1, cell_from_raw("30")),
                (3, 0, cell_from_raw("Cara")),
                (3, 1, cell_from_raw("20")),
            ],
        )
    )
    doc.apply(SortRows(0, col=1, ascending=False, start_row=1))
    assert doc.active_sheet.raw_at(1, 0) == "Bob"
    assert doc.active_sheet.raw_at(2, 0) == "Cara"
    assert doc.active_sheet.raw_at(3, 0) == "Alice"
    doc.undo()
    assert doc.active_sheet.raw_at(1, 0) == "Alice"


def test_sheet_management_commands_round_trip() -> None:
    doc = Document()
    doc.apply(AddSheet("Budget"))
    assert [s.name for s in doc.sheets] == ["Sheet1", "Budget"]
    doc.apply(RenameSheet(1, "Q1"))
    assert doc.sheets[1].name == "Q1"
    doc.apply(DuplicateSheet(1))
    assert len(doc.sheets) == 3
    doc.apply(ReorderSheet(2, 0))
    assert doc.sheets[0].name == "Q1 (2)"
    doc.apply(DeleteSheet(0))
    assert len(doc.sheets) == 2

    # Undo all 5 commands cleanly back to 1 sheet
    for _ in range(5):
        doc.undo()
    assert [s.name for s in doc.sheets] == ["Sheet1"]
