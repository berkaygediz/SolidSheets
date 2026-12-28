"""Pure-stdlib XLSX reader and writer backed by unified_libs.xlsx."""

from __future__ import annotations

import datetime
import threading

from unified_libs.numfmt import is_date_format
from unified_libs.sheet import (
    Cell as UlCell,
)
from unified_libs.sheet import (
    CellStyle as UlCellStyle,
)
from unified_libs.sheet import (
    Sheet as UlSheet,
)
from unified_libs.sheet import (
    Workbook as UlWorkbook,
)
from unified_libs.sheet import (
    serial_to_datetime,
)
from unified_libs.xlsx import read_xlsx_file, write_xlsx_file

from solidsheets.core.cell import Cell, cell_from_raw
from solidsheets.core.document import Document
from solidsheets.core.formatting import DEFAULT_FORMAT, CellFormat, NumberFormat
from solidsheets.core.sheet import Sheet
from solidsheets.io.csv_io import CancelledError, ProgressCallback
from solidsheets.io.xlsx_fast import write_xlsx_fast

_LARGE_SHEET_ROW_THRESHOLD = 4000


def _format_xlsx_val(val: object) -> str:
    if val is None:
        return ""
    if isinstance(val, datetime.datetime):
        if val.hour == 0 and val.minute == 0 and val.second == 0:
            return val.strftime("%Y-%m-%d")
        return val.strftime("%Y-%m-%d %H:%M")
    if isinstance(val, datetime.date):
        return val.isoformat()
    if isinstance(val, bool):
        return "TRUE" if val else "FALSE"
    return str(val)

_OOXML_NUMBER_FORMATS: dict[NumberFormat, str] = {
    "integer": "#,##0",
    "decimal2": "#,##0.00",
    "percent": "0.0%",
    "currency": "$#,##0.00",
    "date": "yyyy-mm-dd",
}


def _map_number_format(num_fmt: str | None) -> NumberFormat:
    if not num_fmt or num_fmt.lower() == "general":
        return "general"
    low = num_fmt.lower()
    if "%" in low:
        return "percent"
    if any(sym in low for sym in ("$", "€", "£", "₺")):
        return "currency"
    if is_date_format(num_fmt):
        return "date"
    if ".00" in low:
        return "decimal2"
    if low in ("0", "#,##0"):
        return "integer"
    return "general"


def _format_cell_raw(
    value: object,
    formula: str | None,
    num_fmt: str | None,
    date_1904: bool,
) -> str:
    if formula:
        return formula
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)) and is_date_format(num_fmt):
        try:
            dt = serial_to_datetime(float(value), date_1904=date_1904)
            if dt.hour == 0 and dt.minute == 0 and dt.second == 0:
                return dt.strftime("%Y-%m-%d")
            return dt.strftime("%Y-%m-%d %H:%M")
        except (OverflowError, ValueError):
            pass
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def read_xlsx(
    path: str,
    cancel_event: threading.Event | None = None,
    progress_cb: ProgressCallback | None = None,
    password: str | None = None,
) -> Document:
    """Read all worksheets of an XLSX file into a Document via unified_libs.xlsx."""
    if cancel_event is not None and cancel_event.is_set():
        raise CancelledError("Cancelled")
    ul_wb = read_xlsx_file(path, password=password)
    sheets: list[Sheet] = []
    total_sheets = max(1, len(ul_wb.sheets))
    for s_idx, ul_sh in enumerate(ul_wb.sheets):
        if cancel_event is not None and cancel_event.is_set():
            raise CancelledError("Cancelled")
        sheet = Sheet(name=ul_sh.name[:31] or f"Sheet{s_idx + 1}")
        edits: list[tuple[int, int, Cell]] = []
        for (r, c), ucell in ul_sh.cells.items():
            st = (
                ul_wb.styles[ucell.style_id]
                if 0 <= ucell.style_id < len(ul_wb.styles)
                else UlCellStyle()
            )
            raw = _format_cell_raw(ucell.value, ucell.formula, st.num_fmt, ul_wb.date_1904)
            if not raw and st == UlCellStyle():
                continue
            nf = _map_number_format(st.num_fmt)
            h_align = st.h_align if st.h_align in ("left", "center", "right") else "auto"
            if (
                st.bold
                or st.italic
                or st.underline
                or st.font_color
                or st.fill_color
                or h_align != "auto"
                or nf != "general"
            ):
                fmt = CellFormat(
                    number_format=nf,
                    bold=st.bold,
                    italic=st.italic,
                    underline=st.underline,
                    align=h_align,  # type: ignore[arg-type]
                    fg_color=st.font_color or "",
                    bg_color=st.fill_color or "",
                )
            else:
                fmt = DEFAULT_FORMAT
            edits.append((r, c, cell_from_raw(raw, fmt=fmt)))
        if edits:
            sheet.apply_bulk(edits)
        sheet.frozen_rows = ul_sh.frozen_rows
        sheet.frozen_cols = ul_sh.frozen_cols
        sheets.append(sheet)
        if progress_cb is not None:
            progress_cb(min(95, int((s_idx + 1) * 95 / total_sheets)), "")
    doc = Document(sheets=sheets or [Sheet("Sheet1")], path=path)
    doc.dirty = False
    if progress_cb is not None:
        progress_cb(100, "")
    return doc


