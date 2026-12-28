"""Pure-stdlib ODF 1.3 (.ods/.ots/.fods) reader and writer backed by unified_libs.ods."""

from __future__ import annotations

import threading

from unified_libs.numfmt import is_date_format
from unified_libs.ods import read_ods_file, write_ods_file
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

from solidsheets.core.cell import Cell, cell_from_raw
from solidsheets.core.document import Document
from solidsheets.core.formatting import DEFAULT_FORMAT, CellFormat
from solidsheets.core.sheet import Sheet
from solidsheets.io.csv_io import CancelledError, ProgressCallback


def read_ods(
    path: str,
    cancel_event: threading.Event | None = None,
    progress_cb: ProgressCallback | None = None,
    password: str | None = None,
) -> Document:
    """Read an ODF 1.3 spreadsheet file into a Document."""
    if cancel_event is not None and cancel_event.is_set():
        raise CancelledError("Cancelled")
    ul_wb = read_ods_file(path, password=password)
    sheets: list[Sheet] = []
    total = max(1, len(ul_wb.sheets))
    for idx, ul_sh in enumerate(ul_wb.sheets):
        if cancel_event is not None and cancel_event.is_set():
            raise CancelledError("Cancelled")
        sheet = Sheet(name=ul_sh.name[:31] or f"Sheet{idx + 1}")
        edits: list[tuple[int, int, Cell]] = []
        for (r, c), ucell in ul_sh.cells.items():
            st = (
                ul_wb.styles[ucell.style_id]
                if 0 <= ucell.style_id < len(ul_wb.styles)
                else UlCellStyle()
            )
            if ucell.formula:
                raw = ucell.formula
            elif ucell.value is None:
                raw = ""
            elif isinstance(ucell.value, bool):
                raw = "TRUE" if ucell.value else "FALSE"
            elif isinstance(ucell.value, (int, float)) and is_date_format(st.num_fmt):
                dt = serial_to_datetime(float(ucell.value), date_1904=ul_wb.date_1904)
                raw = dt.strftime("%Y-%m-%d")
            else:
                raw = str(ucell.value)
            if not raw and st == UlCellStyle():
                continue
            h_align = st.h_align if st.h_align in ("left", "center", "right") else "auto"
            fmt = (
                CellFormat(
                    bold=st.bold,
                    italic=st.italic,
                    align=h_align,  # type: ignore[arg-type]
                    fg_color=st.font_color or "",
                    bg_color=st.fill_color or "",
                )
                if (st.bold or st.italic or st.font_color or st.fill_color or h_align != "auto")
                else DEFAULT_FORMAT
            )
            edits.append((r, c, cell_from_raw(raw, fmt=fmt)))
        if edits:
            sheet.apply_bulk(edits)
        sheets.append(sheet)
        if progress_cb is not None:
            progress_cb(min(99, int((idx + 1) * 100 / total)), "")
    doc = Document(sheets=sheets or [Sheet("Sheet1")], path=path)
    doc.dirty = False
    return doc


def write_ods(
    path: str,
    doc: Document,
    cancel_event: threading.Event | None = None,
    progress_cb: ProgressCallback | None = None,
) -> None:
    """Write all sheets of `doc` to an ODF 1.3 `.ods` file."""
    ul_wb = UlWorkbook()
    total = max(1, len(doc.sheets))
    for idx, sheet in enumerate(doc.sheets):
        if cancel_event is not None and cancel_event.is_set():
            raise CancelledError("Cancelled")
        ul_sh = UlSheet(name=sheet.name[:31] or f"Sheet{idx + 1}")
        used_r, used_c = sheet.used_bounds()
        for r in range(used_r):
            for c in range(used_c):
                cell = sheet.get(r, c)
                raw = cell.raw
                if not raw and cell.fmt.is_default():
                    continue
                formula = raw if raw.startswith("=") else None
                val = cell.value if (formula is None and cell.value is not None) else raw
                fmt = cell.fmt
                ul_st = UlCellStyle(
                    bold=fmt.bold,
                    italic=fmt.italic,
                    font_color=fmt.fg_color or None,
                    fill_color=fmt.bg_color or None,
                    h_align=fmt.align if fmt.align in ("left", "center", "right") else None,
                )
                st_id = ul_wb.intern_style(ul_st) if ul_st != UlCellStyle() else 0
                ul_sh.cells[(r, c)] = UlCell(
                    value=val if isinstance(val, (type(None), bool, int, float, str)) else str(val),
                    formula=formula,
                    style_id=st_id,
                )
        ul_wb.sheets.append(ul_sh)
        if progress_cb is not None:
            progress_cb(min(90, int((idx + 1) * 90 / total)), "")
    write_ods_file(ul_wb, path)
    if progress_cb is not None:
        progress_cb(100, "")
