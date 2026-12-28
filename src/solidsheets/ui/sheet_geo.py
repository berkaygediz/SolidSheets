"""O(log N) spreadsheet coordinate and 4-quadrant freeze-pane geometry mapper."""

from __future__ import annotations

from bisect import bisect_right

from PySide6.QtCore import QRectF

from solidsheets.core.selection import Rect
from solidsheets.core.sheet import Sheet


class _AxisIndex:
    """Prefix-sum sparse axis supporting custom sizes, hidden indices, and O(log K) lookup."""

    __slots__ = ("_default", "_count", "_overrides", "_hidden", "_keys", "_pos", "_sizes", "_total")

    def __init__(
        self,
        count: int,
        default_size: int,
        overrides: dict[int, int],
        hidden: set[int],
    ) -> None:
        self._count = max(1, count)
        self._default = max(8, default_size)
        self._overrides = overrides
        self._hidden = hidden
        special = sorted(
            idx
            for idx in (set(overrides) | hidden)
            if 0 <= idx < self._count
        )
        self._keys: list[int] = special
        self._pos: list[int] = []
        self._sizes: list[int] = []
        cur_pos = 0
        prev = 0
        for idx in special:
            cur_pos += (idx - prev) * self._default
            self._pos.append(cur_pos)
            sz = 0 if idx in hidden else max(8, int(overrides.get(idx, self._default)))
            self._sizes.append(sz)
            cur_pos += sz
            prev = idx + 1
        cur_pos += (self._count - prev) * self._default
        self._total = cur_pos

    @property
    def total(self) -> int:
        return self._total

    def size(self, index: int) -> int:
        if index < 0 or index >= self._count:
            return 0
        if index in self._hidden:
            return 0
        return max(8, int(self._overrides.get(index, self._default)))

    def offset(self, index: int) -> int:
        """Return pixel start offset of `index` from axis origin 0."""
        if index <= 0:
            return 0
        if index >= self._count:
            return self._total
        pos_i = bisect_right(self._keys, index)
        if pos_i == 0:
            return index * self._default
        k_prev = self._keys[pos_i - 1]
        if k_prev == index:
            return self._pos[pos_i - 1]
        return self._pos[pos_i - 1] + self._sizes[pos_i - 1] + (index - k_prev - 1) * self._default

    def index_at(self, px: float) -> int:
        """Return the logical index containing pixel coordinate `px` (clamped to valid bounds)."""
        if px <= 0:
            return 0
        if px >= self._total:
            return self._count - 1
        if not self._keys:
            return min(self._count - 1, max(0, int(px // self._default)))
        pos_i = bisect_right(self._pos, px)
        if pos_i == 0:
            return min(self._keys[0] - 1, max(0, int(px // self._default)))
        k_prev = self._keys[pos_i - 1]
        start = self._pos[pos_i - 1]
        sz = self._sizes[pos_i - 1]
        if px < start + sz:
            return k_prev
        rem = px - (start + sz)
        cand = k_prev + 1 + int(rem // self._default)
        if pos_i < len(self._keys) and cand >= self._keys[pos_i]:
            cand = self._keys[pos_i] - 1
        return min(self._count - 1, max(0, cand))


class SheetGeo:
    """Coordinate mapper for headers, zoom, hidden rows/cols, merges, and 4-quadrant freeze panes."""

    def __init__(self, sheet: Sheet, *, default_row_h: int = 23, default_col_w: int = 100) -> None:
        self.sheet = sheet
        self.default_row_h = max(14, default_row_h)
        self.default_col_w = max(32, default_col_w)
        self.zoom: float = 1.0
        self.row_hdr_w: int = 46
        self.col_hdr_h: int = 24
        self._filter_hidden_rows: set[int] = set()
        self._rows: _AxisIndex | None = None
        self._cols: _AxisIndex | None = None
        self.invalidate()

    def set_sheet(self, sheet: Sheet) -> None:
        self.sheet = sheet
        self.invalidate()

    def set_filter_hidden_rows(self, hidden: set[int]) -> None:
        if hidden != self._filter_hidden_rows:
            self._filter_hidden_rows = set(hidden)
            self.invalidate()

    def invalidate(self) -> None:
        self._rows = None
        self._cols = None

    def _ensure(self) -> tuple[_AxisIndex, _AxisIndex]:
        if self._rows is None or self._cols is None:
            sh = self.sheet
            s = self.zoom
            def_r = max(12, round(self.default_row_h * s))
            def_c = max(24, round(self.default_col_w * s))
            r_ovr = {r: max(12, round(h * s)) for r, h in sh.row_heights.items()}
            c_ovr = {c: max(20, round(w * s)) for c, w in sh.col_widths.items()}
            all_hidden_r = sh.hidden_rows | self._filter_hidden_rows
            self._rows = _AxisIndex(sh.row_count, def_r, r_ovr, all_hidden_r)
            self._cols = _AxisIndex(sh.col_count, def_c, c_ovr, sh.hidden_cols)
        return self._rows, self._cols

    @property
    def frozen_rows(self) -> int:
        return max(0, min(self.sheet.row_count - 1, self.sheet.frozen_rows))

    @property
    def frozen_cols(self) -> int:
        return max(0, min(self.sheet.col_count - 1, self.sheet.frozen_cols))

    def row_h(self, row: int) -> int:
        return self._ensure()[0].size(row)

    def col_w(self, col: int) -> int:
        return self._ensure()[1].size(col)

    def row_y(self, row: int) -> int:
        return self._ensure()[0].offset(row)

    def col_x(self, col: int) -> int:
        return self._ensure()[1].offset(col)

    def total_height(self) -> int:
        return self._ensure()[0].total

    def total_width(self) -> int:
        return self._ensure()[1].total

    def frozen_height(self) -> int:
        fr = self.frozen_rows
        return self.row_y(fr) if fr > 0 else 0

    def frozen_width(self) -> int:
        fc = self.frozen_cols
        return self.col_x(fc) if fc > 0 else 0

    def scrollable_origin_x(self) -> int:
        return self.row_hdr_w + self.frozen_width()

    def scrollable_origin_y(self) -> int:
        return self.col_hdr_h + self.frozen_height()

    def cell_screen_x(self, col: int, scroll_x: int) -> float:
        x = self.col_x(col)
        if col < self.frozen_cols:
            return float(self.row_hdr_w + x)
        return float(self.row_hdr_w + x - scroll_x)

    def cell_screen_y(self, row: int, scroll_y: int) -> float:
        y = self.row_y(row)
        if row < self.frozen_rows:
            return float(self.col_hdr_h + y)
        return float(self.col_hdr_h + y - scroll_y)

    def cell_rect(self, row: int, col: int, scroll_x: int, scroll_y: int) -> QRectF:
        """Return screen rect of `(row, col)` (expanded to its merge rect if merged)."""
        mr = self.sheet.merge_at(row, col)
        if mr is not None:
            return self.range_rect(mr, scroll_x, scroll_y)
        w = self.col_w(col)
        h = self.row_h(row)
        if w <= 0 or h <= 0:
            return QRectF()
        return QRectF(self.cell_screen_x(col, scroll_x), self.cell_screen_y(row, scroll_y), float(w), float(h))

    def raw_cell_rect(self, row: int, col: int, scroll_x: int, scroll_y: int) -> QRectF:
        w = self.col_w(col)
        h = self.row_h(row)
        return QRectF(self.cell_screen_x(col, scroll_x), self.cell_screen_y(row, scroll_y), float(w), float(h))

    def range_rect(self, rect: Rect, scroll_x: int, scroll_y: int) -> QRectF:
        """Return viewport bounding rect covering `rect`."""
        norm = rect.normalized()
        x0 = self.cell_screen_x(norm.left, scroll_x)
        y0 = self.cell_screen_y(norm.top, scroll_y)
        x1 = self.cell_screen_x(norm.right, scroll_x) + self.col_w(norm.right)
        y1 = self.cell_screen_y(norm.bottom, scroll_y) + self.row_h(norm.bottom)
        return QRectF(x0, y0, max(1.0, x1 - x0), max(1.0, y1 - y0))

    def visible_cols(self, scroll_x: int, vp_w: int) -> tuple[list[int], list[int]]:
        """Return `(frozen_cols, scrolled_cols)` intersecting the horizontal viewport."""
        _, cols = self._ensure()
        fc = self.frozen_cols
        frozen = [c for c in range(fc) if cols.size(c) > 0]
        body_left = max(self.frozen_width(), scroll_x)
        body_right = scroll_x + max(0, vp_w - self.row_hdr_w)
        first = max(fc, cols.index_at(body_left))
        last = min(self.sheet.col_count - 1, cols.index_at(body_right) + 1)
        scrolled = [c for c in range(first, last + 1) if cols.size(c) > 0]
        return frozen, scrolled

    def visible_rows(self, scroll_y: int, vp_h: int) -> tuple[list[int], list[int]]:
        """Return `(frozen_rows, scrolled_rows)` intersecting the vertical viewport."""
        rows, _ = self._ensure()
        fr = self.frozen_rows
        frozen = [r for r in range(fr) if rows.size(r) > 0]
        body_top = max(self.frozen_height(), scroll_y)
        body_bottom = scroll_y + max(0, vp_h - self.col_hdr_h)
        first = max(fr, rows.index_at(body_top))
        last = min(self.sheet.row_count - 1, rows.index_at(body_bottom) + 1)
        scrolled = [r for r in range(first, last + 1) if rows.size(r) > 0]
        return frozen, scrolled

    def col_at_screen_x(self, sx: float, scroll_x: int) -> int:
        _, cols = self._ensure()
        fw = self.frozen_width()
        rel = sx - self.row_hdr_w
        if rel < fw and self.frozen_cols > 0:
            return min(self.frozen_cols - 1, cols.index_at(max(0.0, rel)))
        return cols.index_at(max(float(fw), rel + scroll_x))

    def row_at_screen_y(self, sy: float, scroll_y: int) -> int:
        rows, _ = self._ensure()
        fh = self.frozen_height()
        rel = sy - self.col_hdr_h
        if rel < fh and self.frozen_rows > 0:
            return min(self.frozen_rows - 1, rows.index_at(max(0.0, rel)))
        return rows.index_at(max(float(fh), rel + scroll_y))

    def hit_test(
        self,
        sx: float,
        sy: float,
        scroll_x: int,
        scroll_y: int,
    ) -> tuple[str, int, int]:
        """Classify a viewport point into `(zone, row, col)`.

        Zones: `'corner'`, `'col_resize'`, `'col_hdr'`, `'row_resize'`, `'row_hdr'`, `'cell'`.
        """
        if sx < self.row_hdr_w and sy < self.col_hdr_h:
            return ("corner", -1, -1)
        if sy < self.col_hdr_h:
            c = self.col_at_screen_x(sx, scroll_x)
            right_edge = self.cell_screen_x(c, scroll_x) + self.col_w(c)
            if abs(sx - right_edge) <= 4.5:
                return ("col_resize", -1, c)
            if c > 0:
                left_edge = self.cell_screen_x(c, scroll_x)
                if abs(sx - left_edge) <= 4.5:
                    return ("col_resize", -1, c - 1)
            return ("col_hdr", -1, c)
        if sx < self.row_hdr_w:
            r = self.row_at_screen_y(sy, scroll_y)
            bot_edge = self.cell_screen_y(r, scroll_y) + self.row_h(r)
            if abs(sy - bot_edge) <= 4.5:
                return ("row_resize", r, -1)
            if r > 0:
                top_edge = self.cell_screen_y(r, scroll_y)
                if abs(sy - top_edge) <= 4.5:
                    return ("row_resize", r - 1, -1)
            return ("row_hdr", r, -1)
        r = self.row_at_screen_y(sy, scroll_y)
        c = self.col_at_screen_x(sx, scroll_x)
        mr = self.sheet.merge_at(r, c)
        if mr is not None:
            return ("cell", mr.top, mr.left)
        return ("cell", r, c)
