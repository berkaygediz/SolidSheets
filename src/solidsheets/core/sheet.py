"""Sparse Sheet storage with packed coordinates and bulk mutations."""

from __future__ import annotations

import gc
from collections.abc import Iterable, Iterator, Sequence

from solidsheets.core.cell import EMPTY_CELL, Cell, CellValue, coerce_scalar
from solidsheets.core.formatting import DEFAULT_FORMAT, CellFormat, format_value
from solidsheets.core.selection import Rect

DEFAULT_ROWS = 60
DEFAULT_COLS = 20

# Pack (row, col) into one int key to avoid allocating a 2-tuple per populated cell.
_COL_SHIFT = 20
_COL_MASK = (1 << _COL_SHIFT) - 1


def _pack(row: int, col: int) -> int:
    return (row << _COL_SHIFT) | col


def _unpack(key: int) -> tuple[int, int]:
    return key >> _COL_SHIFT, key & _COL_MASK


class Sheet:
    """Sparse, Qt-free spreadsheet grid storing only non-default cells."""

    def __init__(
        self,
        name: str = "Sheet1",
        row_count: int = DEFAULT_ROWS,
        col_count: int = DEFAULT_COLS,
    ) -> None:
        self.name = name
        self.row_count = max(1, row_count)
        self.col_count = max(1, col_count)
        self._raw: dict[int, str] = {}
        self._values: dict[int, CellValue] = {}
        self._errors: dict[int, str] = {}
        self._formats: dict[int, CellFormat] = {}
        self._formula_keys: set[int] = set()
        self.col_widths: dict[int, int] = {}
        self.row_heights: dict[int, int] = {}
        self.hidden_rows: set[int] = set()
        self.hidden_cols: set[int] = set()
        self.merged_ranges: list[Rect] = []
        self.frozen_rows: int = 0
        self.frozen_cols: int = 0
        self.validation_rules: dict[tuple[int, int], object] = {}
        self.cell_comments: dict[tuple[int, int], str] = {}
        self.protected: bool = False
        self.show_formulas: bool = False

    def merge_at(self, row: int, col: int) -> Rect | None:
        """Return the merged range containing `(row, col)`, if any."""
        for mr in self.merged_ranges:
            if mr.top <= row <= mr.bottom and mr.left <= col <= mr.right:
                return mr
        return None

    def merge_range(self, rect: Rect) -> bool:
        """Merge all cells inside `rect`, removing any overlapping merges."""
        norm = rect.normalized()
        if norm.top == norm.bottom and norm.left == norm.right:
            return False
        self.unmerge_range(norm)
        self.merged_ranges.append(norm)
        return True

    def unmerge_range(self, rect: Rect) -> bool:
        """Remove any merged ranges overlapping `rect`."""
        norm = rect.normalized()
        before = len(self.merged_ranges)
        self.merged_ranges = [
            mr
            for mr in self.merged_ranges
            if mr.bottom < norm.top
            or mr.top > norm.bottom
            or mr.right < norm.left
            or mr.left > norm.right
        ]
        return len(self.merged_ranges) != before

    def ensure_bounds(self, row: int, col: int) -> None:
        """Grow row_count/col_count when coordinates exceed current bounds."""
        if row >= self.row_count:
            self.row_count = row + 1
        if col >= self.col_count:
            self.col_count = col + 1

    # ------------------------------------------------------------ cell access
    def get(self, row: int, col: int) -> Cell:
        """Return an immutable Cell snapshot; returns EMPTY_CELL when absent."""
        if row < 0 or col < 0:
            return EMPTY_CELL
        key = _pack(row, col)
        raw = self._raw.get(key)
        fmt = self._formats.get(key, DEFAULT_FORMAT)
        err = self._errors.get(key)
        if raw is None and err is None and fmt is DEFAULT_FORMAT:
            return EMPTY_CELL
        val = self._values.get(key)
        return Cell(raw=raw or "", value=val, error=err, fmt=fmt)

    def raw_at(self, row: int, col: int) -> str:
        if row < 0 or col < 0:
            return ""
        return self._raw.get(_pack(row, col), "")

    def value_at(self, row: int, col: int) -> CellValue:
        if row < 0 or col < 0:
            return None
        return self._values.get(_pack(row, col))

    def error_at(self, row: int, col: int) -> str | None:
        if row < 0 or col < 0:
            return None
        return self._errors.get(_pack(row, col))

    def format_at(self, row: int, col: int) -> CellFormat:
        if row < 0 or col < 0:
            return DEFAULT_FORMAT
        return self._formats.get(_pack(row, col), DEFAULT_FORMAT)

    def display_at(self, row: int, col: int) -> str:
        if row < 0 or col < 0:
            return ""
        key = _pack(row, col)
        err = self._errors.get(key)
        if err is not None:
            return err
        raw = self._raw.get(key)
        if not raw:
            return ""
        if self.show_formulas and raw.startswith("="):
            return raw
        val = self._values.get(key)
        if val is None:
            return "" if raw.startswith("=") else raw
        fmt = self._formats.get(key, DEFAULT_FORMAT)
        if fmt is DEFAULT_FORMAT and isinstance(val, str):
            return val
        return format_value(val, fmt)

    def set(self, row: int, col: int, cell: Cell) -> None:
        """Write a Cell into sparse storage and expand bounds if needed."""
        if row < 0 or col < 0:
            raise ValueError(f"Negative cell coordinates: ({row}, {col})")
        self.ensure_bounds(row, col)
        key = _pack(row, col)
        if cell.is_empty:
            self._raw.pop(key, None)
            self._values.pop(key, None)
            self._errors.pop(key, None)
            self._formats.pop(key, None)
            self._formula_keys.discard(key)
            return

        if cell.raw == "":
            self._raw.pop(key, None)
            self._values.pop(key, None)
            self._formula_keys.discard(key)
        else:
            self._raw[key] = cell.raw
            if cell.raw.startswith("="):
                self._formula_keys.add(key)
            else:
                self._formula_keys.discard(key)
            if cell.value is not None:
                self._values[key] = cell.value
            elif not cell.raw.startswith("="):
                self._values[key] = coerce_scalar(cell.raw)
            else:
                self._values.pop(key, None)

        if cell.error is None:
            self._errors.pop(key, None)
        else:
            self._errors[key] = cell.error

        if cell.fmt.is_default():
            self._formats.pop(key, None)
        else:
            self._formats[key] = cell.fmt

    def set_eval_result(self, row: int, col: int, value: CellValue, error: str | None) -> None:
        """Update the evaluated value/error of a formula cell without altering raw text."""
        key = (row << _COL_SHIFT) | col
        if error is not None:
            self._errors[key] = error
            if self._values:
                self._values.pop(key, None)
        else:
            if self._errors:
                self._errors.pop(key, None)
            if value is not None:
                self._values[key] = value
            elif self._values:
                self._values.pop(key, None)

    # ------------------------------------------------------------ bulk & load
    def apply_bulk(self, edits: Iterable[tuple[int, int, Cell]]) -> Rect | None:
        """Apply many cell writes in one pass and return the affected bounding Rect."""
        min_r = 1 << 30
        min_c = 1 << 30
        max_r = -1
        max_c = -1
        for row, col, cell in edits:
            self.set(row, col, cell)
            if row < min_r:
                min_r = row
            if col < min_c:
                min_c = col
            if row > max_r:
                max_r = row
            if col > max_c:
                max_c = col
        if max_r < 0:
            return None
        return Rect(min_r, min_c, max_r, max_c)

    def load_rows(self, rows: Iterable[Sequence[str]], clear: bool = True) -> None:
        """Fast bulk loader from string rows (used by CSV/SSFS/XLSX/Bridge)."""
        if clear:
            self._raw.clear()
            self._values.clear()
            self._errors.clear()
            self._formats.clear()
            self._formula_keys.clear()
        raw_d = self._raw
        val_d = self._values
        f_keys = self._formula_keys
        max_r = 0
        max_c = 0
        was_enabled = gc.isenabled()
        if was_enabled:
            gc.disable()
        try:
            for r_idx, row in enumerate(rows):
                max_r = r_idx + 1
                if len(row) > max_c:
                    max_c = len(row)
                for c_idx, text in enumerate(row):
                    if not text:
                        continue
                    key = (r_idx << _COL_SHIFT) | c_idx
                    raw_d[key] = text
                    if text.startswith("="):
                        f_keys.add(key)
                    else:
                        val_d[key] = coerce_scalar(text)
        finally:
            if was_enabled:
                gc.enable()
        self.row_count = max(DEFAULT_ROWS if clear else self.row_count, max_r)
        self.col_count = max(DEFAULT_COLS if clear else self.col_count, max_c)

    def populated_count(self) -> int:
        """Return the number of non-empty cells stored."""
        return len(self._raw)

    def formula_coords(self) -> list[tuple[int, int]]:
        """Return `(row, col)` in row-major order for every cell containing a formula."""
        return [_unpack(k) for k in sorted(self._formula_keys)]

    def iter_populated(self) -> Iterator[tuple[int, int, Cell]]:
        """Yield `(row, col, Cell)` for every non-default cell."""
        keys = set(self._raw) | set(self._formats) | set(self._errors)
        for key in sorted(keys):
            r, c = _unpack(key)
            yield r, c, self.get(r, c)

    def used_bounds(self) -> tuple[int, int]:
        """Return `(rows_used, cols_used)` covering all populated or formatted cells."""
        if not (self._raw or self._formats or self._errors):
            return 0, 0
        max_r = 0
        max_c = 0
        for cells in (self._raw, self._formats, self._errors):
            for k in cells:
                r = k >> _COL_SHIFT
                c = k & _COL_MASK
                if r + 1 > max_r:
                    max_r = r + 1
                if c + 1 > max_c:
                    max_c = c + 1
        return max_r, max_c

    def iter_rows_raw(self, trim_trailing: bool = True) -> Iterator[list[str]]:
        """Yield raw rows of the rectangle one row at a time.

        Each call yields fresh row lists. When raw cells are stored in
        ascending key order, the common case after loading a file, rows are
        streamed directly from the dictionary items without a per-cell lookup
        or a full rectangle in memory. Out-of-order edits fall back to
        ``to_rows()`` so the result stays identical to the materialised grid.
        """
        max_r, max_c = self.used_bounds() if trim_trailing else (self.row_count, self.col_count)
        if max_r == 0 or max_c == 0:
            return
        raw = self._raw
        previous = -1
        ascending = True
        for key in raw:
            if key < previous:
                ascending = False
                break
            previous = key
        if not ascending:
            yield from self.to_rows(trim_trailing=trim_trailing)
            return
        items = iter(raw.items())
        pending = next(items, None)
        for r_idx in range(max_r):
            row = [""] * max_c
            row_max = (r_idx << _COL_SHIFT) | _COL_MASK
            while pending is not None and pending[0] <= row_max:
                key, value = pending
                if (key >> _COL_SHIFT) == r_idx:
                    c_idx = key & _COL_MASK
                    if c_idx < max_c:
                        row[c_idx] = value
                pending = next(items, None)
            yield row

    def to_rows(self, trim_trailing: bool = True) -> list[list[str]]:
        """Materialise the used rectangle as a rectangular `list[list[str]]` of raw strings."""
        max_r, max_c = self.used_bounds() if trim_trailing else (self.row_count, self.col_count)
        if max_r == 0 or max_c == 0:
            return []
        rows = [[""] * max_c for _ in range(max_r)]
        for key, raw in self._raw.items():
            r = key >> _COL_SHIFT
            c = key & _COL_MASK
            if r < max_r and c < max_c:
                rows[r][c] = raw
        return rows

    # ------------------------------------------------------------ structural
    def _shift_keys(self, axis: str, start: int, delta: int, skip_before: int | None = None) -> None:
        drop_lo = start if delta < 0 else -1
        drop_hi = skip_before if skip_before is not None else start

        def transform(d: dict[int, object]) -> dict[int, object]:
            out: dict[int, object] = {}
            for k, v in d.items():
                r, c = _unpack(k)
                pos = r if axis == "row" else c
                if delta > 0:
                    if pos >= start:
                        np = pos + delta
                        out[_pack(np, c) if axis == "row" else _pack(r, np)] = v
                    else:
                        out[k] = v
                else:
                    if drop_lo <= pos < drop_hi:
                        continue
                    if pos >= drop_hi:
                        np = pos + delta
                        out[_pack(np, c) if axis == "row" else _pack(r, np)] = v
                    else:
                        out[k] = v
            return out

        self._raw = transform(self._raw)  # type: ignore[assignment]
        self._values = transform(self._values)  # type: ignore[assignment]
        self._errors = transform(self._errors)  # type: ignore[assignment]
        self._formats = transform(self._formats)  # type: ignore[assignment]
        self._formula_keys = {k for k, v in self._raw.items() if v.startswith("=")}

    def insert_rows(self, index: int, count: int = 1) -> None:
        if count <= 0 or index < 0:
            return
        self._shift_keys("row", index, count)
        self.row_count += count
        self.row_heights = {
            (r + count if r >= index else r): h for r, h in self.row_heights.items()
        }

    def delete_rows(self, index: int, count: int = 1) -> list[tuple[int, int, Cell]]:
        """Delete `count` rows starting at `index` and return deleted cells for undo."""
        if count <= 0 or index < 0 or self.row_count <= count:
            return []
        end = index + count
        snapshot: list[tuple[int, int, Cell]] = []
        keys = set(self._raw) | set(self._formats) | set(self._errors)
        for k in keys:
            r, c = _unpack(k)
            if index <= r < end:
                snapshot.append((r, c, self.get(r, c)))
        self._shift_keys("row", index, -count, skip_before=end)
        self.row_count = max(1, self.row_count - count)
        self.row_heights = {
            (r - count if r >= end else r): h
            for r, h in self.row_heights.items()
            if not (index <= r < end)
        }
        return snapshot

    def insert_cols(self, index: int, count: int = 1) -> None:
        if count <= 0 or index < 0:
            return
        self._shift_keys("col", index, count)
        self.col_count += count
        self.col_widths = {
            (c + count if c >= index else c): w for c, w in self.col_widths.items()
        }

    def delete_cols(self, index: int, count: int = 1) -> list[tuple[int, int, Cell]]:
        """Delete `count` columns starting at `index` and return deleted cells for undo."""
        if count <= 0 or index < 0 or self.col_count <= count:
            return []
        end = index + count
        snapshot: list[tuple[int, int, Cell]] = []
        keys = set(self._raw) | set(self._formats) | set(self._errors)
        for k in keys:
            r, c = _unpack(k)
            if index <= c < end:
                snapshot.append((r, c, self.get(r, c)))
        self._shift_keys("col", index, -count, skip_before=end)
        self.col_count = max(1, self.col_count - count)
        self.col_widths = {
            (c - count if c >= end else c): w
            for c, w in self.col_widths.items()
            if not (index <= c < end)
        }
        return snapshot

    def clone(self, new_name: str | None = None) -> Sheet:
        """Create an independent deep copy of this sheet."""
        copy = Sheet(new_name or self.name, self.row_count, self.col_count)
        copy._raw = dict(self._raw)
        copy._values = dict(self._values)
        copy._errors = dict(self._errors)
        copy._formats = dict(self._formats)
        copy._formula_keys = set(self._formula_keys)
        copy.col_widths = dict(self.col_widths)
        copy.row_heights = dict(self.row_heights)
        copy.hidden_rows = set(self.hidden_rows)
        copy.hidden_cols = set(self.hidden_cols)
        copy.merged_ranges = list(self.merged_ranges)
        copy.frozen_rows = self.frozen_rows
        copy.frozen_cols = self.frozen_cols
        return copy
