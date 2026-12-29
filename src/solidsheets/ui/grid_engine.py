"""Spreadsheet grid interaction engine: SelectionGlide, smart AutoFill, edge jumps, and overlays."""

from __future__ import annotations

import os
import re
from datetime import date, timedelta
from time import monotonic

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen

from solidsheets.core.selection import Rect, cell_to_a1, col_to_letters, letters_to_col
from solidsheets.ui.theme import ThemeTokens

GLIDE_SECS = 0.14
_OFFSCREEN_SLACK = 48.0

_A1_REF_RE = re.compile(
    r"(?:'[^']+'!|[A-Za-z0-9_]+!)?(\$?)([A-Za-z]{1,3})(\$?)([1-9][0-9]*)"
    r"(?::(\$?)([A-Za-z]{1,3})(\$?)([1-9][0-9]*))?"
)
_SINGLE_REF_RE = re.compile(r"(\$?)([A-Za-z]{1,3})(\$?)([1-9][0-9]*)")
_TRAILING_INT_RE = re.compile(r"^(.*?)(\d+)$")
_ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")

_CYCLIC_LISTS: tuple[tuple[str, ...], ...] = (
    ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
    ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
    ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"),
    ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
    ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"),
    ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"),
    ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"),
    ("Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"),
)


def _is_offscreen() -> bool:
    return os.environ.get("QT_QPA_PLATFORM", "").lower() == "offscreen"


def _ease_out_cubic(t: float) -> float:
    r = 1.0 - max(0.0, min(1.0, t))
    return 1.0 - r * r * r * r


class SelectionGlide:
    """Time-based cubic ease-out glide for the active selection bounding box and Fill Handle."""

    def __init__(self) -> None:
        self._last_key: tuple[int, Rect] | None = None
        self._drawn: QRectF = QRectF()
        self._offset: list[float] = [0.0, 0.0, 0.0, 0.0]
        self._started: float = 0.0
        self._gliding: bool = False

    def reset(self) -> None:
        self._last_key = None
        self._offset = [0.0, 0.0, 0.0, 0.0]
        self._gliding = False

    def frame(
        self,
        sheet_index: int,
        sel_rect: Rect,
        target: QRectF,
        viewport: QRectF,
        *,
        animate: bool = True,
        now: float | None = None,
    ) -> QRectF:
        ts = monotonic() if now is None else now
        key = (sheet_index, sel_rect)
        if self._last_key != key:
            same_sheet = self._last_key is not None and self._last_key[0] == sheet_index
            if same_sheet and not self._drawn.isNull():
                seen = viewport.adjusted(
                    -_OFFSCREEN_SLACK, -_OFFSCREEN_SLACK, _OFFSCREEN_SLACK, _OFFSCREEN_SLACK
                )
                if seen.intersects(self._drawn) and seen.intersects(target):
                    lx = max(1.0, viewport.width())
                    ly = max(1.0, viewport.height())
                    self._offset = [
                        max(-lx, min(lx, self._drawn.left() - target.left())),
                        max(-ly, min(ly, self._drawn.top() - target.top())),
                        max(-lx, min(lx, self._drawn.right() - target.right())),
                        max(-ly, min(ly, self._drawn.bottom() - target.bottom())),
                    ]
                else:
                    self._offset = [0.0, 0.0, 0.0, 0.0]
            else:
                self._offset = [0.0, 0.0, 0.0, 0.0]
            self._started = ts
            self._last_key = key

        if not animate or _is_offscreen():
            self._offset = [0.0, 0.0, 0.0, 0.0]

        progress = (ts - self._started) / GLIDE_SECS if GLIDE_SECS > 0 else 1.0
        self._gliding = any(abs(o) > 0.25 for o in self._offset) and 0.0 <= progress < 1.0
        left = (1.0 - _ease_out_cubic(progress)) if self._gliding else 0.0
        l_off, t_off, r_off, b_off = (o * left for o in self._offset)
        self._drawn = QRectF(
            target.left() + l_off,
            target.top() + t_off,
            max(1.0, target.width() + r_off - l_off),
            max(1.0, target.height() + b_off - t_off),
        )
        return self._drawn

    @property
    def is_gliding(self) -> bool:
        return self._gliding


