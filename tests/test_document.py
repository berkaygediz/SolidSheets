"""Unit tests for multi-sheet Document and undo cap."""

from __future__ import annotations

from solidsheets.core.cell import cell_from_raw
from solidsheets.core.commands import SetCells
from solidsheets.core.document import MAX_UNDO_STEPS, Document


def test_document_initial_state() -> None:
    doc = Document()
    assert len(doc.sheets) == 1
    assert doc.active_sheet.name == "Sheet1"
    assert not doc.dirty
    assert not doc.can_undo
    assert not doc.can_redo


def test_document_undo_redo_cap() -> None:
    doc = Document()
    for i in range(MAX_UNDO_STEPS + 15):
        doc.apply(SetCells(0, [(0, 0, cell_from_raw(str(i)))]))
    assert len(doc.undo_stack) == MAX_UNDO_STEPS
    assert doc.active_sheet.raw_at(0, 0) == str(MAX_UNDO_STEPS + 14)

    doc.undo()
    assert doc.active_sheet.raw_at(0, 0) == str(MAX_UNDO_STEPS + 13)
    assert doc.can_redo
    doc.redo()
    assert doc.active_sheet.raw_at(0, 0) == str(MAX_UNDO_STEPS + 14)


def test_document_recent_files_dedup_and_cap() -> None:
    doc = Document()
    for i in range(15):
        doc.record_recent(f"/tmp/file_{i}.csv")
    doc.record_recent("/tmp/file_5.csv")
    assert doc.recent_files[0] == "/tmp/file_5.csv"
    assert len(doc.recent_files) == 10


def test_document_unique_sheet_names() -> None:
    doc = Document()
    assert doc.unique_sheet_name("Sheet1") == "Sheet1 (2)"
    assert doc.sheet_by_name("sheet1") is doc.active_sheet
    assert doc.sheet_by_name("missing") is None
