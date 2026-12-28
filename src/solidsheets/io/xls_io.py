"""Pure-stdlib legacy binary XLS reader backed by unified_libs.xls."""

from __future__ import annotations

import threading

from unified_libs.numfmt import is_date_format
from unified_libs.sheet import CellStyle as UlCellStyle
from unified_libs.sheet import serial_to_datetime
from unified_libs.xls import read_xls_file

from solidsheets.core.cell import cell_from_raw
from solidsheets.core.document import Document
from solidsheets.core.sheet import Sheet
from solidsheets.io.csv_io import CancelledError, ProgressCallback


def _format_biff8_val(value: object, num_fmt: str | None, date_1904: bool) -> str:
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
        except (ValueError, TypeError, OverflowError):
            pass
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def read_xls(
    path: str,
    cancel_event: threading.Event | None = None,
    progress_cb: ProgressCallback | None = None,
) -> Document:
    """Read all worksheets from a legacy `.xls` workbook via unified_libs.xls."""
    if cancel_event is not None and cancel_event.is_set():
        raise CancelledError("Cancelled")
    ul_wb = read_xls_file(path)
    sheets: list[Sheet] = []
    total = max(1, len(ul_wb.sheets))
    for idx, ul_sh in enumerate(ul_wb.sheets):
        if cancel_event is not None and cancel_event.is_set():
            raise CancelledError("Cancelled")
        sheet = Sheet(name=ul_sh.name[:31] or f"Sheet{idx + 1}")
        edits = []
        for (r, c), ucell in ul_sh.cells.items():
            st = (
                ul_wb.styles[ucell.style_id]
                if 0 <= ucell.style_id < len(ul_wb.styles)
                else UlCellStyle()
            )
            raw = _format_biff8_val(ucell.value, st.num_fmt, ul_wb.date_1904)
            if raw:
                edits.append((r, c, cell_from_raw(raw)))
        if edits:
            sheet.apply_bulk(edits)
        sheets.append(sheet)
        if progress_cb is not None:
            progress_cb(min(99, int((idx + 1) * 100 / total)), "")
    doc = Document(sheets=sheets or [Sheet("Sheet1")], path=path)
    doc.dirty = False
    return doc
