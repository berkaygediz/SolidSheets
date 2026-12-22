"""AST parser tests for formulas, ranges, precedence, and cross-sheet refs."""

from __future__ import annotations

import pytest

from solidsheets.core.formula.errors import ERROR_GENERIC, ERROR_NAME, ERROR_REF, FormulaError
from solidsheets.core.formula.parser import (
    BinaryOpNode,
    CellRefNode,
    FuncCallNode,
    RangeRefNode,
    parse_formula,
)


def test_parse_precedence_power_before_mul() -> None:
    ast = parse_formula("2*3^2")
    assert isinstance(ast, BinaryOpNode)
    assert ast.op == "*"
    assert isinstance(ast.right, BinaryOpNode)
    assert ast.right.op == "^"


def test_parse_cross_sheet_range() -> None:
    ast = parse_formula("SUM(Sheet2!A1:B4)")
    assert isinstance(ast, FuncCallNode)
    assert isinstance(ast.args[0], RangeRefNode)
    assert ast.args[0] == RangeRefNode("Sheet2", 0, 0, 3, 1)


def test_parse_quoted_sheet_cell_ref() -> None:
    ast = parse_formula("'Sales Data'!C10")
    assert ast == CellRefNode("Sales Data", 9, 2)


def test_parse_errors() -> None:
    with pytest.raises(FormulaError) as name_err:
        parse_formula("UNKNOWN_IDENT")
    assert name_err.value.code == ERROR_NAME

    with pytest.raises(FormulaError) as ref_err:
        parse_formula("Sheet2!notaref")
    assert ref_err.value.code == ERROR_REF

    with pytest.raises(FormulaError) as syn_err:
        parse_formula("(1+2")
    assert syn_err.value.code == ERROR_GENERIC
