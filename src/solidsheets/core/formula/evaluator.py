"""Formula evaluator with cross-sheet refs, cycle paths, and iterative topological recalc."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING

from solidsheets.core.cell import CellValue, coerce_scalar
from solidsheets.core.formula.deps import CoordKey, eval_vlookup, topological_order
from solidsheets.core.formula.errors import (
    ERROR_CIRC,
    ERROR_DIV0,
    ERROR_GENERIC,
    ERROR_NAME,
    ERROR_REF,
    FormulaError,
)
from solidsheets.core.formula.functions import (
    FUNCTIONS,
    call_function,
    eval_compare,
    evaluate_legacy_command,
    to_bool,
    to_number,
)
from solidsheets.core.formula.parser import (
    BinaryOpNode,
    BoolNode,
    CellRefNode,
    ExprNode,
    FuncCallNode,
    NumberNode,
    RangeRefNode,
    StringNode,
    UnaryOpNode,
    parse_formula,
)

if TYPE_CHECKING:
    from solidsheets.core.document import Document


class FormulaEngine:
    """Evaluates formulas across single sheets or multi-sheet Documents."""

    def __init__(
        self,
        cell_getter: Callable[[int, int], str] | None = None,
        document: Document | None = None,
        max_rows: int = 1_000_000,
        max_cols: int = 16_384,
    ) -> None:
        self._cell_getter = cell_getter
        self._document = document
        self._max_rows = max_rows
        self._max_cols = max_cols
        self._deps: dict[CoordKey, set[CoordKey]] = {}
        self._rev_deps: dict[CoordKey, set[CoordKey]] = {}

    @classmethod
    def for_document(cls, document: Document) -> FormulaEngine:
        """Create a FormulaEngine bound to a multi-sheet Document."""
        engine = cls(document=document)
        engine.attach(document)
        return engine

    def attach(self, document: Document) -> None:
        """Hook document mutations to automatically recalculate affected formulas."""
        self._document = document

        def _on_mutated(doc: Document, result) -> None:
            if result.structural or result.sheet_list_changed:
                self._deps.clear()
                self._rev_deps.clear()
                self.recalculate_document()
            elif result.rect is not None:
                self.recalculate_from(doc.sheets[result.sheet_index].name, result.rect.iter_coords())
            else:
                self.recalculate_document()

        document.set_mutation_hook(_on_mutated)

    def _default_sheet_name(self) -> str:
        return self._document.active_sheet.name if self._document is not None else "Sheet1"

    def _raw_cell(self, sheet_name: str, row: int, col: int) -> str:
        if row < 0 or col < 0 or row >= self._max_rows or col >= self._max_cols:
            raise FormulaError(ERROR_REF)
        if self._document is not None:
            sheet = self._document.sheet_by_name(sheet_name)
            if sheet is None:
                raise FormulaError(ERROR_REF)
            return sheet.raw_at(row, col)
        if self._cell_getter is not None:
            val = self._cell_getter(row, col)
            return "" if val is None else str(val)
        return ""

    def _iter_non_empty_in_range(
        self, sheet_name: str, top: int, left: int, bottom: int, right: int
    ) -> Iterable[tuple[int, int]]:
        if top < 0 or left < 0 or bottom >= self._max_rows or right >= self._max_cols:
            raise FormulaError(ERROR_REF)
        if self._document is not None:
            sheet = self._document.sheet_by_name(sheet_name)
            if sheet is None:
                raise FormulaError(ERROR_REF)
            for r in range(top, bottom + 1):
                for c in range(left, right + 1):
                    if sheet.raw_at(r, c):
                        yield r, c
            return
        for r in range(top, bottom + 1):
            for c in range(left, right + 1):
                if self._raw_cell(sheet_name, r, c).strip():
                    yield r, c

    def evaluate_cell(
        self,
        row: int,
        col: int,
        _visiting: tuple[CoordKey, ...] = (),
        sheet_name: str | None = None,
        _cache: dict[CoordKey, CellValue] | None = None,
        _deps_acc: set[CoordKey] | None = None,
        _v_stack: list[CoordKey] | None = None,
        _v_set: set[CoordKey] | None = None,
    ) -> CellValue:
        sname = sheet_name or self._default_sheet_name()
        key: CoordKey = (sname, row, col)
        if _deps_acc is not None:
            _deps_acc.add(key)

        v_stack = _v_stack if _v_stack is not None else list(_visiting)
        v_set = _v_set if _v_set is not None else set(_visiting)
        if key in v_set:
            idx = v_stack.index(key)
            raise FormulaError(ERROR_CIRC, cycle_path=tuple(v_stack[idx:]) + (key,))

        if _cache is not None and key in _cache:
            return _cache[key]

        text = self._raw_cell(sname, row, col).strip()
        if not text:
            return 0.0
        if text.startswith("="):
            local_deps: set[CoordKey] = set()
            v_stack.append(key)
            v_set.add(key)
            try:
                val = self._eval_expr_internal(text, sname, _cache, local_deps, v_stack, v_set)
            finally:
                v_stack.pop()
                v_set.discard(key)
            self._update_deps(key, local_deps)
            if _cache is not None:
                _cache[key] = val
            return val

        coerced = coerce_scalar(text)
        result: CellValue = 0.0 if coerced is None else coerced
        if _cache is not None:
            _cache[key] = result
        return result

    def evaluate_expression(
        self,
        expr: str,
        _visiting: tuple[CoordKey, ...] | frozenset[tuple[int, int]] = (),
        sheet_name: str | None = None,
        _cache: dict[CoordKey, CellValue] | None = None,
        _deps_acc: set[CoordKey] | None = None,
    ) -> CellValue:
        sname = sheet_name or self._default_sheet_name()
        v_stack = (
            [(sname, r, c) for r, c in _visiting]
            if isinstance(_visiting, frozenset)
            else list(_visiting)
        )
        return self._eval_expr_internal(expr, sname, _cache, _deps_acc, v_stack, set(v_stack))

    def _eval_expr_internal(
        self,
        expr: str,
        sname: str,
        cache: dict[CoordKey, CellValue] | None,
        deps_acc: set[CoordKey] | None,
        v_stack: list[CoordKey],
        v_set: set[CoordKey],
    ) -> CellValue:
        body = expr.strip()
        if body.startswith("="):
            body = body[1:].strip()
        if not body:
            return 0.0
        return self._eval_node(parse_formula(body), sname, cache, deps_acc, v_stack, v_set)

    def _eval_node(
        self,
        node: ExprNode,
        sheet_name: str,
        cache: dict[CoordKey, CellValue] | None,
        deps_acc: set[CoordKey] | None,
        v_stack: list[CoordKey],
        v_set: set[CoordKey],
    ) -> CellValue:
        node_type = type(node)
        if node_type is NumberNode or node_type is StringNode or node_type is BoolNode:
            return node.value
        if node_type is CellRefNode:
            target_sheet = node.sheet or sheet_name
            ref_key: CoordKey = (target_sheet, node.row, node.col)
            if cache is not None and ref_key in cache and ref_key not in v_set:
                if deps_acc is not None:
                    deps_acc.add(ref_key)
                return cache[ref_key]
            return self.evaluate_cell(
                node.row, node.col, sheet_name=target_sheet,
                _cache=cache, _deps_acc=deps_acc, _v_stack=v_stack, _v_set=v_set,
            )
        if node_type is BinaryOpNode:
            left = self._eval_node(node.left, sheet_name, cache, deps_acc, v_stack, v_set)
            right = self._eval_node(node.right, sheet_name, cache, deps_acc, v_stack, v_set)
            op = node.op
            if op == "&":
                return ("" if left is None else str(left)) + ("" if right is None else str(right))
            if op in ("=", "==", "<>", "<", "<=", ">", ">="):
                return eval_compare(op, left, right)
            a_num = float(left) if type(left) in (int, float) else to_number(left)
            b_num = float(right) if type(right) in (int, float) else to_number(right)
            if op == "+":
                return a_num + b_num
            if op == "-":
                return a_num - b_num
            if op == "*":
                return a_num * b_num
            if op in ("/", "%"):
                if b_num == 0.0:
                    raise FormulaError(ERROR_DIV0)
                return a_num / b_num if op == "/" else a_num % b_num
            if op == "^":
                return math.pow(a_num, b_num)
            raise FormulaError(ERROR_GENERIC)
        if node_type is RangeRefNode:
            return self.evaluate_cell(
                node.top, node.left, sheet_name=node.sheet or sheet_name,
                _cache=cache, _deps_acc=deps_acc, _v_stack=v_stack, _v_set=v_set,
            )
        if node_type is UnaryOpNode:
            val = to_number(self._eval_node(node.operand, sheet_name, cache, deps_acc, v_stack, v_set))
            return -val if node.op == "-" else val
        if node_type is FuncCallNode:
            return self._eval_func(node, sheet_name, cache, deps_acc, v_stack, v_set)
        raise FormulaError(ERROR_GENERIC)

    def _eval_func(
        self,
        node: FuncCallNode,
        sheet_name: str,
        cache: dict[CoordKey, CellValue] | None,
        deps_acc: set[CoordKey] | None,
        v_stack: list[CoordKey],
        v_set: set[CoordKey],
    ) -> CellValue:
        name, args = node.name, node.args
        if name == "IF":
            if not 2 <= len(args) <= 3:
                raise FormulaError(ERROR_GENERIC)
            if to_bool(self._eval_node(args[0], sheet_name, cache, deps_acc, v_stack, v_set)):
                return self._eval_node(args[1], sheet_name, cache, deps_acc, v_stack, v_set)
            return (
                self._eval_node(args[2], sheet_name, cache, deps_acc, v_stack, v_set)
                if len(args) == 3
                else False
            )
        if name == "IFERROR":
            if len(args) != 2:
                raise FormulaError(ERROR_GENERIC)
            try:
                return self._eval_node(args[0], sheet_name, cache, deps_acc, v_stack, v_set)
            except FormulaError:
                return self._eval_node(args[1], sheet_name, cache, deps_acc, v_stack, v_set)
        if name == "VLOOKUP":
            return eval_vlookup(self, args, sheet_name, cache, deps_acc, v_stack, v_set)
        if name not in FUNCTIONS:
            raise FormulaError(ERROR_NAME)

        flat_values: list[CellValue] = []
        for arg in args:
            if isinstance(arg, RangeRefNode):
                target = arg.sheet or sheet_name
                for r, c in self._iter_non_empty_in_range(target, arg.top, arg.left, arg.bottom, arg.right):
                    flat_values.append(
                        self.evaluate_cell(
                            r, c, sheet_name=target, _cache=cache,
                            _deps_acc=deps_acc, _v_stack=v_stack, _v_set=v_set,
                        )
                    )
            else:
                flat_values.append(self._eval_node(arg, sheet_name, cache, deps_acc, v_stack, v_set))
        return call_function(name, len(args), flat_values)

    def _update_deps(self, cell: CoordKey, new_deps: set[CoordKey]) -> None:
        old = self._deps.get(cell)
        if old == new_deps:
            return
        for dep in old or ():
            if (rev := self._rev_deps.get(dep)) is not None:
                rev.discard(cell)
        self._deps[cell] = new_deps
        for dep in new_deps:
            self._rev_deps.setdefault(dep, set()).add(cell)

    def _eval_batch(self, coords: Iterable[CoordKey]) -> None:
        if self._document is None:
            return
        parsed_map: dict[CoordKey, ExprNode] = {}
        ordered = topological_order(self._document, coords, parsed_out=parsed_map)
        cache: dict[CoordKey, CellValue] = {}
        sheet_map = {s.name: s for s in self._document.sheets}
        v_stack: list[CoordKey] = []
        v_set: set[CoordKey] = set()
        for key in ordered:
            sname, r, c = key
            target = sheet_map.get(sname) or self._document.sheet_by_name(sname)
            if target is None:
                continue
            ast = parsed_map.get(key)
            if ast is None:
                if not target.raw_at(r, c).startswith("="):
                    continue
            try:
                if ast is not None:
                    local_deps: set[CoordKey] = set()
                    v_stack.append(key)
                    v_set.add(key)
                    try:
                        val = self._eval_node(ast, sname, cache, local_deps, v_stack, v_set)
                    finally:
                        v_stack.pop()
                        v_set.discard(key)
                    self._update_deps(key, local_deps)
                    cache[key] = val
                else:
                    val = self.evaluate_cell(r, c, sheet_name=sname, _cache=cache)
                target.set_eval_result(r, c, val, None)
            except FormulaError as exc:
                target.set_eval_result(r, c, None, exc.code)

    def recalculate_document(self) -> None:
        """Re-evaluate every formula across all sheets in the bound Document."""
        if self._document is None:
            return
        roots = [(sheet.name, r, c) for sheet in self._document.sheets for r, c in sheet.formula_coords()]
        self._eval_batch(roots)

    def recalculate_from(self, sheet_name: str, changed_coords: Iterable[tuple[int, int]]) -> None:
        """Recompute changed formula cells and their transitive dependents."""
        if self._document is None:
            return
        queue: list[CoordKey] = [(sheet_name, r, c) for r, c in changed_coords]
        dirty: set[CoordKey] = set()
        while queue:
            cur = queue.pop()
            if cur in dirty:
                continue
            dirty.add(cur)
            queue.extend(dep for dep in self._rev_deps.get(cur, ()) if dep not in dirty)

        sheet = self._document.sheet_by_name(sheet_name)
        if sheet is not None:
            for r, c in sheet.formula_coords():
                k = (sheet_name, r, c)
                if k not in self._deps:
                    dirty.add(k)

        self._eval_batch(dirty)

    def evaluate_legacy_command(self, command: str, numeric_operands: list[float]) -> float | str:
        return evaluate_legacy_command(command, numeric_operands)

    def format_result(self, val: CellValue) -> str:
        if val is None:
            return ""
        if isinstance(val, bool):
            return "TRUE" if val else "FALSE"
        if isinstance(val, float):
            return str(int(val)) if val.is_integer() else f"{val:.10g}"
        return str(val)
