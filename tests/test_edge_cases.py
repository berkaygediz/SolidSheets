"""Additional edge-case tests covering formatting, selection, crypto, sheet, and IO paths."""

from __future__ import annotations

from pathlib import Path

import pytest

from solidsheets.core.cell import EMPTY_CELL, Cell, cell_from_raw, coerce_scalar
from solidsheets.core.commands import ClearRange, SetCells, SetFormat
from solidsheets.core.crypto import MAGIC_V2, CryptoEngine, CryptoError
from solidsheets.core.document import Document
from solidsheets.core.formatting import CellFormat, format_value, resolve_alignment
from solidsheets.core.formula import FormulaEngine
from solidsheets.core.selection import Rect, col_to_letters, letters_to_col
from solidsheets.core.sheet import Sheet
from solidsheets.io.csv_io import CsvOptions, detect_csv_options, write_csv
from solidsheets.io.dispatch import read_document, write_document


def test_selection_invalid_inputs() -> None:
    with pytest.raises(ValueError):
        col_to_letters(-1)
    with pytest.raises(ValueError):
        letters_to_col("123")
    with pytest.raises(ValueError):
        letters_to_col("")


def test_cell_format_edge_cases() -> None:
    assert format_value(None) == ""
    assert format_value("2026-12-14", CellFormat(number_format="date")) == "2026-12-14"
    assert format_value(999_999, CellFormat(number_format="date")) == "999999"
    assert format_value(12.0, CellFormat(number_format="general")) == "12"
    assert format_value(12.345, CellFormat(number_format="general")) == "12.345"
    assert resolve_alignment("hi", CellFormat(align="center")) == "center"
    assert coerce_scalar("1e3") == 1000.0
    assert Cell(raw="=1+1").is_formula is True


def test_sheet_clear_and_bounds_edges() -> None:
    sheet = Sheet()
    assert sheet.get(-1, 0) is EMPTY_CELL
    assert sheet.raw_at(-1, 0) == ""
    assert sheet.value_at(-1, 0) is None
    assert sheet.error_at(-1, 0) is None
    assert sheet.display_at(-1, 0) == ""
    assert sheet.used_bounds() == (0, 0)
    assert sheet.to_rows() == []

    sheet.set(0, 0, cell_from_raw("=1"))
    sheet.set_eval_result(0, 0, None, "#ERROR!")
    assert sheet.display_at(0, 0) == "#ERROR!"
    cloned = sheet.clone("Copy")
    assert cloned.name == "Copy"
    assert cloned.error_at(0, 0) == "#ERROR!"


def test_crypto_edge_failures() -> None:
    eng = CryptoEngine("k")
    with pytest.raises(CryptoError):
        eng.b64_decrypt(MAGIC_V2 + "!!!not_base64!!!")
    with pytest.raises(CryptoError):
        eng.b64_decrypt(MAGIC_V2 + "AAAA")
    with pytest.raises(CryptoError):
        eng.b64_decrypt_legacy("!!!bad!!!")


def test_document_and_commands_edges() -> None:
    doc = Document()
    FormulaEngine.for_document(doc)
    assert doc.undo() is None
    assert doc.redo() is None
    doc.apply(SetCells(0, [(0, 0, cell_from_raw("x"))]))
    doc.apply(SetFormat(0, Rect(0, 0, 0, 0), {"bold": True}))
    doc.apply(ClearRange(0, Rect(0, 0, 0, 0), clear_values=False, clear_formats=True))
    assert doc.active_sheet.raw_at(0, 0) == "x"
    assert doc.active_sheet.format_at(0, 0).bold is False
    doc.clear_history()
    assert not doc.can_undo and not doc.can_redo


@pytest.mark.parametrize(
    "delim,raw_delim",
    [(",", ","), (";", ";"), ("\t", "\t"), ("|", "|")],
)
def test_csv_delimiter_detection(tmp_path: Path, delim: str, raw_delim: str) -> None:
    p = tmp_path / "d.csv"
    p.write_text(f"A{raw_delim}B\n1{raw_delim}2\n", encoding="utf-8")
    assert detect_csv_options(str(p)).delimiter == delim


@pytest.mark.parametrize("ext", [".csv", ".ssfs", ".ssfs64", ".xlsx"])
def test_dispatch_all_writable_formats(tmp_path: Path, ext: str) -> None:
    doc = Document()
    doc.apply(SetCells(0, [(0, 0, cell_from_raw("H")), (1, 0, cell_from_raw("42"))]))
    target = tmp_path / f"book{ext}"
    write_document(str(target), doc)
    loaded = read_document(str(target), csv_options=CsvOptions())
    assert loaded.active_sheet.raw_at(0, 0) == "H"
    assert loaded.active_sheet.raw_at(1, 0) == "42"
    write_csv(str(tmp_path / "copy.csv"), loaded)


def test_reverse_5000_formula_chain_no_recursion_error() -> None:
    doc = Document()
    engine = FormulaEngine.for_document(doc)
    edits = [(r, 0, cell_from_raw(f"=A{r + 2}+1")) for r in range(4999)]
    edits.append((4999, 0, cell_from_raw("1")))
    doc.sheets[0].apply_bulk(edits)
    engine.recalculate_document()
    assert doc.active_sheet.value_at(0, 0) == 5000.0


@pytest.mark.parametrize(
    "expr,expected",
    [
        ("=SUM(1,2,3)", 6.0),
        ("=AVG(10,20)", 15.0),
        ("=MIN(5,1,9)", 1.0),
        ("=MAX(5,1,9)", 9.0),
        ("=COUNT(1,2,\"x\")", 2),
        ("=COUNTA(1,2,\"x\")", 3),
        ("=MEDIAN(3,1,2)", 2.0),
        ("=PRODUCT(2,3,4)", 24.0),
        ("=ROUND(3.456,1)", 3.5),
        ("=IF(1<2, \"ok\", \"no\")", "ok"),
    ],
)
def test_formula_smoke_matrix(expr: str, expected: object) -> None:
    engine = FormulaEngine(lambda _r, _c: "")
    assert engine.evaluate_expression(expr) == expected
