"""Iterative static reference extraction and topological ordering for formulas."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

from solidsheets.core.cell import CellValue
from solidsheets.core.formula.errors import ERROR_GENERIC, ERROR_REF, FormulaError
from solidsheets.core.formula.functions import to_bool, to_number
from solidsheets.core.formula.parser import (
    BinaryOpNode,
    CellRefNode,
    ExprNode,
    FuncCallNode,
    RangeRefNode,
    UnaryOpNode,
    parse_formula,
)

if TYPE_CHECKING:
    from solidsheets.core.document import Document

CoordKey = tuple[str, int, int]


def extract_static_refs(node: ExprNode, default_sheet: str) -> list[CoordKey]:
    """Collect direct cell references from an AST iteratively for topological ordering."""
    refs: list[CoordKey] = []
    stack: list[ExprNode] = [node]
    while stack:
        cur = stack.pop()
        if isinstance(cur, CellRefNode):
            refs.append((cur.sheet or default_sheet, cur.row, cur.col))
        elif isinstance(cur, RangeRefNode):
            if (cur.bottom - cur.top + 1) * (cur.right - cur.left + 1) <= 256:
                sname = cur.sheet or default_sheet
                for r in range(cur.top, cur.bottom + 1):
                    for c in range(cur.left, cur.right + 1):
                        refs.append((sname, r, c))
        elif isinstance(cur, UnaryOpNode):
            stack.append(cur.operand)
        elif isinstance(cur, BinaryOpNode):
            stack.append(cur.left)
            stack.append(cur.right)
        elif isinstance(cur, FuncCallNode):
            stack.extend(cur.args)
    return refs


def topological_order(
    document: Document,
    roots: Iterable[CoordKey],
    parsed_out: dict[CoordKey, ExprNode] | None = None,
) -> list[CoordKey]:
    """Iterative post-order DFS over formula cells so deep chains never overflow the stack."""
    ordered: list[CoordKey] = []
    state: dict[CoordKey, int] = {}
    sheet_map = {s.name: s for s in document.sheets}
    for root in roots:
        if state.get(root) == 2:
            continue
        stack: list[tuple[CoordKey, bool]] = [(root, False)]
        while stack:
            node, expanded = stack.pop()
            if expanded:
                if state.get(node) != 2:
                    state[node] = 2
                    ordered.append(node)
                continue
            if state.get(node) is not None:
                continue
            sheet = sheet_map.get(node[0]) or document.sheet_by_name(node[0])
            if sheet is None:
                continue
            raw = sheet._raw.get((node[1] << 20) | node[2], "")
            if not raw or not raw.startswith("="):
                raw = raw.strip()
                if not raw.startswith("="):
                    continue
            state[node] = 1
            stack.append((node, True))
            body = raw[1:].lstrip()
            if not body:
                continue
            try:
                ast = parse_formula(body)
                if parsed_out is not None:
                    parsed_out[node] = ast
                refs = extract_static_refs(ast, node[0])
            except FormulaError:
                refs = []
            for ref in refs:
                if state.get(ref) is None:
                    stack.append((ref, False))
    return ordered


def eval_vlookup(
    engine,
    args: tuple[ExprNode, ...],
    sheet_name: str,
    cache: dict[CoordKey, CellValue] | None,
    deps_acc: set[CoordKey] | None,
    v_stack: list[CoordKey],
    v_set: set[CoordKey],
) -> CellValue:
    """Evaluate `VLOOKUP(key, range, col_index, [exact])`."""
    if not 3 <= len(args) <= 4:
        raise FormulaError(ERROR_GENERIC)
    if not isinstance(args[1], RangeRefNode):
        raise FormulaError(ERROR_REF)
    lookup = engine._eval_node(args[0], sheet_name, cache, deps_acc, v_stack, v_set)
    rng = args[1]
    col_idx = int(to_number(engine._eval_node(args[2], sheet_name, cache, deps_acc, v_stack, v_set)))
    exact = (
        to_bool(engine._eval_node(args[3], sheet_name, cache, deps_acc, v_stack, v_set))
        if len(args) == 4
        else False
    )
    target_sheet = rng.sheet or sheet_name
    target_col = rng.left + col_idx - 1
    if col_idx < 1 or target_col > rng.right:
        raise FormulaError(ERROR_REF)
    for r in range(rng.top, rng.bottom + 1):
        key_val = engine.evaluate_cell(
            r, rng.left, sheet_name=target_sheet, _cache=cache,
            _deps_acc=deps_acc, _v_stack=v_stack, _v_set=v_set,
        )
        if key_val == lookup or (exact and str(key_val) == str(lookup)):
            return engine.evaluate_cell(
                r, target_col, sheet_name=target_sheet, _cache=cache,
                _deps_acc=deps_acc, _v_stack=v_stack, _v_set=v_set,
            )
    raise FormulaError(ERROR_REF)
