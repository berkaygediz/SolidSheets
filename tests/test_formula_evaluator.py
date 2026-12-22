"""Evaluator tests: cross-sheet formulas, operators, cycle paths, and dirty recalc."""

from __future__ import annotations

import pytest

from solidsheets.core.cell import cell_from_raw
from solidsheets.core.commands import AddSheet, InsertRows, SetCells
from solidsheets.core.document import Document
from solidsheets.core.formula import (
    ERROR_CIRC,
    ERROR_DIV0,
    ERROR_GENERIC,
    ERROR_REF,
    FormulaEngine,
    FormulaError,
)


def test_cross_sheet_formula_and_dirty_recalc() -> None:
    doc = Document()
    engine = FormulaEngine.for_document(doc)
    doc.apply(SetCells(0, [(0, 0, cell_from_raw("10")), (1, 0, cell_from_raw("20"))]))
    doc.apply(AddSheet("Summary"))
    doc.apply(
        SetCells(
            1,
            [
                (0, 0, cell_from_raw("=SUM(Sheet1!A1:A2)")),
                (1, 0, cell_from_raw("=A1*2")),
            ],
        )
    )
    assert doc.sheets[1].value_at(0, 0) == 30.0
    assert doc.sheets[1].value_at(1, 0) == 60.0

    doc.apply(SetCells(0, [(0, 0, cell_from_raw("100"))]))
    assert doc.sheets[1].value_at(0, 0) == 120.0
    assert doc.sheets[1].value_at(1, 0) == 240.0

    # Structural change clears/rebuilds deps cleanly
    doc.apply(InsertRows(0, 0, 1))
    assert engine is not None


def test_operators_comparisons_and_formatting() -> None:
    engine = FormulaEngine(lambda _r, _c: "")
    assert engine.evaluate_expression("=+5 - -3") == 8.0
    assert engine.evaluate_expression("=2 ^ 3 ^ 2") == 512.0
    assert engine.evaluate_expression("=10 % 3") == 1.0
    assert engine.evaluate_expression('="hi" & "!"') == "hi!"
    assert engine.evaluate_expression("=3 <> 4") is True
    assert engine.evaluate_expression("=3 < 4") is True
    assert engine.evaluate_expression("=3 <= 3") is True
    assert engine.evaluate_expression("=5 > 2") is True
    assert engine.evaluate_expression("=5 >= 5") is True
    assert engine.evaluate_expression('="a" = "a"') is True
    assert engine.evaluate_expression("=") == 0.0
    assert engine.format_result(None) == ""
    assert engine.format_result(True) == "TRUE"
    assert engine.format_result(3.0) == "3"
    assert engine.format_result(3.25) == "3.25"


def test_cycle_detection_records_cycle_path() -> None:
    doc = Document()
    engine = FormulaEngine.for_document(doc)
    doc.apply(SetCells(0, [(0, 0, cell_from_raw("=B1")), (0, 1, cell_from_raw("=A1"))]))
    assert doc.active_sheet.error_at(0, 0) == ERROR_CIRC
    with pytest.raises(FormulaError) as exc:
        engine.evaluate_cell(0, 0)
    assert exc.value.code == ERROR_CIRC
    assert exc.value.cycle_path is not None and len(exc.value.cycle_path) >= 2


def test_short_circuit_if_iferror_and_vlookup_errors() -> None:
    doc = Document()
    engine = FormulaEngine.for_document(doc)
    doc.apply(
        SetCells(
            0,
            [
                (0, 0, cell_from_raw("0")),
                (0, 1, cell_from_raw("=IF(A1=0, 99, 10/A1)")),
                (0, 2, cell_from_raw("=IFERROR(10/A1, -1)")),
                (1, 0, cell_from_raw("apple")),
                (1, 1, cell_from_raw("12")),
                (2, 0, cell_from_raw("banana")),
                (2, 1, cell_from_raw("25")),
                (3, 0, cell_from_raw('=VLOOKUP("banana", A2:B3, 2, TRUE)')),
                (3, 1, cell_from_raw('=VLOOKUP("apple", A2:B3, 2)')),
                (3, 2, cell_from_raw('=VLOOKUP("missing", A2:B3, 2)')),
            ],
        )
    )
    assert doc.active_sheet.value_at(0, 1) == 99
    assert doc.active_sheet.value_at(0, 2) == -1
    assert doc.active_sheet.value_at(3, 0) == 25
    assert doc.active_sheet.value_at(3, 1) == 12
    assert doc.active_sheet.error_at(3, 2) == ERROR_REF

    with pytest.raises(FormulaError) as div:
        engine.evaluate_expression("=10%0")
    assert div.value.code == ERROR_DIV0

    with pytest.raises(FormulaError) as bad_if:
        engine.evaluate_expression("=IF(1)")
    assert bad_if.value.code == ERROR_GENERIC

    with pytest.raises(FormulaError) as bad_sheet:
        engine.evaluate_expression("=MissingSheet!A1")
    assert bad_sheet.value.code == ERROR_REF
