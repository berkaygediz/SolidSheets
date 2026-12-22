"""Qt-free descriptive statistics, frequency tables, and Pearson correlation matrix."""

from __future__ import annotations

import math
import statistics
from collections import Counter
from dataclasses import dataclass

try:
    import numpy as np
except ImportError:
    np = None  # type: ignore[assignment]

from solidsheets.core.selection import Rect, col_to_letters
from solidsheets.core.sheet import Sheet


@dataclass(frozen=True, slots=True)
class ColumnStats:
    """Summary statistics for a single spreadsheet column."""

    name: str
    count: int
    missing: int
    mean: float
    median: float
    std: float
    variance: float
    minimum: float
    maximum: float
    q1: float
    q3: float
    iqr: float
    skewness: float | None


def _parse_num(sheet: Sheet, row: int, col: int, decimal_mode: str = "auto") -> float | None:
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


def _detect_header_offset(sheet: Sheet, rect: Rect, decimal_mode: str) -> int:
    """Return 1 when `rect.top` looks like column headers rather than numeric data."""
    if rect.row_count < 2:
        return 0
    top_nums = sum(
        1
        for c in range(rect.left, rect.right + 1)
        if _parse_num(sheet, rect.top, c, decimal_mode) is not None
    )
    top_texts = sum(
        1
        for c in range(rect.left, rect.right + 1)
        if sheet.display_at(rect.top, c).strip()
    )
    return 1 if top_texts > 0 and top_nums == 0 else 0


def _col_header(sheet: Sheet, rect: Rect, col: int, has_header: bool) -> str:
    if has_header:
        txt = sheet.display_at(rect.top, col).strip()
        if txt:
            return txt
    return f"Col {col_to_letters(col)}"


def _percentile(sorted_vals: list[float], pct: float) -> float:
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = math.floor(k)
    hi = min(len(sorted_vals) - 1, math.ceil(k))
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo)


def describe_selection(
    sheet: Sheet,
    rect: Rect,
    decimal_mode: str = "auto",
) -> list[ColumnStats]:
    """Compute descriptive statistics for each numeric column inside `rect`."""
    norm = rect.normalized()
    offset = _detect_header_offset(sheet, norm, decimal_mode)
    start_row = norm.top + offset
    results: list[ColumnStats] = []

    for col in range(norm.left, norm.right + 1):
        nums: list[float] = []
        missing = 0
        for row in range(start_row, norm.bottom + 1):
            v = _parse_num(sheet, row, col, decimal_mode)
            if v is not None:
                nums.append(v)
            else:
                missing += 1
        if not nums:
            continue
        if np is not None:
            arr = np.asarray(nums, dtype=float)
            n = arr.size
            mean = float(np.mean(arr))
            median = float(np.median(arr))
            var = float(np.var(arr, ddof=1)) if n > 1 else 0.0
            std = math.sqrt(var)
            q1, q3 = (float(x) for x in np.percentile(arr, [25.0, 75.0]))
            skew = float(np.mean(((arr - mean) / std) ** 3)) if n > 2 and std > 0.0 else None
            mn, mx = float(np.min(arr)), float(np.max(arr))
        else:
            s_vals = sorted(nums)
            n = len(s_vals)
            mean = sum(s_vals) / n
            median = float(statistics.median(s_vals))
            var = float(statistics.variance(s_vals)) if n > 1 else 0.0
            std = math.sqrt(var)
            q1, q3 = _percentile(s_vals, 25.0), _percentile(s_vals, 75.0)
            skew = (sum(((x - mean) / std) ** 3 for x in s_vals) / n) if n > 2 and std > 0.0 else None
            mn, mx = s_vals[0], s_vals[-1]
        results.append(
            ColumnStats(
                name=_col_header(sheet, norm, col, offset == 1),
                count=n,
                missing=missing,
                mean=mean,
                median=median,
                std=std,
                variance=var,
                minimum=mn,
                maximum=mx,
                q1=q1,
                q3=q3,
                iqr=q3 - q1,
                skewness=skew,
            )
        )
    return results


def frequency_table(
    sheet: Sheet,
    rect: Rect,
    col: int,
) -> list[tuple[str, int, float, float]]:
    """Return `(value, count, pct, cum_pct)` rows for column `col` inside `rect`."""
    norm = rect.normalized()
    if col < norm.left or col > norm.right:
        return []
    offset = _detect_header_offset(sheet, norm, "auto")
    counts: Counter[str] = Counter()
    total = 0
    for r in range(norm.top + offset, norm.bottom + 1):
        txt = sheet.display_at(r, col).strip()
        if txt:
            counts[txt] += 1
            total += 1
    if total == 0:
        return []
    ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    out: list[tuple[str, int, float, float]] = []
    cum = 0.0
    for val, cnt in ordered:
        pct = (cnt / total) * 100.0
        cum += pct
        out.append((val, cnt, pct, min(100.0, cum)))
    return out


def correlation_matrix(
    sheet: Sheet,
    rect: Rect,
    decimal_mode: str = "auto",
) -> tuple[list[str], list[list[float | None]]]:
    """Compute pairwise Pearson correlation matrix across numeric columns in `rect`."""
    norm = rect.normalized()
    offset = _detect_header_offset(sheet, norm, decimal_mode)
    start_row = norm.top + offset

    cols_data: list[tuple[str, list[float | None]]] = []
    for col in range(norm.left, norm.right + 1):
        vals = [_parse_num(sheet, r, col, decimal_mode) for r in range(start_row, norm.bottom + 1)]
        if sum(1 for v in vals if v is not None) >= 2:
            cols_data.append((_col_header(sheet, norm, col, offset == 1), vals))

    names = [name for name, _ in cols_data]
    m = len(cols_data)
    matrix: list[list[float | None]] = [[None] * m for _ in range(m)]
    for i in range(m):
        matrix[i][i] = 1.0
        for j in range(i + 1, m):
            xs: list[float] = []
            ys: list[float] = []
            for a, b in zip(cols_data[i][1], cols_data[j][1], strict=True):
                if a is not None and b is not None:
                    xs.append(a)
                    ys.append(b)
            corr: float | None = None
            if len(xs) >= 2:
                if np is not None:
                    xa = np.asarray(xs, dtype=float)
                    ya = np.asarray(ys, dtype=float)
                    sx, sy = float(np.std(xa)), float(np.std(ya))
                    if sx > 0.0 and sy > 0.0:
                        corr = float(np.corrcoef(xa, ya)[0, 1])
                else:
                    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
                    dx = [x - mx for x in xs]
                    dy = [y - my for y in ys]
                    denom = math.sqrt(sum(a * a for a in dx) * sum(b * b for b in dy))
                    if denom > 0.0:
                        corr = sum(a * b for a, b in zip(dx, dy, strict=True)) / denom
            matrix[i][j] = corr
            matrix[j][i] = corr
    return names, matrix
