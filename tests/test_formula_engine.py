"""Formula engine regression tests."""

from __future__ import annotations

import pytest

from solidsheets.core.formula import FormulaEngine, FormulaError


def make_engine(cells: dict[tuple[int, int], str]) -> FormulaEngine:
    return FormulaEngine(lambda row, col: cells.get((row, col), ""))


def test_basic_arithmetic_and_ranges() -> None:
    cells = {
        (0, 0): "10",
        (1, 0): "20",
        (2, 0): "=A1+A2",
        (0, 1): "=SUM(A1:A3)",
        (1, 1): '=IF(B1>=60, "PASS", "FAIL")',
    }
    engine = make_engine(cells)
    assert engine.evaluate_cell(2, 0) == 30
    assert engine.evaluate_cell(0, 1) == 60
    assert engine.evaluate_cell(1, 1) == "PASS"
    assert engine.evaluate_expression("=AVERAGE(A1:A3)") == 20.0


def test_legacy_commands() -> None:
    engine = make_engine({})
    assert engine.evaluate_legacy_command("sum", [1, 2, 3, 4]) == 10
    assert engine.evaluate_legacy_command("median", [10, 2, 6]) == 6
    assert engine.evaluate_legacy_command("avg", [2, 4]) == 3.0


def test_error_codes() -> None:
    cells = {(2, 1): "=1/0", (3, 0): "=A4+1"}
    engine = make_engine(cells)
    with pytest.raises(FormulaError) as div:
        engine.evaluate_cell(2, 1)
    assert div.value.code == "#DIV/0!"

    with pytest.raises(FormulaError) as circ:
        engine.evaluate_cell(3, 0)
    assert circ.value.code == "#CIRC!"


def test_text_functions() -> None:
    engine = make_engine({})
    assert engine.evaluate_expression('=UPPER("abc")') == "ABC"
    assert engine.evaluate_expression('=LEN("hello")') == 5
    assert engine.evaluate_expression('=CONCAT("a", "b", "c")') == "abc"


def test_absolute_reference() -> None:
    cells = {(0, 0): "5", (1, 0): "=$A$1*2"}
    engine = make_engine(cells)
    assert engine.evaluate_cell(1, 0) == 10