def write_xlsx(
    path: str,
    doc: Document,
    cancel_event: threading.Event | None = None,
    progress_cb: ProgressCallback | None = None,
    chunk_size: int = 2000,
) -> None:
    """Write all sheets of `doc` to XLSX (streaming fast path for large sheets)."""
    if any(s.used_bounds()[0] > _LARGE_SHEET_ROW_THRESHOLD for s in doc.sheets):
        write_xlsx_fast(
            path,
            doc,
            cancel_event=cancel_event,
            progress_cb=progress_cb,
            chunk_size=chunk_size,
        )
        return

    ul_wb = UlWorkbook()
    total_sheets = max(1, len(doc.sheets))
    for s_idx, sheet in enumerate(doc.sheets):
        ul_sh = UlSheet(
            name=sheet.name[:31] or f"Sheet{s_idx + 1}",
            frozen_rows=sheet.frozen_rows or 1,
            frozen_cols=sheet.frozen_cols,
        )
        used_r, used_c = sheet.used_bounds()
        if used_r > 0 and used_c > 0:
            col_max: list[int] = [8] * used_c
            for r in range(used_r):
                if r % 500 == 0 and cancel_event is not None and cancel_event.is_set():
                    raise CancelledError("Cancelled")
                for c in range(used_c):
                    cell = sheet.get(r, c)
                    raw = cell.raw
                    if not raw and cell.fmt.is_default() and r > 0:
                        continue
                    formula: str | None = raw if raw.startswith("=") else None
                    val: object = None
                    if formula is not None:
                        val = cell.value if isinstance(cell.value, (int, float, bool, str)) else None
                    elif cell.value is not None:
                        val = cell.value
                    else:
                        val = raw
                    col_max[c] = max(col_max[c], len(str(val if val is not None else raw)))
                    fmt = cell.fmt
                    num_fmt = (
                        _OOXML_NUMBER_FORMATS.get(fmt.number_format)
                        if fmt.number_format != "general"
                        else None
                    )
                    ul_style = UlCellStyle(
                        bold=(r == 0 or fmt.bold),
                        italic=fmt.italic,
                        underline=fmt.underline,
                        font_color=fmt.fg_color or None,
                        fill_color=fmt.bg_color or None,
                        h_align=fmt.align if fmt.align in ("left", "center", "right") else None,
                        num_fmt=num_fmt,
                    )
                    st_id = ul_wb.intern_style(ul_style) if ul_style != UlCellStyle() else 0
                    ul_sh.cells[(r, c)] = UlCell(
                        value=val if isinstance(val, (type(None), bool, int, float, str)) else str(val),
                        formula=formula,
                        style_id=st_id,
                    )
            for c_idx, width in enumerate(col_max):
                ul_sh.col_widths[c_idx] = float(min(max(width + 2, 10), 60))
        ul_wb.sheets.append(ul_sh)
        if progress_cb is not None:
            progress_cb(min(90, int((s_idx + 1) * 90 / total_sheets)), "")

    if progress_cb is not None:
        progress_cb(95, "")
    write_xlsx_file(ul_wb, path)
    if progress_cb is not None:
        progress_cb(100, "")
