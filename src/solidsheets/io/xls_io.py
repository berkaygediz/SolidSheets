"""Legacy binary XLS reader using xlrd with proper Excel date and integer formatting."""

from __future__ import annotations

import threading

from solidsheets.core.document import Document
from solidsheets.core.sheet import Sheet
from solidsheets.io.csv_io import CancelledError, ProgressCallback


def _format_xls_cell(xlrd_mod, cell_type: int, value: object, datemode: int) -> str:
    if value is None:
        return ""
    if cell_type == xlrd_mod.XL_CELL_DATE:
        try:
            dt = xlrd_mod.xldate_as_datetime(float(value), datemode)  # type: ignore[arg-type]
            if dt.hour == 0 and dt.minute == 0 and dt.second == 0:
                return dt.strftime("%Y-%m-%d")
            return dt.strftime("%Y-%m-%d %H:%M")
        except (ValueError, TypeError, OverflowError):
            return str(value)
    if cell_type == xlrd_mod.XL_CELL_BOOLEAN:
        return "TRUE" if value else "FALSE"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def read_xls(
    path: str,
    cancel_event: threading.Event | None = None,
    progress_cb: ProgressCallback | None = None,
) -> Document:
    """Read all worksheets from a legacy `.xls` workbook."""
    import xlrd

    book = xlrd.open_workbook(path)
    try:
        sheets: list[Sheet] = []
        total = max(1, book.nsheets)
        for idx in range(book.nsheets):
            if cancel_event is not None and cancel_event.is_set():
                raise CancelledError("Cancelled")
            x_sheet = book.sheet_by_index(idx)
            sheet = Sheet(name=x_sheet.name[:31] or f"Sheet{idx + 1}")
            rows = (
                [
                    _format_xls_cell(xlrd, x_sheet.cell_type(r, c), x_sheet.cell_value(r, c), book.datemode)
                    for c in range(x_sheet.ncols)
                ]
                for r in range(x_sheet.nrows)
            )
            sheet.load_rows(rows, clear=True)
            sheets.append(sheet)
            if progress_cb is not None:
                progress_cb(min(99, int((idx + 1) * 100 / total)), "")
        doc = Document(sheets=sheets or [Sheet("Sheet1")], path=path)
        doc.dirty = False
        return doc
    finally:
        release = getattr(book, "release_resources", None)
        if callable(release):
            release()