def _split_formula_segments(formula: str) -> list[tuple[bool, str]]:
    """Split a formula into `(is_string_literal, text)` segments."""
    out: list[tuple[bool, str]] = []
    buf: list[str] = []
    in_str = False
    i = 0
    while i < len(formula):
        ch = formula[i]
        if ch == '"':
            if in_str:
                buf.append(ch)
                if i + 1 < len(formula) and formula[i + 1] == '"':
                    buf.append('"')
                    i += 2
                    continue
                out.append((True, "".join(buf)))
                buf = []
                in_str = False
            else:
                if buf:
                    out.append((False, "".join(buf)))
                    buf = []
                buf.append(ch)
                in_str = True
        else:
            buf.append(ch)
        i += 1
    if buf:
        out.append((in_str, "".join(buf)))
    return out


def shift_formula_refs(formula: str, d_row: int, d_col: int) -> str:
    """Shift relative A1 cell references in `formula` by `(d_row, d_col)`, respecting `$` locks."""
    if not formula.startswith("=") or (d_row == 0 and d_col == 0):
        return formula

    def _replace(m: re.Match[str]) -> str:
        c_abs, col_lbl, r_abs, row_str = m.groups()
        col = letters_to_col(col_lbl)
        row = int(row_str) - 1
        if not c_abs:
            col = max(0, col + d_col)
        if not r_abs:
            row = max(0, row + d_row)
        return f"{c_abs}{col_to_letters(col)}{r_abs}{row + 1}"

    parts: list[str] = []
    for is_str, seg in _split_formula_segments(formula):
        parts.append(seg if is_str else _SINGLE_REF_RE.sub(_replace, seg))
    return "".join(parts)


def extract_formula_ranges(formula: str) -> list[Rect]:
    """Extract all current-sheet cell/range references from a formula for live colored outlines."""
    if not formula.startswith("="):
        return []
    ranges: list[Rect] = []
    for is_str, seg in _split_formula_segments(formula):
        if is_str:
            continue
        for m in _A1_REF_RE.finditer(seg):
            token = m.group(0)
            if "!" in token:
                continue
            _, c1_lbl, _, r1_str, _, c2_lbl, _, r2_str = m.groups()
            r1 = int(r1_str) - 1
            c1 = letters_to_col(c1_lbl)
            if c2_lbl and r2_str:
                r2 = int(r2_str) - 1
                c2 = letters_to_col(c2_lbl)
            else:
                r2, c2 = r1, c1
            if r1 >= 0 and c1 >= 0 and r2 >= 0 and c2 >= 0:
                ranges.append(Rect(r1, c1, r2, c2).normalized())
    return ranges


def _parse_number(raw: str) -> float | None:
    s = raw.strip()
    if not s or s.startswith("="):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _format_number(val: float) -> str:
    if abs(val - round(val)) < 1e-9:
        return str(int(round(val)))
    return f"{val:.6f}".rstrip("0").rstrip(".")


def _parse_iso_date(raw: str) -> date | None:
    m = _ISO_DATE_RE.match(raw.strip())
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def _match_cyclic_series(source: list[str], count: int, reverse: bool = False) -> list[str] | None:
    if not source:
        return None
    lows = [s.strip().casefold() for s in source]
    for cycle in _CYCLIC_LISTS:
        cycle_low = [item.casefold() for item in cycle]
        if not all(v in cycle_low for v in lows):
            continue
        idxs = [cycle_low.index(v) for v in lows]
        if len(idxs) >= 2:
            step = (idxs[1] - idxs[0]) % len(cycle)
            if step == 0:
                step = 1
        else:
            step = -1 if reverse else 1
        sample = source[0].strip()
        is_upper = sample.isupper()
        is_lower = sample.islower()
        out: list[str] = []
        base = idxs[-1] if not reverse else idxs[0]
        for i in range(1, count + 1):
            val = cycle[(base + step * i) % len(cycle)]
            if is_upper:
                val = val.upper()
            elif is_lower:
                val = val.lower()
            out.append(val)
        return out
    return None


