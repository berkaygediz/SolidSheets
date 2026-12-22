"""Function registry, coercion, and arity check tests."""

from __future__ import annotations

import math

import pytest

from solidsheets.core.formula.errors import ERROR_DIV0, ERROR_GENERIC, ERROR_NAME, FormulaError
from solidsheets.core.formula.functions import (
    call_function,
    numeric_items,
    to_bool,
    to_number,
)


def test_math_and_text_registry() -> None:
    assert call_function("ABS", 1, [-7]) == 7.0
    assert call_function("SQRT", 1, [16]) == 4.0
    assert call_function("ROUND", 2, [3.14159, 2]) == 3.14
    assert call_function("FLOOR", 1, [3.9]) == 3
    assert call_function("CEIL", 1, [3.1]) == 4
    assert call_function("MOD", 2, [10, 3]) == 1.0
    assert call_function("POW", 2, [2, 5]) == 32.0
    assert call_function("LOWER", 1, ["HeLLo"]) == "hello"
    assert call_function("TRIM", 1, ["  a   b  "]) == "a b"
    assert call_function("LEFT", 2, ["SolidSheets", 5]) == "Solid"
    assert call_function("RIGHT", 2, ["SolidSheets", 6]) == "Sheets"
    assert call_function("PI", 0, []) == pytest.approx(math.pi)


def test_aggregation_and_logic_functions() -> None:
    assert call_function("SUM", 1, [1, 2, 3]) == 6.0
    assert call_function("AVERAGE", 1, [2, 4, 6]) == 4.0
    assert call_function("COUNT", 1, [1, "x", 2, True]) == 2
    assert call_function("COUNTA", 1, [1, "x", "", None]) == 2
    assert call_function("MIN", 1, [5, 2, 9]) == 2.0
    assert call_function("MAX", 1, [5, 2, 9]) == 9.0
    assert call_function("MEDIAN", 1, [10, 2, 6]) == 6.0
    assert call_function("STDEV", 1, [2, 4, 4, 4, 5, 5, 7, 9]) == pytest.approx(2.1380899, rel=1e-4)
    assert call_function("PRODUCT", 1, [2, 3, 4]) == 24.0
    assert call_function("AND", 2, [True, 1]) is True
    assert call_function("OR", 2, [False, 1]) is True
    assert call_function("NOT", 1, [False]) is True


def test_coercion_helpers_and_error_cases() -> None:
    assert to_number(True) == 1.0
    assert to_number(False) == 0.0
    assert to_number(None) == 0.0
    assert to_number("") == 0.0
    assert to_number(" 4.5 ") == 4.5
    assert to_bool(None) is False
    assert to_bool("no") is False
    assert to_bool("yes") is True
    assert numeric_items([1, "2.5", "bad", "", None, False]) == [1.0, 2.5]

    with pytest.raises(FormulaError) as prop:
        to_number("#DIV/0!")
    assert prop.value.code == ERROR_DIV0

    with pytest.raises(FormulaError):
        numeric_items(["#REF!"])


def test_unknown_function_and_arity_errors() -> None:
    with pytest.raises(FormulaError) as name_err:
        call_function("NO_SUCH_FN", 1, [1])
    assert name_err.value.code == ERROR_NAME

    for fn_name, count, args in (
        ("ABS", 2, [1, 2]),
        ("SQRT", 1, [-1]),
        ("MIN", 1, ["text"]),
        ("MAX", 1, ["text"]),
        ("MEDIAN", 1, ["text"]),
        ("PRODUCT", 1, ["text"]),
        ("LEFT", 2, ["abc", -1]),
        ("RIGHT", 2, ["abc", -1]),
    ):
        with pytest.raises(FormulaError) as err:
            call_function(fn_name, count, args)
        assert err.value.code == ERROR_GENERIC

    for fn_name, args in (
        ("MOD", [5, 0]),
        ("AVERAGE", ["text"]),
        ("STDEV", [1]),
    ):
        with pytest.raises(FormulaError) as div_err:
            call_function(fn_name, 1 if fn_name != "MOD" else 2, args)
        assert div_err.value.code == ERROR_DIV0
