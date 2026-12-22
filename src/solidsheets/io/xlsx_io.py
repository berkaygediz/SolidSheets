"""XLSX reader and writer powered by openpyxl (no pandas)."""

from __future__ import annotations

import datetime
import threading
from pathlib import Path

from solidsheets.core.cell import Cell, cell_from_raw
from solidsheets.core.document import Document
from solidsheets.core.formatting import DEFAULT_FORMAT, CellFormat, NumberFormat
from solidsheets.core.sheet import Sheet
from solidsheets.io.csv_io import CancelledError, ProgressCallback
from solidsheets.io.xlsx_fast import write_xlsx_fast

_LARGE_SHEET_ROW_THRESHOLD = 4000
_STYLE_READ_SIZE_LIMIT = 2 * 1024 * 1024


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


_EXCEL_NUMBER_FORMATS: dict[NumberFormat, str] = {
    "integer": "#,##0",
    "decimal2": "#,##0.00",
    "percent": "0.0%",
    "currency": "$#,##0.00",
    "date": "yyyy-mm-dd",
}


def _map_number_format(excel_fmt: str | None) -> NumberFormat:
    if not excel_fmt or excel_fmt.lower() == "general":
        return "general"
    low = excel_fmt.lower()
    if "%" in low:
        return "percent"
    if "$" in low or "€" in low or "£" in low or "₺" in low:
        return "currency"
    if any(tok in low for tok in ("yy", "mm", "dd")):
        return "date"
    if ".00" in low:
        return "decimal2"
    if low in ("0", "#,##0"):
        return "integer"
    return "general"


def read_xlsx(
    path: str,
    cancel_event: threading.Event | None = None,
    progress_cb: ProgressCallback | None = None,
) -> Document:
    """Read all worksheets of an XLSX file into a Document."""
    from openpyxl import load_workbook

    file_size = Path(path).stat().st_size
    read_styles = file_size <= _STYLE_READ_SIZE_LIMIT
    workbook = load_workbook(path, read_only=not read_styles, data_only=False)
    try:
        sheets: list[Sheet] = []
        total_sheets = max(1, len(workbook.worksheets))
        for s_idx, ws in enumerate(workbook.worksheets):
            if cancel_event is not None and cancel_event.is_set():
                raise CancelledError("Cancelled")
            sheet = Sheet(name=ws.title[:31] or f"Sheet{s_idx + 1}")
            if read_styles:
                _load_styled_worksheet(ws, sheet, cancel_event)
            else:
                rows = (
                    [_format_xlsx_val(v) for v in row]
                    for row in ws.iter_rows(values_only=True)
                )
                sheet.load_rows(rows, clear=True)
            sheets.append(sheet)
            if progress_cb is not None:
                progress_cb(min(95, int((s_idx + 1) * 95 / total_sheets)), "")
        doc = Document(sheets=sheets or [Sheet("Sheet1")], path=path)
        doc.dirty = False
        if progress_cb is not None:
            progress_cb(100, "")
        return doc
    finally:
        workbook.close()


def _load_styled_worksheet(ws, sheet: Sheet, cancel_event: threading.Event | None) -> None:
    edits: list[tuple[int, int, Cell]] = []
    for r_idx, row in enumerate(ws.iter_rows()):
        if r_idx % 1000 == 0 and cancel_event is not None and cancel_event.is_set():
            raise CancelledError("Cancelled")
        for c_idx, xcell in enumerate(row):
            val = xcell.value
            if val is None:
                continue
            raw = _format_xlsx_val(val)
            fmt = DEFAULT_FORMAT
            if xcell.has_style:
                font = xcell.font
                align = xcell.alignment
                bold = bool(font.bold) if font else False
                italic = bool(font.italic) if font else False
                underline = bool(font.underline) if font else False
                h_align = (
                    align.horizontal
                    if align and align.horizontal in ("left", "center", "right")
                    else "auto"
                )
                nf = _map_number_format(xcell.number_format)
                if bold or italic or underline or h_align != "auto" or nf != "general":
                    fmt = CellFormat(
                        number_format=nf,
                        bold=bold,
                        italic=italic,
                        underline=underline,
                        align=h_align,  # type: ignore[arg-type]
                    )
            edits.append((r_idx, c_idx, cell_from_raw(raw, fmt=fmt)))
    if edits:
        sheet.apply_bulk(edits)
    if ws.freeze_panes:
        fp = str(ws.freeze_panes)
        if fp == "A2":
            sheet.frozen_rows = 1
        elif fp == "B1":
            sheet.frozen_cols = 1
        elif fp == "B2":
            sheet.frozen_rows = 1
            sheet.frozen_cols = 1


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

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    workbook = Workbook()
    if workbook.active is not None:
        workbook.remove(workbook.active)

    total_sheets = max(1, len(doc.sheets))
    for s_idx, sheet in enumerate(doc.sheets):
        ws = workbook.create_sheet(title=sheet.name[:31] or f"Sheet{s_idx + 1}")
        used_r, used_c = sheet.used_bounds()
        if used_r == 0 or used_c == 0:
            continue
        ws.freeze_panes = "A2"
        col_max: list[int] = [8] * used_c
        for r in range(used_r):
            if r % 500 == 0 and cancel_event is not None and cancel_event.is_set():
                raise CancelledError("Cancelled")
            for c in range(used_c):
                cell = sheet.get(r, c)
                raw = cell.raw
                if not raw and cell.fmt.is_default() and r > 0:
                    continue
                out_val: object = raw
                if not raw.startswith("=") and cell.value is not None:
                    out_val = cell.value if r > 0 else raw
                xcell = ws.cell(row=r + 1, column=c + 1, value=out_val)
                col_max[c] = max(col_max[c], len(str(out_val)))
                fmt = cell.fmt
                if r == 0 or fmt.bold or fmt.italic or fmt.underline or fmt.fg_color:
                    xcell.font = Font(
                        bold=(r == 0 or fmt.bold),
                        italic=fmt.italic,
                        underline="single" if fmt.underline else None,
                        color=fmt.fg_color.lstrip("#") if fmt.fg_color else None,
                    )
                if fmt.bg_color:
                    hex_bg = fmt.bg_color.lstrip("#")
                    xcell.fill = PatternFill("solid", fgColor=hex_bg, start_color=hex_bg)
                if fmt.align != "auto":
                    xcell.alignment = Alignment(horizontal=fmt.align)
                if fmt.number_format != "general" and fmt.number_format in _EXCEL_NUMBER_FORMATS:
                    xcell.number_format = _EXCEL_NUMBER_FORMATS[fmt.number_format]
        for c_idx, width in enumerate(col_max, start=1):
            ws.column_dimensions[get_column_letter(c_idx)].width = min(max(width + 2, 10), 60)
        if progress_cb is not None:
            progress_cb(min(90, int((s_idx + 1) * 90 / total_sheets)), "")

    if progress_cb is not None:
        progress_cb(95, "")
    workbook.save(path)
    if progress_cb is not None:
        progress_cb(100, "")
