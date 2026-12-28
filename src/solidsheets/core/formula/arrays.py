"""Dynamic array evaluation (FILTER, SORT, UNIQUE, SEQUENCE) and #SPILL! projection."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from solidsheets.core.cell import CellValue, cell_from_raw
from solidsheets.core.formula.errors import FormulaError
from solidsheets.core.sheet import Sheet

__all__ = [
    "ArrayResult",
    "eval_filter",
    "eval_sequence",
    "eval_sort",
    "eval_unique",
    "spill_array_into_sheet",
]


@dataclass(frozen=True, slots=True)
class ArrayResult:
    """2D dynamic array result returned by FILTER, SORT, UNIQUE, and SEQUENCE."""

    rows: tuple[tuple[CellValue, ...], ...]

    @property
    def height(self) -> int:
        return len(self.rows)

    @property
    def width(self) -> int:
        return len(self.rows[0]) if self.rows else 0

    @property
    def top_left(self) -> CellValue:
        if not self.rows or not self.rows[0]:
            return ""
        return self.rows[0][0]


def _sort_key(val: CellValue) -> tuple[int, float, str]:
    if val is None or val == "":
        return (3, 0.0, "")
    if isinstance(val, bool):
        return (2, 1.0 if val else 0.0, "")
    if isinstance(val, (int, float)):
        return (0, float(val), "")
    return (1, 0.0, str(val).casefold())


def eval_unique(
    matrix: list[list[CellValue]],
    *,
    by_col: bool = False,
    exactly_once: bool = False,
) -> ArrayResult:
    """Return unique rows (or columns when `by_col=True`) preserving first-seen order."""
    if not matrix:
        return ArrayResult(rows=())
    if by_col:
        ncols = max((len(r) for r in matrix), default=0)
        cols = [tuple(r[c] if c < len(r) else None for r in matrix) for c in range(ncols)]
        counts = Counter(cols)
        seen: set[tuple[CellValue, ...]] = set()
        kept_cols: list[tuple[CellValue, ...]] = []
        for col in cols:
            if exactly_once and counts[col] != 1:
                continue
            if col not in seen:
                seen.add(col)
                kept_cols.append(col)
        if not kept_cols:
            raise FormulaError("#CALC!")
        out_rows = tuple(
            tuple(kept_cols[c][r] for c in range(len(kept_cols)))
            for r in range(len(matrix))
        )
        return ArrayResult(rows=out_rows)

    norm_rows = [tuple(r) for r in matrix]
    counts_r = Counter(norm_rows)
    seen_r: set[tuple[CellValue, ...]] = set()
    kept: list[tuple[CellValue, ...]] = []
    for row in norm_rows:
        if exactly_once and counts_r[row] != 1:
            continue
        if row not in seen_r:
            seen_r.add(row)
            kept.append(row)
    if not kept:
        raise FormulaError("#CALC!")
    return ArrayResult(rows=tuple(kept))


def eval_sort(
    matrix: list[list[CellValue]],
    *,
    sort_index: int = 1,
    sort_order: int = 1,
    by_col: bool = False,
) -> ArrayResult:
    """Sort a 2D array by 1-based `sort_index` (`sort_order=1` asc, `-1` desc)."""
    if not matrix:
        return ArrayResult(rows=())
    reverse = sort_order < 0
    idx = sort_index - 1
    if by_col:
        ncols = max((len(r) for r in matrix), default=0)
        if not (0 <= idx < len(matrix)):
            raise FormulaError("#VALUE!")
        order = sorted(
            range(ncols),
            key=lambda c: _sort_key(matrix[idx][c] if c < len(matrix[idx]) else None),
            reverse=reverse,
        )
        return ArrayResult(
            rows=tuple(
                tuple(r[c] if c < len(r) else None for c in order)
                for r in matrix
            )
        )
    ncols = max((len(r) for r in matrix), default=0)
    if not (0 <= idx < ncols):
        raise FormulaError("#VALUE!")
    sorted_rows = sorted(
        (tuple(r) for r in matrix),
        key=lambda r: _sort_key(r[idx] if idx < len(r) else None),
        reverse=reverse,
    )
    return ArrayResult(rows=tuple(sorted_rows))


def eval_filter(
    matrix: list[list[CellValue]],
    include: list[bool],
    *,
    if_empty: CellValue | None = None,
) -> ArrayResult:
    """Filter rows of `matrix` by a boolean `include` vector."""
    if len(matrix) != len(include):
        raise FormulaError("#VALUE!")
    kept = [tuple(row) for row, flag in zip(matrix, include, strict=True) if flag]
    if not kept:
        if if_empty is not None:
            return ArrayResult(rows=((if_empty,),))
        raise FormulaError("#CALC!")
    return ArrayResult(rows=tuple(kept))


def eval_sequence(
    rows: int,
    cols: int = 1,
    start: float = 1.0,
    step: float = 1.0,
) -> ArrayResult:
    """Generate a `rows x cols` numeric sequence starting at `start` with `step`."""
    if rows < 1 or cols < 1:
        raise FormulaError("#VALUE!")
    out: list[tuple[CellValue, ...]] = []
    val = float(start)
    for _ in range(rows):
        row_vals: list[CellValue] = []
        for _ in range(cols):
            row_vals.append(int(val) if val.is_integer() else val)
            val += float(step)
        out.append(tuple(row_vals))
    return ArrayResult(rows=tuple(out))


def spill_array_into_sheet(
    sheet: Sheet,
    anchor_row: int,
    anchor_col: int,
    result: ArrayResult,
) -> str | None:
    """Write `result` starting at `(anchor_row, anchor_col)`, returning `#SPILL!` on collision."""
    for dr in range(result.height):
        for dc in range(result.width):
            if dr == 0 and dc == 0:
                continue
            r, c = anchor_row + dr, anchor_col + dc
            if sheet.raw_at(r, c) != "":
                return "#SPILL!"
    for dr, row_vals in enumerate(result.rows):
        for dc, val in enumerate(row_vals):
            r, c = anchor_row + dr, anchor_col + dc
            raw = "" if val is None else str(val)
            sheet.set(r, c, cell_from_raw(raw))
    return None
