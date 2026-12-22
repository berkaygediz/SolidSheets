"""Recursive-descent AST parser for SolidSheets formulas."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from solidsheets.core.formula.errors import ERROR_GENERIC, ERROR_NAME, ERROR_REF, FormulaError
from solidsheets.core.formula.tokenizer import Token, tokenize
from solidsheets.core.selection import letters_to_col, parse_a1

_SIMPLE_BINOP_RE = re.compile(
    r"^\s*([A-Za-z]{1,3})([1-9]\d*)\s*([+\-*/])\s*(?:(\d+(?:\.\d+)?)|([A-Za-z]{1,3})([1-9]\d*))\s*$"
)


@dataclass(frozen=True, slots=True)
class NumberNode:
    value: float | int


@dataclass(frozen=True, slots=True)
class StringNode:
    value: str


@dataclass(frozen=True, slots=True)
class BoolNode:
    value: bool


@dataclass(frozen=True, slots=True)
class CellRefNode:
    sheet: str | None
    row: int
    col: int


@dataclass(frozen=True, slots=True)
class RangeRefNode:
    sheet: str | None
    top: int
    left: int
    bottom: int
    right: int


@dataclass(frozen=True, slots=True)
class UnaryOpNode:
    op: str
    operand: ExprNode


@dataclass(frozen=True, slots=True)
class BinaryOpNode:
    op: str
    left: ExprNode
    right: ExprNode


@dataclass(frozen=True, slots=True)
class FuncCallNode:
    name: str
    args: tuple[ExprNode, ...]


ExprNode = (
    NumberNode
    | StringNode
    | BoolNode
    | CellRefNode
    | RangeRefNode
    | UnaryOpNode
    | BinaryOpNode
    | FuncCallNode
)


class _AstParser:
    def __init__(self, tokens: list[Token]) -> None:
        self._tokens = tokens
        self._idx = 0

    def at_end(self) -> bool:
        return self._idx >= len(self._tokens)

    def _peek(self, offset: int = 0) -> Token | None:
        pos = self._idx + offset
        return self._tokens[pos] if 0 <= pos < len(self._tokens) else None

    def _consume(self) -> Token:
        tok = self._tokens[self._idx]
        self._idx += 1
        return tok

    def _match_op(self, *ops: str) -> str | None:
        tok = self._peek()
        if tok and tok.kind == "OP" and tok.value in ops:
            self._idx += 1
            return tok.value
        return None

    def parse_comparison(self) -> ExprNode:
        left = self.parse_concat()
        while True:
            op = self._match_op("=", "==", "<>", "<=", ">=", "<", ">")
            if not op:
                break
            right = self.parse_concat()
            left = BinaryOpNode(op, left, right)
        return left

    def parse_concat(self) -> ExprNode:
        left = self.parse_additive()
        while self._match_op("&"):
            right = self.parse_additive()
            left = BinaryOpNode("&", left, right)
        return left

    def parse_additive(self) -> ExprNode:
        left = self.parse_multiplicative()
        while True:
            op = self._match_op("+", "-")
            if not op:
                break
            right = self.parse_multiplicative()
            left = BinaryOpNode(op, left, right)
        return left

    def parse_multiplicative(self) -> ExprNode:
        left = self.parse_power()
        while True:
            op = self._match_op("*", "/", "%")
            if not op:
                break
            right = self.parse_power()
            left = BinaryOpNode(op, left, right)
        return left

    def parse_power(self) -> ExprNode:
        left = self.parse_unary()
        if self._match_op("^"):
            right = self.parse_power()
            return BinaryOpNode("^", left, right)
        return left

    def parse_unary(self) -> ExprNode:
        if self._match_op("-"):
            return UnaryOpNode("-", self.parse_unary())
        if self._match_op("+"):
            return UnaryOpNode("+", self.parse_unary())
        return self.parse_primary()

    def _parse_ref_after_sheet(self, sheet_name: str) -> ExprNode:
        tok = self._peek()
        if tok is None or tok.kind != "IDENT_OR_REF":
            raise FormulaError(ERROR_REF)
        start_tok = self._consume()
        start = parse_a1(start_tok.value)
        if start is None:
            raise FormulaError(ERROR_REF)
        if self._match_op(":"):
            end_tok = self._peek()
            if end_tok is None or end_tok.kind != "IDENT_OR_REF":
                raise FormulaError(ERROR_REF)
            end = parse_a1(self._consume().value)
            if end is None:
                raise FormulaError(ERROR_REF)
            return RangeRefNode(
                sheet_name,
                min(start[0], end[0]),
                min(start[1], end[1]),
                max(start[0], end[0]),
                max(start[1], end[1]),
            )
        return CellRefNode(sheet_name, start[0], start[1])

    def parse_primary(self) -> ExprNode:
        tok = self._peek()
        if tok is None:
            raise FormulaError(ERROR_GENERIC)
        if tok.kind == "NUMBER":
            self._consume()
            if "." in tok.value or "e" in tok.value.lower():
                return NumberNode(float(tok.value))
            return NumberNode(int(tok.value))
        if tok.kind == "STRING":
            self._consume()
            return StringNode(tok.value)
        if tok.kind == "QUOTED_SHEET":
            sheet_name = self._consume().value
            if not self._match_op("!"):
                raise FormulaError(ERROR_GENERIC)
            return self._parse_ref_after_sheet(sheet_name)
        if tok.kind == "OP" and tok.value == "(":
            self._consume()
            node = self.parse_comparison()
            if not self._match_op(")"):
                raise FormulaError(ERROR_GENERIC)
            return node
        if tok.kind == "IDENT_OR_REF":
            ident = self._consume().value
            if self._match_op("!"):
                return self._parse_ref_after_sheet(ident)
            if self._match_op("("):
                args: list[ExprNode] = []
                if not (self._peek() and self._peek().kind == "OP" and self._peek().value == ")"):  # type: ignore[union-attr]
                    while True:
                        args.append(self.parse_comparison())
                        if not self._match_op(","):
                            break
                if not self._match_op(")"):
                    raise FormulaError(ERROR_GENERIC)
                return FuncCallNode(ident.upper(), tuple(args))

            low = ident.lower()
            if low == "true":
                return BoolNode(True)
            if low == "false":
                return BoolNode(False)
            if low == "pi":
                return FuncCallNode("PI", ())

            start = parse_a1(ident)
            if start is None:
                raise FormulaError(ERROR_NAME)
            if self._match_op(":"):
                end_tok = self._peek()
                if end_tok is None or end_tok.kind != "IDENT_OR_REF":
                    raise FormulaError(ERROR_REF)
                end = parse_a1(self._consume().value)
                if end is None:
                    raise FormulaError(ERROR_REF)
                return RangeRefNode(
                    None,
                    min(start[0], end[0]),
                    min(start[1], end[1]),
                    max(start[0], end[0]),
                    max(start[1], end[1]),
                )
            return CellRefNode(None, start[0], start[1])
        raise FormulaError(ERROR_GENERIC)


@lru_cache(maxsize=16384)
def parse_formula(expr_body: str) -> ExprNode:
    """Tokenize and parse a formula body (cached by exact text)."""
    m = _SIMPLE_BINOP_RE.match(expr_body)
    if m is not None:
        c1 = letters_to_col(m.group(1))
        r1 = int(m.group(2)) - 1
        op = m.group(3)
        if m.group(4) is not None:
            num_txt = m.group(4)
            rhs: ExprNode = NumberNode(float(num_txt) if "." in num_txt else int(num_txt))
        else:
            rhs = CellRefNode(None, int(m.group(6)) - 1, letters_to_col(m.group(5)))
        return BinaryOpNode(op, CellRefNode(None, r1, c1), rhs)
    tokens = tokenize(expr_body)
    parser = _AstParser(tokens)
    node = parser.parse_comparison()
    if not parser.at_end():
        raise FormulaError(ERROR_GENERIC)
    return node


def clear_formula_cache() -> None:
    """Clear the memoized formula AST cache."""
    parse_formula.cache_clear()


def formula_cache_stats() -> tuple[int, int, int, int]:
    """Return `(hits, misses, maxsize, currsize)` for the formula AST cache."""
    info = parse_formula.cache_info()
    return info.hits, info.misses, info.maxsize or 0, info.currsize
