"""Unit tests for Cell, scalar coercion, and formatting."""

from __future__ import annotations

from solidsheets.core.cell import EMPTY_CELL, Cell, cell_from_raw, coerce_scalar
from solidsheets.core.formatting import DEFAULT_FORMAT, CellFormat, format_value, resolve_alignment


def test_coerce_scalar_variants() -> None:
    assert coerce_scalar("") is None
    assert coerce_scalar("   ") == "   "
    assert coerce_scalar("42") == 42
    assert coerce_scalar("-7") == -7
    assert coerce_scalar("3.5") == 3.5
    assert coerce_scalar("00123") == "00123"
    assert coerce_scalar("-007") == "-007"
    assert coerce_scalar("0") == 0
    assert coerce_scalar("hello") == "hello"
    assert coerce_scalar("=A1+1") == "=A1+1"


def test_empty_cell_singleton() -> None:
    c = cell_from_raw("")
    assert c is EMPTY_CELL
    assert c.is_empty
    assert not c.is_formula
    assert c.display_text == ""


def test_formula_cell_flag() -> None:
    c = cell_from_raw("=SUM(A1:A3)")
    assert c.is_formula
    assert not c.is_empty


def test_number_formats() -> None:
    assert format_value(1234.567, CellFormat(number_format="integer")) == "1,235"
    assert format_value(1234.5, CellFormat(number_format="decimal2")) == "1,234.50"
    assert format_value(0.256, CellFormat(number_format="percent")) == "25.6%"
    assert format_value(99.5, CellFormat(number_format="currency")) == "$99.50"
    assert format_value(-12.3, CellFormat(number_format="currency")) == "-$12.30"
    assert format_value(45657, CellFormat(number_format="date")) == "2024-12-31"
    assert format_value(True) == "TRUE"
    assert format_value(False) == "FALSE"
    assert format_value("text", CellFormat(number_format="decimal2")) == "text"


def test_alignment_resolution() -> None:
    assert resolve_alignment(42, DEFAULT_FORMAT) == "right"
    assert resolve_alignment("abc", DEFAULT_FORMAT) == "left"
    assert resolve_alignment(True, DEFAULT_FORMAT) == "center"
    assert resolve_alignment(42, CellFormat(align="left")) == "left"
    assert Cell(raw="10", value=10, error="#DIV/0!").display_text == "#DIV/0!"
