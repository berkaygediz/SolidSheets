"""Smart selection parser for charts: headers, multi-series, category aggregation, and X/Y pairs."""

from __future__ import annotations

import math
from collections import OrderedDict
from dataclasses import dataclass

from solidsheets.core.selection import Rect, cell_to_a1, col_to_letters
from solidsheets.core.sheet import Sheet


@dataclass(frozen=True, slots=True)
class ExtractedChartData:
    """Structured chart payload extracted from a sheet selection without row shifting."""

    series: list[tuple[str, list[float]]]
    labels: list[str]
    x_label: str
    y_label: str
    pairs: list[tuple[float, float]] | None
    aggregated: list[tuple[str, float]] | None


def parse_chart_number(sheet: Sheet, row: int, col: int, decimal_mode: str = "auto") -> float | None:
    """Extract a finite float from a cell value or formatted display string."""
    val = sheet.value_at(row, col)
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        f = float(val)
        return f if math.isfinite(f) else None

    text = sheet.display_at(row, col).strip()
    if not text:
        return None
    is_pct = text.endswith("%")
    cleaned = text.rstrip("%").strip()
    for sym in ("$", "€", "£", "₺", "¥"):
        cleaned = cleaned.replace(sym, "")
    cleaned = cleaned.strip()
    if decimal_mode == "comma" and "," in cleaned:
        cleaned = cleaned.replace(".", "").replace(",", ".")
    else:
        cleaned = cleaned.replace(",", "")
    try:
        num = float(cleaned)
    except ValueError:
        return None
    if not math.isfinite(num):
        return None
    return num / 100.0 if is_pct and "%" in text and abs(num) > 1.0 else num


def _col_is_mostly_numeric(
    sheet: Sheet, col: int, start_r: int, end_r: int, decimal_mode: str
) -> bool:
    nums = 0
    texts = 0
    for r in range(start_r, end_r + 1):
        if parse_chart_number(sheet, r, col, decimal_mode) is not None:
            nums += 1
        elif sheet.display_at(r, col).strip():
            texts += 1
    return nums > 0 and nums >= texts


def _find_left_label_col(sheet: Sheet, left_col: int, start_r: int, end_r: int, decimal_mode: str) -> int | None:
    for c in range(left_col - 1, -1, -1):
        has_text = False
        for r in range(start_r, end_r + 1):
            if parse_chart_number(sheet, r, c, decimal_mode) is None and sheet.display_at(r, c).strip():
                has_text = True
                break
        if has_text:
            return c
    return None


def extract_chart_data(
    sheet: Sheet,
    rect: Rect,
    decimal_mode: str = "auto",
) -> ExtractedChartData:
    """Extract aligned series, headers, category labels, and X/Y pairs from `rect`."""
    norm = rect.normalized()
    top, left, bottom, right = norm.top, norm.left, norm.bottom, norm.right

    # Detect header row if selection spans >= 2 rows and top row has non-numeric labels.
    has_header = False
    if bottom > top:
        top_nums = sum(1 for c in range(left, right + 1) if parse_chart_number(sheet, top, c, decimal_mode) is not None)
        top_texts = sum(1 for c in range(left, right + 1) if sheet.display_at(top, c).strip() and parse_chart_number(sheet, top, c, decimal_mode) is None)
        next_nums = sum(1 for c in range(left, right + 1) if parse_chart_number(sheet, top + 1, c, decimal_mode) is not None)
        if top_texts > top_nums and next_nums > 0:
            has_header = True

    data_top = top + 1 if has_header else top
    numeric_cols: list[int] = []
    text_cols: list[int] = []
    for c in range(left, right + 1):
        if _col_is_mostly_numeric(sheet, c, data_top, bottom, decimal_mode):
            numeric_cols.append(c)
        elif any(sheet.display_at(r, c).strip() for r in range(data_top, bottom + 1)):
            text_cols.append(c)

    if not numeric_cols:
        # Fallback: gather all finite numbers row-major if selection had mixed inline cells.
        flat: list[float] = []
        flat_labels: list[str] = []
        for r, c in norm.iter_coords():
            num = parse_chart_number(sheet, r, c, decimal_mode)
            if num is not None:
                flat.append(num)
                flat_labels.append(cell_to_a1(r, c))
        return ExtractedChartData(
            series=[("Series 1", flat)] if flat else [],
            labels=flat_labels,
            x_label="Index",
            y_label="Value",
            pairs=None,
            aggregated=None,
        )

    label_col = text_cols[0] if text_cols else _find_left_label_col(sheet, left, data_top, bottom, decimal_mode)

    def _header_name(col: int, fallback: str) -> str:
        if has_header:
            h = sheet.display_at(top, col).strip()
            if h:
                return h
        # Look 1 row above selection for column header when user selected data-only rows
        if top > 0:
            above = sheet.display_at(top - 1, col).strip()
            if above and parse_chart_number(sheet, top - 1, col, decimal_mode) is None:
                return above
        return fallback

    # Keep only rows that have at least one valid numeric value across numeric_cols.
    valid_rows: list[int] = []
    for r in range(data_top, bottom + 1):
        if any(parse_chart_number(sheet, r, c, decimal_mode) is not None for c in numeric_cols):
            valid_rows.append(r)

    labels: list[str] = []
    for r in valid_rows:
        lbl = sheet.display_at(r, label_col).strip() if label_col is not None else ""
        labels.append(lbl or f"R{r + 1}")

    series: list[tuple[str, list[float]]] = []
    for c in numeric_cols:
        name = _header_name(c, f"Col {col_to_letters(c)}")
        vals: list[float] = []
        for r in valid_rows:
            v = parse_chart_number(sheet, r, c, decimal_mode)
            vals.append(v if v is not None else float("nan"))
        series.append((name, vals))

    # Build X/Y pairs cleanly without shifting rows.
    pairs: list[tuple[float, float]] | None = None
    if len(numeric_cols) >= 2:
        p_list: list[tuple[float, float]] = []
        c0, c1 = numeric_cols[0], numeric_cols[1]
        for r in valid_rows:
            xv = parse_chart_number(sheet, r, c0, decimal_mode)
            yv = parse_chart_number(sheet, r, c1, decimal_mode)
            if xv is not None and yv is not None:
                p_list.append((xv, yv))
        pairs = p_list
    elif len(numeric_cols) == 1 and series:
        p_list = [
            (float(idx + 1), yv)
            for idx, yv in enumerate(series[0][1])
            if math.isfinite(yv)
        ]
        pairs = p_list

    # Category aggregation when labels repeat (e.g. Marketing x4, Product Dev x3)
    aggregated: list[tuple[str, float]] | None = None
    if label_col is not None and labels and len(set(labels)) < len(labels) and series:
        buckets: OrderedDict[str, float] = OrderedDict()
        for lbl, yv in zip(labels, series[0][1], strict=True):
            if math.isfinite(yv):
                buckets[lbl] = buckets.get(lbl, 0.0) + yv
        if buckets:
            aggregated = list(buckets.items())

    x_label = _header_name(label_col, "Category") if label_col is not None else "Index"
    y_label = series[0][0] if len(series) == 1 else "Value"
    if len(numeric_cols) >= 2 and pairs:
        x_label = _header_name(numeric_cols[0], "X")
        y_label = _header_name(numeric_cols[1], "Y")

    return ExtractedChartData(
        series=series,
        labels=labels,
        x_label=x_label,
        y_label=y_label,
        pairs=pairs,
        aggregated=aggregated,
    )