def generate_fill_series(
    source_raws: list[str],
    count: int,
    *,
    step_row: int = 1,
    step_col: int = 0,
    reverse: bool = False,
    force_increment: bool = False,
) -> list[str]:
    """Generate `count` auto-filled cell strings from `source_raws` along `(step_row, step_col)`."""
    if count <= 0 or not source_raws:
        return []
    n = len(source_raws)
    sign = -1 if reverse else 1

    # 1. Formulas: shift relative references cleanly
    if all(s.startswith("=") for s in source_raws):
        out: list[str] = []
        for i in range(count):
            src_idx = (n - 1 - (i % n)) if reverse else (i % n)
            delta = (i + 1) if n == 1 else ((i // n) + 1) * n
            out.append(
                shift_formula_refs(
                    source_raws[src_idx],
                    step_row * sign * delta,
                    step_col * sign * delta,
                )
            )
        return out

    # 2. ISO dates
    dates = [_parse_iso_date(s) for s in source_raws]
    if all(d is not None for d in dates):
        valid_dates = [d for d in dates if d is not None]
        if len(valid_dates) >= 2:
            step_days = (valid_dates[-1] - valid_dates[0]).days // max(1, len(valid_dates) - 1)
            if step_days == 0:
                step_days = sign
        else:
            step_days = sign
        anchor = valid_dates[0] if reverse else valid_dates[-1]
        return [(anchor + timedelta(days=step_days * (i + 1))).isoformat() for i in range(count)]

    # 3. Numeric linear series (2+ numbers or single number with Ctrl held)
    nums = [_parse_number(s) for s in source_raws]
    if all(v is not None for v in nums):
        valid_nums = [v for v in nums if v is not None]
        if len(valid_nums) >= 2:
            step = (valid_nums[-1] - valid_nums[0]) / (len(valid_nums) - 1)
            anchor = valid_nums[0] if reverse else valid_nums[-1]
            delta = -step if reverse else step
            return [_format_number(anchor + delta * (i + 1)) for i in range(count)]
        if force_increment:
            anchor = valid_nums[0]
            return [_format_number(anchor + sign * (i + 1)) for i in range(count)]
        return [source_raws[0]] * count

    # 4. Weekday / Month cyclic series (EN & TR)
    cyclic = _match_cyclic_series(source_raws, count, reverse=reverse)
    if cyclic is not None:
        return cyclic

    # 5. Text with trailing integer (e.g. "Item 1", "Kategori 1", "Q1")
    matches = [_TRAILING_INT_RE.match(s) for s in source_raws]
    if all(m is not None for m in matches):
        prefixes = [m.group(1) for m in matches if m is not None]
        num_strs = [m.group(2) for m in matches if m is not None]
        if len(set(prefixes)) == 1 and prefixes[0]:
            ints = [int(x) for x in num_strs]
            pad = len(num_strs[0]) if num_strs[0].startswith("0") and len(num_strs[0]) > 1 else 0
            if len(ints) >= 2:
                step = (ints[-1] - ints[0]) // max(1, len(ints) - 1)
                if step == 0:
                    step = 1
                anchor = ints[0] if reverse else ints[-1]
                delta = -step if reverse else step
            else:
                anchor = ints[0]
                delta = sign
            out_pref: list[str] = []
            for i in range(count):
                nxt = max(0, anchor + delta * (i + 1))
                num_fmt = str(nxt).zfill(pad) if pad else str(nxt)
                out_pref.append(f"{prefixes[0]}{num_fmt}")
            return out_pref

    # 6. Fallback: cycle values
    return [source_raws[i % n] for i in range(count)]


def find_data_edge(sheet, row: int, col: int, d_row: int, d_col: int) -> tuple[int, int]:
    """Spreadsheet Ctrl+Arrow jump to contiguous data edge or next non-empty cell."""
    max_r = sheet.row_count - 1
    max_c = sheet.col_count - 1
    used_r, used_c = sheet.used_bounds()

    def _has_val(r: int, c: int) -> bool:
        return bool(sheet.raw_at(r, c))

    nr, nc = row + d_row, col + d_col
    if not (0 <= nr <= max_r and 0 <= nc <= max_c):
        return row, col

    cur_filled = _has_val(row, col)
    next_filled = _has_val(nr, nc)

    if cur_filled and next_filled:
        r, c = nr, nc
        while True:
            tr, tc = r + d_row, c + d_col
            if not (0 <= tr <= max_r and 0 <= tc <= max_c) or not _has_val(tr, tc):
                return r, c
            r, c = tr, tc

    # Otherwise scan forward until next filled cell (clamped to used bounds if scanning down/right)
    limit_r = max(used_r, row + 1) if d_row > 0 else 0
    limit_c = max(used_c, col + 1) if d_col > 0 else 0
    r, c = nr, nc
    while 0 <= r <= max_r and 0 <= c <= max_c:
        if _has_val(r, c):
            return r, c
        if d_row > 0 and r >= min(max_r, max(used_r - 1, 0)):
            return (max_r if r >= used_r else min(max_r, max(used_r - 1, 0))), c
        if d_col > 0 and c >= min(max_c, max(used_c - 1, 0)):
            return r, (max_c if c >= used_c else min(max_c, max(used_c - 1, 0)))
        if d_row < 0 and r == 0:
            return 0, c
        if d_col < 0 and c == 0:
            return r, 0
        if d_row > 0 and r > limit_r:
            return max_r, c
        if d_col > 0 and c > limit_c:
            return r, max_c
        r += d_row
        c += d_col
    return max(0, min(max_r, r - d_row)), max(0, min(max_c, c - d_col))


def format_range_a1(rect: Rect) -> str:
    norm = rect.normalized()
    tl = cell_to_a1(norm.top, norm.left)
    if norm.top == norm.bottom and norm.left == norm.right:
        return tl
    return f"{tl}:{cell_to_a1(norm.bottom, norm.right)}"


def fill_handle_rect(sel_box: QRectF) -> QRectF:
    """Return the visual 6x6 bottom-right Fill Handle rectangle."""
    return QRectF(sel_box.right() - 3.0, sel_box.bottom() - 3.0, 6.0, 6.0)


def hit_test_selection(pos_x: float, pos_y: float, sel_box: QRectF) -> str:
    """Return `'fill'`, `'move'`, or `'none'` for a pointer position relative to `sel_box`."""
    if sel_box.isNull():
        return "none"
    handle_hit = QRectF(sel_box.right() - 6.0, sel_box.bottom() - 6.0, 12.0, 12.0)
    if handle_hit.contains(pos_x, pos_y):
        return "fill"
    outer = sel_box.adjusted(-4.0, -4.0, 4.0, 4.0)
    inner = sel_box.adjusted(4.0, 4.0, -4.0, -4.0)
    if outer.contains(pos_x, pos_y) and not inner.contains(pos_x, pos_y):
        return "move"
    return "none"


def paint_grid_overlays(
    painter: QPainter,
    *,
    tokens: ThemeTokens,
    chrome_tokens: ThemeTokens,
    sel_box: QRectF | None,
    fill_preview: QRectF | None = None,
    move_preview: QRectF | None = None,
    copy_ants: QRectF | None = None,
    ants_phase: float = 0.0,
    formula_ref_boxes: list[QRectF] | None = None,
    is_editing: bool = False,
) -> None:
    """Paint unified spreadsheet selection box, Fill Handle, marching ants, drag previews, and formula refs."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)

    # 1. Live colored formula reference boxes
    if formula_ref_boxes:
        pal = chrome_tokens.ref_palette
        for idx, rbox in enumerate(formula_ref_boxes):
            if rbox.isNull():
                continue
            col = QColor(pal[idx % len(pal)])
            fill_c = QColor(col)
            fill_c.setAlpha(24)
            painter.fillRect(rbox, fill_c)
            pen = QPen(col, 1.8, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(rbox.adjusted(0.5, 0.5, -0.5, -0.5))

    # 2. Animated marching ants around copied/cut range
    if copy_ants is not None and not copy_ants.isNull():
        ants_pen = QPen(QColor(chrome_tokens.sel_border), 2.0)
        ants_pen.setDashPattern([4.0, 3.0])
        ants_pen.setDashOffset(ants_phase)
        painter.setPen(ants_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(copy_ants.adjusted(1.0, 1.0, -1.0, -1.0))

    # 3. Unified outer selection bounding border + bottom-right Fill Handle
    if sel_box is not None and not sel_box.isNull():
        border_col = QColor(chrome_tokens.sel_border)
        pen = QPen(border_col, 2.0)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        box = sel_box.adjusted(1.0, 1.0, -1.0, -1.0)
        painter.drawRect(box)
        if not is_editing:
            fh = fill_handle_rect(box)
            painter.setPen(QPen(QColor(tokens.base), 1.0))
            painter.setBrush(border_col)
            painter.drawRect(fh)

    # 4. Fill Handle drag or Border Move drag dashed preview rectangle
    for preview in (fill_preview, move_preview):
        if preview is not None and not preview.isNull():
            p_col = QColor(chrome_tokens.sel_border)
            tint = QColor(chrome_tokens.selection_bg)
            tint.setAlpha(45)
            painter.fillRect(preview, tint)
            p_pen = QPen(p_col, 2.0, Qt.PenStyle.DashLine)
            painter.setPen(p_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(preview.adjusted(1.0, 1.0, -1.0, -1.0))

    painter.restore()
