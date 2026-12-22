"""Tests for real-world XLS/XLSX date formatting, sparse streaming, and header-aware SortRows."""

from __future__ import annotations

import datetime
from pathlib import Path
from types import SimpleNamespace

from solidsheets.core.cell import cell_from_raw
from solidsheets.core.commands import SortRows
from solidsheets.core.document import Document
from solidsheets.core.sheet import Sheet
from solidsheets.io.xls_io import _format_xls_cell
from solidsheets.io.xlsx_fast import write_xlsx_fast
from solidsheets.io.xlsx_io import _format_xlsx_val, _map_number_format, read_xlsx, write_xlsx


def test_xls_date_and_integer_formatting() -> None:
    fake_xlrd = SimpleNamespace(
        XL_CELL_DATE=3,
        XL_CELL_BOOLEAN=4,
        xldate_as_datetime=lambda v, dm: datetime.datetime(2025, 1, 15, 0, 0, 0),
    )
    assert _format_xls_cell(fake_xlrd, 3, 45672.0, 0) == "2025-01-15"
    assert _format_xls_cell(fake_xlrd, 2, 42.0, 0) == "42"
    assert _format_xls_cell(fake_xlrd, 2, 42.75, 0) == "42.75"
    assert _format_xls_cell(fake_xlrd, 4, 1, 0) == "TRUE"


def test_xlsx_date_and_number_format_roundtrip(tmp_path: Path) -> None:
    assert _format_xlsx_val(datetime.datetime(2025, 3, 1, 0, 0, 0)) == "2025-03-01"
    assert _format_xlsx_val(datetime.datetime(2025, 3, 1, 9, 30, 0)) == "2025-03-01 09:30"
    assert _map_number_format("0.00%") == "percent"
    assert _map_number_format("$#,##0.00") == "currency"
    assert _map_number_format("yyyy-mm-dd") == "date"

    sheet = Sheet("Budget")
    sheet.load_rows([["Category", "Share", "Amount"], ["Ops", "0.25", "1250.5"]], clear=True)
    c_pct = sheet.get(1, 1)
    sheet.set(1, 1, cell_from_raw(c_pct.raw, c_pct.fmt.merged(number_format="percent")))
    c_cur = sheet.get(1, 2)
    sheet.set(1, 2, cell_from_raw(c_cur.raw, c_cur.fmt.merged(number_format="currency")))

    doc = Document([sheet])
    out = tmp_path / "styled.xlsx"
    write_xlsx(str(out), doc)

    loaded = read_xlsx(str(out))
    ls = loaded.active_sheet
    assert ls.get(1, 1).fmt.number_format == "percent"
    assert ls.get(1, 2).fmt.number_format == "currency"


def test_xlsx_fast_sparse_stream_roundtrip(tmp_path: Path) -> None:
    sheet = Sheet("Sparse")
    # Sparse gaps on purpose
    sheet.set(0, 2, cell_from_raw("Header"))
    sheet.set(100, 1, cell_from_raw("123"))
    sheet.set(250, 4, cell_from_raw("End"))
    doc = Document([sheet])

    out = tmp_path / "fast.xlsx"
    write_xlsx_fast(str(out), doc, chunk_size=50)
    loaded = read_xlsx(str(out))
    ls = loaded.active_sheet
    assert ls.raw_at(0, 2) == "Header"
    assert ls.raw_at(100, 1) == "123"
    assert ls.raw_at(250, 4) == "End"


def test_sort_rows_preserves_title_and_header_rows() -> None:
    sheet = Sheet("Project")
    # Rows 0..1 blank/title banner, row 2 header, rows 3..5 data
    sheet.set(1, 1, cell_from_raw("Quarterly Project Plan"))
    for c, title in enumerate(["Task", "Score"]):
        sheet.set(2, c, cell_from_raw(title))
    for r, (task, score) in enumerate([("Alpha", "30"), ("Beta", "10"), ("Gamma", "20")], start=3):
        sheet.set(r, 0, cell_from_raw(task))
        sheet.set(r, 1, cell_from_raw(score))

    doc = Document([sheet])
    cmd = SortRows(sheet_index=0, col=1, ascending=True)
    doc.apply(cmd)

    # Banner and headers must stay untouched
    assert sheet.raw_at(1, 1) == "Quarterly Project Plan"
    assert sheet.raw_at(2, 0) == "Task"
    assert [sheet.raw_at(r, 0) for r in (3, 4, 5)] == ["Beta", "Gamma", "Alpha"]

    doc.undo()
    assert [sheet.raw_at(r, 0) for r in (3, 4, 5)] == ["Alpha", "Beta", "Gamma"]
