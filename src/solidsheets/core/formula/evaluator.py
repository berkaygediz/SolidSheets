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

_SPECIAL_FUNCS: frozenset[str] = frozenset(
    {
        "IF",
        "IFERROR",
        "IFNA",
        "IFS",
        "SWITCH",
        "SUMIF",
        "COUNTIF",
        "AVERAGEIF",
        "SUMIFS",
        "COUNTIFS",
        "AVERAGEIFS",
        "MAXIFS",
        "MINIFS",
        "PERCENTILE",
        "PERCENTILE.INC",
        "QUARTILE",
        "QUARTILE.INC",
        "LARGE",
        "SMALL",
        "RANK",
        "RANK.EQ",
        "CORREL",
        "SLOPE",
        "INTERCEPT",
        "RSQ",
        "FORECAST",
        "FORECAST.LINEAR",
        "COUNTBLANK",
        "HLOOKUP",
        "INDEX",
        "MATCH",
        "XLOOKUP",
        "SUMPRODUCT",
        "VLOOKUP",
        "UNIQUE",
        "SORT",
        "FILTER",
        "SEQUENCE",
    }
)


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
        if name in _SPECIAL_FUNCS:
            return self._eval_special_func(name, args, sheet_name, cache, deps_acc, v_stack, v_set)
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

    def _eval_special_func(
        self,
        name: str,
        args: tuple[ExprNode, ...],
        sheet_name: str,
        cache: dict[CoordKey, CellValue] | None,
        deps_acc: set[CoordKey] | None,
        v_stack: list[CoordKey],
        v_set: set[CoordKey],
    ) -> CellValue:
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
        if name == "IFNA":
            if len(args) != 2:
                raise FormulaError(ERROR_GENERIC)
            try:
                res = self._eval_node(args[0], sheet_name, cache, deps_acc, v_stack, v_set)
                if res == "#N/A":
                    return self._eval_node(args[1], sheet_name, cache, deps_acc, v_stack, v_set)
                return res
            except FormulaError as exc:
                if exc.code == "#N/A":
                    return self._eval_node(args[1], sheet_name, cache, deps_acc, v_stack, v_set)
                raise
        if name == "IFS":
            if len(args) < 2 or len(args) % 2 != 0:
                raise FormulaError(ERROR_GENERIC)
            for idx in range(0, len(args), 2):
                if to_bool(self._eval_node(args[idx], sheet_name, cache, deps_acc, v_stack, v_set)):
                    return self._eval_node(
                        args[idx + 1], sheet_name, cache, deps_acc, v_stack, v_set
                    )
            raise FormulaError("#N/A")
        if name == "SWITCH":
            if len(args) < 3:
                raise FormulaError(ERROR_GENERIC)
            target_v = self._eval_node(args[0], sheet_name, cache, deps_acc, v_stack, v_set)
            i = 1
            while i + 1 < len(args):
                cand = self._eval_node(args[i], sheet_name, cache, deps_acc, v_stack, v_set)
                if eval_compare("=", target_v, cand):
                    return self._eval_node(args[i + 1], sheet_name, cache, deps_acc, v_stack, v_set)
                i += 2
            if len(args) % 2 == 0:
                return self._eval_node(args[-1], sheet_name, cache, deps_acc, v_stack, v_set)
            raise FormulaError("#N/A")
        if name in ("SUMIF", "COUNTIF", "AVERAGEIF"):
            return self._eval_cond_agg(name, args, sheet_name, cache, deps_acc, v_stack, v_set)
        if name in ("SUMIFS", "COUNTIFS", "AVERAGEIFS", "MAXIFS", "MINIFS"):
            return self._eval_cond_aggs(name, args, sheet_name, cache, deps_acc, v_stack, v_set)
        if name in ("PERCENTILE", "PERCENTILE.INC", "QUARTILE", "QUARTILE.INC", "LARGE", "SMALL"):
            return self._eval_order_stat(name, args, sheet_name, cache, deps_acc, v_stack, v_set)
        if name in ("RANK", "RANK.EQ"):
            return self._eval_rank(args, sheet_name, cache, deps_acc, v_stack, v_set)
        if name in ("CORREL", "SLOPE", "INTERCEPT", "RSQ", "FORECAST", "FORECAST.LINEAR"):
            return self._eval_bivariate(name, args, sheet_name, cache, deps_acc, v_stack, v_set)
        if name == "COUNTBLANK":
            if len(args) != 1:
                raise FormulaError(ERROR_GENERIC)
            grid = self._range_grid(args[0], sheet_name, cache, deps_acc, v_stack, v_set)
            return sum(1 for row in grid for c in row if c is None or c == "")
        if name == "HLOOKUP":
            return self._eval_hlookup(args, sheet_name, cache, deps_acc, v_stack, v_set)
        if name == "INDEX":
            return self._eval_index(args, sheet_name, cache, deps_acc, v_stack, v_set)
        if name == "MATCH":
            return self._eval_match(args, sheet_name, cache, deps_acc, v_stack, v_set)
        if name == "XLOOKUP":
            return self._eval_xlookup(args, sheet_name, cache, deps_acc, v_stack, v_set)
        if name == "SUMPRODUCT":
            return self._eval_sumproduct(args, sheet_name, cache, deps_acc, v_stack, v_set)
        if name == "VLOOKUP":
            return eval_vlookup(self, args, sheet_name, cache, deps_acc, v_stack, v_set)
        if name in ("UNIQUE", "SORT", "FILTER", "SEQUENCE"):
            return self._eval_dynamic_array_func(
                name, args, sheet_name, cache, deps_acc, v_stack, v_set
            ).top_left
        raise FormulaError(ERROR_NAME)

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

    def _range_grid(
        self,
        node: ExprNode,
        sheet_name: str,
        cache: dict[CoordKey, CellValue] | None,
        deps_acc: set[CoordKey] | None,
        v_stack: list[CoordKey],
        v_set: set[CoordKey],
    ) -> list[list[CellValue]]:
        if not isinstance(node, RangeRefNode):
            return [[self._eval_node(node, sheet_name, cache, deps_acc, v_stack, v_set)]]
        target = node.sheet or sheet_name
        grid: list[list[CellValue]] = []
        for r in range(node.top, node.bottom + 1):
            row_vals: list[CellValue] = []
            for c in range(node.left, node.right + 1):
                if self._raw_cell(target, r, c).strip():
                    row_vals.append(
                        self.evaluate_cell(
                            r, c, sheet_name=target, _cache=cache,
                            _deps_acc=deps_acc, _v_stack=v_stack, _v_set=v_set,
                        )
                    )
                else:
                    row_vals.append(None)
            grid.append(row_vals)
        return grid

    @staticmethod
    def _matches_criteria(val: CellValue, criteria: CellValue) -> bool:
        if isinstance(criteria, str):
            s = criteria.strip()
            for op in ("<>", "<=", ">=", "=", "<", ">"):
                if s.startswith(op):
                    rhs_raw = s[len(op) :].strip()
                    try:
                        rhs: CellValue = float(rhs_raw)
                    except ValueError:
                        rhs = rhs_raw
                    return eval_compare(op, val, rhs)
            if "*" in s or "?" in s:
                import fnmatch

                return fnmatch.fnmatchcase(
                    ("" if val is None else str(val)).lower(), s.lower()
                )
        return eval_compare("=", val, criteria)

    def _eval_cond_agg(
        self,
        name: str,
        args: tuple[ExprNode, ...],
        sheet_name: str,
        cache: dict[CoordKey, CellValue] | None,
        deps_acc: set[CoordKey] | None,
        v_stack: list[CoordKey],
        v_set: set[CoordKey],
    ) -> CellValue:
        if not 2 <= len(args) <= 3:
            raise FormulaError(ERROR_GENERIC)
        crit_grid = self._range_grid(args[0], sheet_name, cache, deps_acc, v_stack, v_set)
        criteria = self._eval_node(args[1], sheet_name, cache, deps_acc, v_stack, v_set)
        sum_grid = (
            self._range_grid(args[2], sheet_name, cache, deps_acc, v_stack, v_set)
            if len(args) == 3
            else crit_grid
        )
        matched_nums: list[float] = []
        match_count = 0
        for r, crow in enumerate(crit_grid):
            for c, cval in enumerate(crow):
                if cval is None:
                    continue
                if self._matches_criteria(cval, criteria):
                    match_count += 1
                    sval = (
                        sum_grid[r][c]
                        if r < len(sum_grid) and c < len(sum_grid[r])
                        else None
                    )
                    if isinstance(sval, (int, float)) and not isinstance(sval, bool):
                        matched_nums.append(float(sval))
        if name == "COUNTIF":
            return match_count
        if name == "SUMIF":
            return sum(matched_nums)
        if not matched_nums:
            raise FormulaError(ERROR_DIV0)
        return sum(matched_nums) / len(matched_nums)

    def _eval_index(
        self,
        args: tuple[ExprNode, ...],
        sheet_name: str,
        cache: dict[CoordKey, CellValue] | None,
        deps_acc: set[CoordKey] | None,
        v_stack: list[CoordKey],
        v_set: set[CoordKey],
    ) -> CellValue:
        if not 2 <= len(args) <= 3:
            raise FormulaError(ERROR_GENERIC)
        grid = self._range_grid(args[0], sheet_name, cache, deps_acc, v_stack, v_set)
        row_num = int(to_number(self._eval_node(args[1], sheet_name, cache, deps_acc, v_stack, v_set)))
        col_num = (
            int(to_number(self._eval_node(args[2], sheet_name, cache, deps_acc, v_stack, v_set)))
            if len(args) == 3
            else 1
        )
        if row_num < 1 or col_num < 1 or row_num > len(grid) or col_num > len(grid[0]):
            raise FormulaError(ERROR_REF)
        val = grid[row_num - 1][col_num - 1]
        return 0.0 if val is None else val

    def _eval_match(
        self,
        args: tuple[ExprNode, ...],
        sheet_name: str,
        cache: dict[CoordKey, CellValue] | None,
        deps_acc: set[CoordKey] | None,
        v_stack: list[CoordKey],
        v_set: set[CoordKey],
    ) -> int:
        if not 2 <= len(args) <= 3:
            raise FormulaError(ERROR_GENERIC)
        needle = self._eval_node(args[0], sheet_name, cache, deps_acc, v_stack, v_set)
        grid = self._range_grid(args[1], sheet_name, cache, deps_acc, v_stack, v_set)
        match_type = (
            int(to_number(self._eval_node(args[2], sheet_name, cache, deps_acc, v_stack, v_set)))
            if len(args) == 3
            else 1
        )
        flat = [cell for row in grid for cell in row]
        if match_type == 0:
            for idx, val in enumerate(flat, start=1):
                if eval_compare("=", val, needle):
                    return idx
            raise FormulaError("#N/A")
        best = -1
        for idx, val in enumerate(flat, start=1):
            if val is None:
                continue
            if match_type > 0 and eval_compare("<=", val, needle):
                best = idx
            elif match_type < 0 and eval_compare(">=", val, needle):
                best = idx
        if best < 0:
            raise FormulaError("#N/A")
        return best

    def _eval_xlookup(
        self,
        args: tuple[ExprNode, ...],
        sheet_name: str,
        cache: dict[CoordKey, CellValue] | None,
        deps_acc: set[CoordKey] | None,
        v_stack: list[CoordKey],
        v_set: set[CoordKey],
    ) -> CellValue:
        if not 3 <= len(args) <= 6:
            raise FormulaError(ERROR_GENERIC)
        needle = self._eval_node(args[0], sheet_name, cache, deps_acc, v_stack, v_set)
        lookup_vals = [
            cell
            for row in self._range_grid(args[1], sheet_name, cache, deps_acc, v_stack, v_set)
            for cell in row
        ]
        return_vals = [
            cell
            for row in self._range_grid(args[2], sheet_name, cache, deps_acc, v_stack, v_set)
            for cell in row
        ]
        for idx, val in enumerate(lookup_vals):
            if eval_compare("=", val, needle):
                res = return_vals[idx] if idx < len(return_vals) else None
                return 0.0 if res is None else res
        if len(args) >= 4:
            return self._eval_node(args[3], sheet_name, cache, deps_acc, v_stack, v_set)
        raise FormulaError("#N/A")

    def _eval_sumproduct(
        self,
        args: tuple[ExprNode, ...],
        sheet_name: str,
        cache: dict[CoordKey, CellValue] | None,
        deps_acc: set[CoordKey] | None,
        v_stack: list[CoordKey],
        v_set: set[CoordKey],
    ) -> float:
        if not args:
            raise FormulaError(ERROR_GENERIC)
        arrays = [
            [
                float(c) if isinstance(c, (int, float)) and not isinstance(c, bool) else 0.0
                for row in self._range_grid(a, sheet_name, cache, deps_acc, v_stack, v_set)
                for c in row
            ]
            for a in args
        ]
        n = len(arrays[0])
        if any(len(arr) != n for arr in arrays):
            raise FormulaError(ERROR_GENERIC)
        total = 0.0
        for i in range(n):
            prod = 1.0
            for arr in arrays:
                prod *= arr[i]
            total += prod
        return total

    def _eval_cond_aggs(
        self,
        name: str,
        args: tuple[ExprNode, ...],
        sheet_name: str,
        cache: dict[CoordKey, CellValue] | None,
        deps_acc: set[CoordKey] | None,
        v_stack: list[CoordKey],
        v_set: set[CoordKey],
    ) -> CellValue:
        if name == "COUNTIFS":
            if len(args) < 2 or len(args) % 2 != 0:
                raise FormulaError(ERROR_GENERIC)
            pairs = [
                (
                    self._range_grid(args[i], sheet_name, cache, deps_acc, v_stack, v_set),
                    self._eval_node(args[i + 1], sheet_name, cache, deps_acc, v_stack, v_set),
                )
                for i in range(0, len(args), 2)
            ]
            g0 = pairs[0][0]
            count = 0
            for r in range(len(g0)):
                for c in range(len(g0[r])):
                    if all(
                        r < len(g)
                        and c < len(g[r])
                        and g[r][c] is not None
                        and self._matches_criteria(g[r][c], crit)
                        for g, crit in pairs
                    ):
                        count += 1
            return count

        if len(args) < 3 or (len(args) - 1) % 2 != 0:
            raise FormulaError(ERROR_GENERIC)
        val_grid = self._range_grid(args[0], sheet_name, cache, deps_acc, v_stack, v_set)
        pairs = [
            (
                self._range_grid(args[i], sheet_name, cache, deps_acc, v_stack, v_set),
                self._eval_node(args[i + 1], sheet_name, cache, deps_acc, v_stack, v_set),
            )
            for i in range(1, len(args), 2)
        ]
        matched: list[float] = []
        for r in range(len(val_grid)):
            for c in range(len(val_grid[r])):
                if all(
                    r < len(g)
                    and c < len(g[r])
                    and g[r][c] is not None
                    and self._matches_criteria(g[r][c], crit)
                    for g, crit in pairs
                ):
                    v = val_grid[r][c]
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        matched.append(float(v))
        if name == "SUMIFS":
            return sum(matched)
        if name == "AVERAGEIFS":
            if not matched:
                raise FormulaError(ERROR_DIV0)
            return sum(matched) / len(matched)
        if name == "MAXIFS":
            return max(matched) if matched else 0.0
        return min(matched) if matched else 0.0

    def _eval_order_stat(
        self,
        name: str,
        args: tuple[ExprNode, ...],
        sheet_name: str,
        cache: dict[CoordKey, CellValue] | None,
        deps_acc: set[CoordKey] | None,
        v_stack: list[CoordKey],
        v_set: set[CoordKey],
    ) -> float:
        if len(args) != 2:
            raise FormulaError(ERROR_GENERIC)
        grid = self._range_grid(args[0], sheet_name, cache, deps_acc, v_stack, v_set)
        nums = sorted(
            float(c)
            for row in grid
            for c in row
            if isinstance(c, (int, float)) and not isinstance(c, bool)
        )
        if not nums:
            raise FormulaError("#NUM!")
        k_val = to_number(self._eval_node(args[1], sheet_name, cache, deps_acc, v_stack, v_set))
        if name == "LARGE":
            idx = int(k_val)
            if not 1 <= idx <= len(nums):
                raise FormulaError("#NUM!")
            return nums[-idx]
        if name == "SMALL":
            idx = int(k_val)
            if not 1 <= idx <= len(nums):
                raise FormulaError("#NUM!")
            return nums[idx - 1]
        if name in ("QUARTILE", "QUARTILE.INC"):
            q = int(k_val)
            if not 0 <= q <= 4:
                raise FormulaError("#NUM!")
            pct = q * 0.25
        else:
            if not 0.0 <= k_val <= 1.0:
                raise FormulaError("#NUM!")
            pct = k_val
        pos = (len(nums) - 1) * pct
        lo = math.floor(pos)
        hi = min(len(nums) - 1, math.ceil(pos))
        return nums[lo] + (nums[hi] - nums[lo]) * (pos - lo)

    def _eval_rank(
        self,
        args: tuple[ExprNode, ...],
        sheet_name: str,
        cache: dict[CoordKey, CellValue] | None,
        deps_acc: set[CoordKey] | None,
        v_stack: list[CoordKey],
        v_set: set[CoordKey],
    ) -> int:
        if not 2 <= len(args) <= 3:
            raise FormulaError(ERROR_GENERIC)
        val = to_number(self._eval_node(args[0], sheet_name, cache, deps_acc, v_stack, v_set))
        grid = self._range_grid(args[1], sheet_name, cache, deps_acc, v_stack, v_set)
        asc = (
            int(to_number(self._eval_node(args[2], sheet_name, cache, deps_acc, v_stack, v_set)))
            != 0
            if len(args) == 3
            else False
        )
        nums = sorted(
            (
                float(c)
                for row in grid
                for c in row
                if isinstance(c, (int, float)) and not isinstance(c, bool)
            ),
            reverse=not asc,
        )
        for idx, n in enumerate(nums, start=1):
            if abs(n - val) < 1e-12:
                return idx
        raise FormulaError("#N/A")

    def _eval_bivariate(
        self,
        name: str,
        args: tuple[ExprNode, ...],
        sheet_name: str,
        cache: dict[CoordKey, CellValue] | None,
        deps_acc: set[CoordKey] | None,
        v_stack: list[CoordKey],
        v_set: set[CoordKey],
    ) -> float:
        is_forecast = name in ("FORECAST", "FORECAST.LINEAR")
        if is_forecast:
            if len(args) != 3:
                raise FormulaError(ERROR_GENERIC)
            target_x = to_number(
                self._eval_node(args[0], sheet_name, cache, deps_acc, v_stack, v_set)
            )
            y_arg, x_arg = args[1], args[2]
        else:
            if len(args) != 2:
                raise FormulaError(ERROR_GENERIC)
            target_x = 0.0
            y_arg, x_arg = args[0], args[1]
        ys_raw = [
            c
            for row in self._range_grid(y_arg, sheet_name, cache, deps_acc, v_stack, v_set)
            for c in row
        ]
        xs_raw = [
            c
            for row in self._range_grid(x_arg, sheet_name, cache, deps_acc, v_stack, v_set)
            for c in row
        ]
        pairs = [
            (float(x), float(y))
            for x, y in zip(xs_raw, ys_raw, strict=False)
            if isinstance(x, (int, float))
            and not isinstance(x, bool)
            and isinstance(y, (int, float))
            and not isinstance(y, bool)
        ]
        n = len(pairs)
        if n < 2:
            raise FormulaError(ERROR_DIV0)
        mx = sum(x for x, _ in pairs) / n
        my = sum(y for _, y in pairs) / n
        sxx = sum((x - mx) ** 2 for x, _ in pairs)
        syy = sum((y - my) ** 2 for _, y in pairs)
        sxy = sum((x - mx) * (y - my) for x, y in pairs)
        if sxx == 0.0:
            raise FormulaError(ERROR_DIV0)
        slope = sxy / sxx
        intercept = my - slope * mx
        if is_forecast:
            return slope * target_x + intercept
        if name == "SLOPE":
            return slope
        if name == "INTERCEPT":
            return intercept
        if syy == 0.0:
            raise FormulaError(ERROR_DIV0)
        r = sxy / math.sqrt(sxx * syy)
        return r * r if name == "RSQ" else r

    def _eval_hlookup(
        self,
        args: tuple[ExprNode, ...],
        sheet_name: str,
        cache: dict[CoordKey, CellValue] | None,
        deps_acc: set[CoordKey] | None,
        v_stack: list[CoordKey],
        v_set: set[CoordKey],
    ) -> CellValue:
        if not 3 <= len(args) <= 4:
            raise FormulaError(ERROR_GENERIC)
        needle = self._eval_node(args[0], sheet_name, cache, deps_acc, v_stack, v_set)
        grid = self._range_grid(args[1], sheet_name, cache, deps_acc, v_stack, v_set)
        row_idx = int(
            to_number(self._eval_node(args[2], sheet_name, cache, deps_acc, v_stack, v_set))
        )
        if row_idx < 1 or row_idx > len(grid):
            raise FormulaError(ERROR_REF)
        exact = (
            not to_bool(self._eval_node(args[3], sheet_name, cache, deps_acc, v_stack, v_set))
            if len(args) == 4
            else False
        )
        top_row = grid[0]
        if exact:
            for c, v in enumerate(top_row):
                if eval_compare("=", v, needle):
                    res = grid[row_idx - 1][c]
                    return 0.0 if res is None else res
            raise FormulaError("#N/A")
        best_c = -1
        for c, v in enumerate(top_row):
            if v is not None and eval_compare("<=", v, needle):
                best_c = c
        if best_c < 0:
            raise FormulaError("#N/A")
        res = grid[row_idx - 1][best_c]
        return 0.0 if res is None else res

    def _eval_dynamic_array_func(
        self,
        name: str,
        args: tuple[ExprNode, ...],
        sheet_name: str,
        cache: dict[CoordKey, CellValue] | None,
        deps_acc: set[CoordKey] | None,
        v_stack: list[CoordKey],
        v_set: set[CoordKey],
    ):
        from solidsheets.core.formula.arrays import (
            eval_filter,
            eval_sequence,
            eval_sort,
            eval_unique,
        )

        if name == "SEQUENCE":
            if not 1 <= len(args) <= 4:
                raise FormulaError(ERROR_GENERIC)
            rows = int(to_number(self._eval_node(args[0], sheet_name, cache, deps_acc, v_stack, v_set)))
            cols = (
                int(to_number(self._eval_node(args[1], sheet_name, cache, deps_acc, v_stack, v_set)))
                if len(args) >= 2
                else 1
            )
            start = (
                to_number(self._eval_node(args[2], sheet_name, cache, deps_acc, v_stack, v_set))
                if len(args) >= 3
                else 1.0
            )
            step = (
                to_number(self._eval_node(args[3], sheet_name, cache, deps_acc, v_stack, v_set))
                if len(args) >= 4
                else 1.0
            )
            return eval_sequence(rows, cols, start, step)

        if name == "UNIQUE":
            if not 1 <= len(args) <= 3:
                raise FormulaError(ERROR_GENERIC)
            grid = self._range_grid(args[0], sheet_name, cache, deps_acc, v_stack, v_set)
            by_col = (
                to_bool(self._eval_node(args[1], sheet_name, cache, deps_acc, v_stack, v_set))
                if len(args) >= 2
                else False
            )
            exactly_once = (
                to_bool(self._eval_node(args[2], sheet_name, cache, deps_acc, v_stack, v_set))
                if len(args) >= 3
                else False
            )
            return eval_unique(grid, by_col=by_col, exactly_once=exactly_once)

        if name == "SORT":
            if not 1 <= len(args) <= 4:
                raise FormulaError(ERROR_GENERIC)
            grid = self._range_grid(args[0], sheet_name, cache, deps_acc, v_stack, v_set)
            sort_index = (
                int(to_number(self._eval_node(args[1], sheet_name, cache, deps_acc, v_stack, v_set)))
                if len(args) >= 2
                else 1
            )
            sort_order = (
                int(to_number(self._eval_node(args[2], sheet_name, cache, deps_acc, v_stack, v_set)))
                if len(args) >= 3
                else 1
            )
            by_col = (
                to_bool(self._eval_node(args[3], sheet_name, cache, deps_acc, v_stack, v_set))
                if len(args) >= 4
                else False
            )
            return eval_sort(grid, sort_index=sort_index, sort_order=sort_order, by_col=by_col)

        # FILTER(array, include, [if_empty])
        if not 2 <= len(args) <= 3:
            raise FormulaError(ERROR_GENERIC)
        grid = self._range_grid(args[0], sheet_name, cache, deps_acc, v_stack, v_set)
        inc_node = args[1]
        include: list[bool] = []
        if isinstance(inc_node, BinaryOpNode) and inc_node.op in ("=", "==", "<>", "<", "<=", ">", ">="):
            left_grid = (
                self._range_grid(inc_node.left, sheet_name, cache, deps_acc, v_stack, v_set)
                if isinstance(inc_node.left, RangeRefNode)
                else [[self._eval_node(inc_node.left, sheet_name, cache, deps_acc, v_stack, v_set)]]
                * len(grid)
            )
            right_grid = (
                self._range_grid(inc_node.right, sheet_name, cache, deps_acc, v_stack, v_set)
                if isinstance(inc_node.right, RangeRefNode)
                else [[self._eval_node(inc_node.right, sheet_name, cache, deps_acc, v_stack, v_set)]]
                * len(grid)
            )
            for lrow, rrow in zip(left_grid, right_grid, strict=False):
                lv = lrow[0] if lrow else None
                rv = rrow[0] if rrow else None
                include.append(eval_compare(inc_node.op, lv, rv))
        else:
            inc_grid = self._range_grid(inc_node, sheet_name, cache, deps_acc, v_stack, v_set)
            include = [to_bool(r[0] if r else False) for r in inc_grid]
        if_empty = (
            self._eval_node(args[2], sheet_name, cache, deps_acc, v_stack, v_set)
            if len(args) == 3
            else None
        )
        return eval_filter(grid, include, if_empty=if_empty)

    def evaluate_dynamic_array(self, expr: str, sheet_name: str | None = None):
        """Evaluate a dynamic array formula (`UNIQUE`, `SORT`, `FILTER`, `SEQUENCE`) into an `ArrayResult`."""
        body = expr[1:] if expr.startswith("=") else expr
        ast = parse_formula(body)
        if not isinstance(ast, FuncCallNode) or ast.name not in ("UNIQUE", "SORT", "FILTER", "SEQUENCE"):
            raise FormulaError(ERROR_GENERIC)
        sname = sheet_name or (self._document.active_sheet.name if self._document is not None else "")
        return self._eval_dynamic_array_func(ast.name, ast.args, sname, {}, None, [], set())

    def format_result(self, val: CellValue) -> str:
        if val is None:
            return ""
        if isinstance(val, bool):
            return "TRUE" if val else "FALSE"
        if isinstance(val, float):
            return str(int(val)) if val.is_integer() else f"{val:.10g}"
        return str(val)
