"""Tokenizer tests for the SolidSheets formula engine."""

from __future__ import annotations

import pytest

from solidsheets.core.formula.errors import ERROR_GENERIC, FormulaError
from solidsheets.core.formula.tokenizer import tokenize


def test_tokenize_numbers_strings_and_ops() -> None:
    tokens = tokenize('SUM(A1:B2) + 1.5e2 & "hi"')
    assert [(t.kind, t.value) for t in tokens] == [
        ("IDENT_OR_REF", "SUM"),
        ("OP", "("),
        ("IDENT_OR_REF", "A1"),
        ("OP", ":"),
        ("IDENT_OR_REF", "B2"),
        ("OP", ")"),
        ("OP", "+"),
        ("NUMBER", "1.5e2"),
        ("OP", "&"),
        ("STRING", "hi"),
    ]


def test_tokenize_quoted_sheet_name() -> None:
    tokens = tokenize("'Q1 ''26'!$B$3")
    assert tokens[0].kind == "QUOTED_SHEET"
    assert tokens[0].value == "Q1 '26"
    assert tokens[1].value == "!"
    assert tokens[2].value == "$B$3"


def test_tokenize_invalid_char_raises() -> None:
    with pytest.raises(FormulaError) as exc:
        tokenize("A1 @ B1")
    assert exc.value.code == ERROR_GENERIC
