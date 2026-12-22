"""Unit tests for sparse Sheet storage and Selection helpers."""

from __future__ import annotations

import gc

import pytest

from solidsheets.core.cell import EMPTY_CELL, Cell, cell_from_raw
from solidsheets.core.formatting import CellFormat
from solidsheets.core.selection import (
    Rect,
    cell_to_a1,
    col_to_letters,
    letters_to_col,
    parse_a1,
)
from solidsheets.core.sheet import Sheet


def test_selection_a1_round_trip() -> None:
    assert col_to_letters(0) == "A"
    assert col_to_letters(25) == "Z"
    assert col_to_letters(26) == "AA"
    assert letters_to_col("AA") == 26
    assert cell_to_a1(0, 0) == "A1"
    assert cell_to_a1(2, 3, abs_row=True, abs_col=True) == "$D$3"
    assert parse_a1("$AB$12") == (11, 27)
    assert parse_a1("invalid") is None


def test_rect_normalization_and_iteration() -> None:
    rect = Rect(3, 4, 1, 2).normalized()
    assert rect == Rect(1, 2, 3, 4)
    assert rect.row_count == 3
    assert rect.col_count == 3
    assert rect.cell_count == 9
    assert rect.to_a1() == "C2:E4"
    assert Rect(0, 0, 0, 0).to_a1() == "A1"
    assert rect.contains(2, 3)
    assert not rect.contains(0, 0)
    assert len(list(rect.iter_coords())) == 9


def test_sparse_sheet_does_not_store_empty_cells() -> None:
    sheet = Sheet()
    assert sheet.populated_count() == 0
    assert sheet.get(5, 5) is EMPTY_CELL
    sheet.set(2, 3, cell_from_raw("42"))
    assert sheet.populated_count() == 1
    assert sheet.value_at(2, 3) == 42
    sheet.set(2, 3, EMPTY_CELL)
    assert sheet.populated_count() == 0


def test_sheet_grows_bounds_and_bulk_edit() -> None:
    sheet = Sheet(row_count=5, col_count=5)
    rect = sheet.apply_bulk([(10, 12, cell_from_raw("hi")), (1, 1, cell_from_raw("10"))])
    assert rect == Rect(1, 1, 10, 12)
    assert sheet.row_count >= 11
    assert sheet.col_count >= 13
    assert sheet.used_bounds() == (11, 13)


def test_sheet_load_and_export_rows() -> None:
    sheet = Sheet()
    sheet.load_rows([["H1", "H2"], ["10", "20.5"], ["", "abc"]])
    assert sheet.value_at(1, 0) == 10
    assert sheet.value_at(1, 1) == 20.5
    assert sheet.display_at(2, 1) == "abc"
    assert sheet.to_rows() == [["H1", "H2"], ["10", "20.5"], ["", "abc"]]


def test_sheet_row_col_shift_preserves_formatting() -> None:
    sheet = Sheet()
    fmt = CellFormat(bold=True)
    sheet.set(1, 1, Cell(raw="keep", value="keep", fmt=fmt))
    sheet.insert_rows(1, 2)
    assert sheet.raw_at(3, 1) == "keep"
    assert sheet.format_at(3, 1).bold is True
    deleted = sheet.delete_rows(3, 1)
    assert len(deleted) == 1
    assert deleted[0][2].raw == "keep"


def test_negative_coordinates_rejected() -> None:
    sheet = Sheet()
    with pytest.raises(ValueError):
        sheet.set(-1, 0, cell_from_raw("x"))


def test_load_rows_disables_gc_during_iteration_and_restores_it() -> None:
    sheet = Sheet()
    was_enabled = gc.isenabled()
    gc.enable()
    try:
        seen: list[bool] = []

        def rows():
            seen.append(gc.isenabled())
            yield ["1", "2"]
            seen.append(gc.isenabled())
            yield ["3"]

        sheet.load_rows(rows())
        assert seen == [False, False]
        assert gc.isenabled() is True

        def failing():
            yield ["x"]
            raise RuntimeError("boom")

        with pytest.raises(RuntimeError, match="boom"):
            sheet.load_rows(failing())
        assert gc.isenabled() is True
    finally:
        if not was_enabled:
            gc.disable()


def test_iter_rows_raw_matches_to_rows_rectangle() -> None:
    sheet = Sheet()
    sheet.load_rows([["a", "b"], ["", "c"]])
    sheet.set(4, 3, Cell(raw="", value=None, fmt=CellFormat(bold=True)))
    streamed = [list(row) for row in sheet.iter_rows_raw(trim_trailing=True)]
    assert streamed == sheet.to_rows(trim_trailing=True)


def test_iter_rows_raw_falls_back_for_non_ascending_raw_insertion_order() -> None:
    sheet = Sheet()
    sheet.load_rows([["", "b"]])
    sheet.set(0, 0, Cell(raw="a", value="a"))
    streamed = [list(row) for row in sheet.iter_rows_raw(trim_trailing=True)]
    assert streamed == [["a", "b"]]
    assert streamed == sheet.to_rows(trim_trailing=True)
