"""Pure-Python PivotTable engine for multi-dimensional grouping, aggregation, and sheet output."""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from typing import Literal

from solidsheets.core.cell import cell_from_raw
from solidsheets.core.formatting import CellFormat
from solidsheets.core.selection import Rect
from solidsheets.core.sheet import Sheet

PivotAgg = Literal["sum", "count", "average", "min", "max", "stdev", "product"]

__all__ = [
    "PivotAgg",
    "PivotResult",
    "PivotSpec",
    "build_pivot_table",
    "pivot_to_sheet",
]


@dataclass(frozen=True, slots=True)
class PivotSpec:
    """Configuration for a PivotTable computation over a tabular source range."""

    row_fields: tuple[str, ...]
    col_fields: tuple[str, ...] = ()
    value_field: str = ""
    agg: PivotAgg = "sum"
    show_row_totals: bool = True
    show_col_totals: bool = True
    sort_rows: Literal["asc", "desc", "none"] = "asc"


@dataclass(frozen=True, slots=True)
class PivotResult:
    """Computed 2D PivotTable grid ready for inspection or materialization."""

    headers: tuple[str, ...]
    rows: tuple[tuple[str | float | int, ...], ...]
    row_field_count: int
    agg: PivotAgg
    value_field: str


def _aggregate(values: list[float], raw_count: int, agg: PivotAgg) -> float | int:
    if agg == "count":
        return raw_count
    if not values:
        return 0.0
    if agg == "sum":
        return sum(values)
    if agg == "average":
        return sum(values) / len(values)
    if agg == "min":
        return min(values)
    if agg == "max":
        return max(values)
    if agg == "product":
        return math.prod(values)
    if agg == "stdev":
        return float(statistics.stdev(values)) if len(values) >= 2 else 0.0
    return sum(values)


def _to_float_or_none(sheet: Sheet, r: int, c: int) -> float | None:
    v = sheet.value_at(r, c)
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        f = float(v)
        return f if math.isfinite(f) else None
    raw = sheet.display_at(r, c).strip().replace(",", "")
    for sym in ("$", "€", "£", "₺"):
        raw = raw.replace(sym, "")
    try:
        f = float(raw)
        return f if math.isfinite(f) else None
    except ValueError:
        return None


def build_pivot_table(sheet: Sheet, source_rect: Rect, spec: PivotSpec) -> PivotResult:
    """Compute a PivotTable from ``source_rect`` (first row is headers)."""
    norm = source_rect.normalized()
    if norm.row_count < 2:
        raise ValueError("PivotTable requires a header row and at least one data row.")

    col_index: dict[str, int] = {}
    for c in range(norm.left, norm.right + 1):
        name = sheet.display_at(norm.top, c).strip()
        if name:
            col_index[name] = c

    row_cols = [col_index[f] for f in spec.row_fields if f in col_index]
    col_cols = [col_index[f] for f in spec.col_fields if f in col_index]
    val_col = col_index.get(spec.value_field)
    if not row_cols and not col_cols:
        raise ValueError("PivotTable requires at least one valid row or column field.")
    if val_col is None and spec.agg != "count":
        raise ValueError(f"Value field {spec.value_field!r} not found in source headers.")

    buckets: dict[tuple[tuple[str, ...], tuple[str, ...]], tuple[list[float], int]] = {}
    row_keys_set: set[tuple[str, ...]] = set()
    col_keys_set: set[tuple[str, ...]] = set()

    for r in range(norm.top + 1, norm.bottom + 1):
        r_key = tuple(sheet.display_at(r, c).strip() or "(blank)" for c in row_cols)
        c_key = tuple(sheet.display_at(r, c).strip() or "(blank)" for c in col_cols)
        row_keys_set.add(r_key)
        col_keys_set.add(c_key)
        nums, cnt = buckets.setdefault((r_key, c_key), ([], 0))
        if val_col is not None:
            fv = _to_float_or_none(sheet, r, val_col)
            if fv is not None:
                nums.append(fv)
            if sheet.display_at(r, val_col).strip():
                buckets[(r_key, c_key)] = (nums, cnt + 1)
        else:
            buckets[(r_key, c_key)] = (nums, cnt + 1)

    row_keys = sorted(row_keys_set, reverse=(spec.sort_rows == "desc")) if spec.sort_rows != "none" else list(row_keys_set)
    col_keys = sorted(col_keys_set) if col_cols else [()]

    val_label = f"{spec.agg.upper()} of {spec.value_field or 'Rows'}"
    headers: list[str] = list(spec.row_fields) if row_cols else ["Summary"]
    if col_cols:
        headers.extend(" / ".join(ck) for ck in col_keys)
    else:
        headers.append(val_label)
    if spec.show_row_totals and col_cols:
        headers.append("Grand Total")

    out_rows: list[tuple[str | float | int, ...]] = []
    for rk in row_keys:
        row_cells: list[str | float | int] = list(rk) if row_cols else [val_label]
        row_all_nums: list[float] = []
        row_all_cnt = 0
        for ck in col_keys:
            nums, cnt = buckets.get((rk, ck), ([], 0))
            row_all_nums.extend(nums)
            row_all_cnt += cnt
            row_cells.append(_aggregate(nums, cnt, spec.agg))
        if spec.show_row_totals and col_cols:
            row_cells.append(_aggregate(row_all_nums, row_all_cnt, spec.agg))
        out_rows.append(tuple(row_cells))

    if spec.show_col_totals and row_cols:
        tot_row: list[str | float | int] = ["Grand Total"] + [""] * (len(row_cols) - 1)
        grand_nums: list[float] = []
        grand_cnt = 0
        for ck in col_keys:
            c_nums: list[float] = []
            c_cnt = 0
            for rk in row_keys:
                nums, cnt = buckets.get((rk, ck), ([], 0))
                c_nums.extend(nums)
                c_cnt += cnt
            grand_nums.extend(c_nums)
            grand_cnt += c_cnt
            tot_row.append(_aggregate(c_nums, c_cnt, spec.agg))
        if spec.show_row_totals and col_cols:
            tot_row.append(_aggregate(grand_nums, grand_cnt, spec.agg))
        out_rows.append(tuple(tot_row))

    return PivotResult(
        headers=tuple(headers),
        rows=tuple(out_rows),
        row_field_count=max(1, len(row_cols)),
        agg=spec.agg,
        value_field=spec.value_field,
    )


def pivot_to_sheet(
    result: PivotResult,
    name: str = "PivotTable",
    *,
    header_bg: str = "",
    total_bg: str = "",
) -> Sheet:
    """Materialize a :class:`PivotResult` into a styled :class:`Sheet`."""
    sheet = Sheet(name=name[:31] or "PivotTable")
    hdr_fmt = CellFormat(bold=True, bg_color=header_bg, align="center")
    tot_fmt = CellFormat(bold=True, bg_color=total_bg)
    edits = []
    for c, h in enumerate(result.headers):
        edits.append((0, c, cell_from_raw(h, fmt=hdr_fmt)))
    n_rows = len(result.rows)
    for r_idx, row in enumerate(result.rows):
        is_total = r_idx == n_rows - 1 and row and row[0] == "Grand Total"
        for c_idx, val in enumerate(row):
            raw = (
                str(int(val))
                if isinstance(val, float) and val.is_integer()
                else (f"{val:.6g}" if isinstance(val, float) else str(val))
            )
            fmt = tot_fmt if is_total else CellFormat()
            edits.append((r_idx + 1, c_idx, cell_from_raw(raw, fmt=fmt)))
    sheet.apply_bulk(edits)
    sheet.frozen_rows = 1
    return sheet
