"""Lexical tokenizer for SolidSheets spreadsheet formulas."""

from __future__ import annotations

import re
from dataclasses import dataclass

from solidsheets.core.formula.errors import ERROR_GENERIC, FormulaError

_TOKEN_SPEC = (
    ("NUMBER", r"(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?"),
    ("STRING", r'"(?:[^"\\]|\\.)*"'),
    ("QUOTED_SHEET", r"'(?:[^']|'')*'"),
    ("IDENT_OR_REF", r"\$?[A-Za-z_][A-Za-z0-9_$.]*"),
    ("OP", r"<>|<=|>=|==|[+\-*/^%<>=,:()!&]"),
    ("WS", r"\s+"),
)
_TOKEN_RE = re.compile("|".join(f"(?P<{name}>{pat})" for name, pat in _TOKEN_SPEC))


@dataclass(frozen=True, slots=True)
class Token:
    """Single lexical token produced by `tokenize`."""

    kind: str
    value: str


def tokenize(expr: str) -> list[Token]:
    """Tokenize a formula body (without leading `=`) into a list of `Token`s."""
    tokens: list[Token] = []
    pos = 0
    for match in _TOKEN_RE.finditer(expr):
        if match.start() != pos:
            raise FormulaError(ERROR_GENERIC)
        pos = match.end()
        kind = match.lastgroup or ""
        if kind == "WS":
            continue
        text = match.group()
        if kind == "STRING":
            text = text[1:-1].replace('\\"', '"').replace("\\\\", "\\")
        elif kind == "QUOTED_SHEET":
            text = text[1:-1].replace("''", "'")
        tokens.append(Token(kind, text))
    if pos != len(expr):
        raise FormulaError(ERROR_GENERIC)
    return tokens
