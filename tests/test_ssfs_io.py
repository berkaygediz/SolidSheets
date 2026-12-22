"""SSFS and encrypted SSFS64 IO tests (single-sheet, multi-sheet, formatting, legacy)."""

from __future__ import annotations

from pathlib import Path

from solidsheets.core.cell import cell_from_raw
from solidsheets.core.commands import AddSheet, SetCells, SetFormat
from solidsheets.core.crypto import CryptoEngine
from solidsheets.core.document import Document
from solidsheets.core.selection import Rect
from solidsheets.io.ssfs_io import read_ssfs, write_ssfs


def test_ssfs_plain_round_trip(tmp_path: Path) -> None:
    doc = Document()
    doc.apply(SetCells(0, [(0, 0, cell_from_raw("A")), (1, 0, cell_from_raw("123"))]))
    path = tmp_path / "plain.ssfs"
    write_ssfs(str(path), doc)
    loaded = read_ssfs(str(path))
    assert loaded.active_sheet.to_rows() == [["A"], ["123"]]


def test_ssfs64_multisheet_and_format_round_trip(tmp_path: Path) -> None:
    doc = Document()
    doc.apply(SetCells(0, [(0, 0, cell_from_raw("100"))]))
    doc.apply(SetFormat(0, Rect(0, 0, 0, 0), {"bold": True, "number_format": "currency"}))
    doc.apply(AddSheet("Second"))
    doc.apply(SetCells(1, [(0, 0, cell_from_raw("=Sheet1!A1*2"))]))

    path = tmp_path / "book.ssfs64"
    write_ssfs(str(path), doc, encrypt=True)
    raw = path.read_text(encoding="utf-8")
    assert "Sheet1" not in raw

    loaded = read_ssfs(str(path), decrypt=True)
    assert [s.name for s in loaded.sheets] == ["Sheet1", "Second"]
    assert loaded.sheets[0].format_at(0, 0).bold is True
    assert loaded.sheets[0].format_at(0, 0).number_format == "currency"
    assert loaded.sheets[1].raw_at(0, 0) == "=Sheet1!A1*2"


def test_legacy_ssfs64_file_still_reads(tmp_path: Path) -> None:
    path = tmp_path / "legacy.ssfs64"
    path.write_text(CryptoEngine("SolidSheets").b64_encrypt_legacy("K,V\nx,1\n"), encoding="utf-8")
    loaded = read_ssfs(str(path), decrypt=True)
    assert loaded.active_sheet.to_rows() == [["K", "V"], ["x", "1"]]
