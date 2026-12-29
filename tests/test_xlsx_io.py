"""XLSX, XLS, dispatch, and PDF export tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from solidsheets.core.cell import cell_from_raw
from solidsheets.core.commands import AddSheet, SetCells, SetFormat
from solidsheets.core.document import Document
from solidsheets.core.selection import Rect
from solidsheets.io.dispatch import read_document, write_document
from solidsheets.io.pdf_export import export_pdf
from solidsheets.io.xlsx_io import read_xlsx, write_xlsx


def test_xlsx_multisheet_and_formatting_round_trip(tmp_path: Path) -> None:
    doc = Document()
    doc.apply(SetCells(0, [(0, 0, cell_from_raw("Header")), (1, 0, cell_from_raw("42"))]))
    doc.apply(SetFormat(0, Rect(0, 0, 0, 0), {"bold": True}))
    doc.apply(SetFormat(0, Rect(1, 0, 1, 0), {"italic": True}))
    doc.apply(AddSheet("Data"))
    doc.apply(SetCells(1, [(0, 0, cell_from_raw("Item")), (1, 0, cell_from_raw("99"))]))

    path = tmp_path / "book.xlsx"
    write_xlsx(str(path), doc)
    loaded = read_xlsx(str(path))
    assert [s.name for s in loaded.sheets] == ["Sheet1", "Data"]
    assert loaded.sheets[0].format_at(0, 0).bold is True
    assert loaded.sheets[0].format_at(1, 0).italic is True
    assert loaded.sheets[1].format_at(0, 0).bold is False
    assert loaded.sheets[1].raw_at(1, 0) == "99"


def test_dispatch_rejects_unknown_extension(tmp_path: Path) -> None:
    path = tmp_path / "nope.unknown"
    path.write_text("x", encoding="utf-8")
    with pytest.raises(ValueError):
        read_document(str(path))

    with pytest.raises(ValueError):
        write_document(str(tmp_path / "legacy.xls"), Document())


def test_xlsx_fast_path_round_trip(tmp_path: Path) -> None:
    doc = Document()
    edits = [(0, 0, cell_from_raw("ID")), (0, 1, cell_from_raw("Val"))]
    edits.extend((r, 0, cell_from_raw(f"R{r}")) for r in range(1, 4100))
    edits.extend((r, 1, cell_from_raw(str(r))) for r in range(1, 4100))
    doc.apply(SetCells(0, edits))

    path = tmp_path / "large.xlsx"
    write_xlsx(str(path), doc)
    loaded = read_xlsx(str(path))
    assert loaded.active_sheet.raw_at(0, 0) == "ID"
    assert loaded.active_sheet.raw_at(4099, 0) == "R4099"
    assert loaded.active_sheet.raw_at(4099, 1) == "4099"


def test_pdf_export_writes_nonempty_pdf(tmp_path: Path) -> None:
    _ = QApplication.instance() or QApplication([])
    doc = Document()
    doc.apply(SetCells(0, [(0, 0, cell_from_raw("Name")), (1, 0, cell_from_raw("SolidSheets"))]))
    pdf_path = tmp_path / "sheet.pdf"
    export_pdf(str(pdf_path), doc.active_sheet, title="Report")
    assert pdf_path.exists()
    assert pdf_path.read_bytes().startswith(b"%PDF-")
