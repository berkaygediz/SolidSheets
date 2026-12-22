"""CSV IO tests: sniffing, preview, round-trip, and cancellation."""

from __future__ import annotations

import csv
import io
import threading
from pathlib import Path

import pytest

from solidsheets.core.cell import Cell, cell_from_raw
from solidsheets.core.commands import SetCells
from solidsheets.core.document import Document
from solidsheets.core.formatting import CellFormat
from solidsheets.core.sheet import Sheet
from solidsheets.io.csv_io import (
    CancelledError,
    CsvOptions,
    detect_csv_options,
    preview_csv,
    read_csv,
    write_csv,
)


def test_csv_detect_semicolon_and_preview(tmp_path: Path) -> None:
    path = tmp_path / "semi.csv"
    path.write_text("Name;Score\nAlice;10\nBob;20\n", encoding="utf-8")
    opts = detect_csv_options(str(path))
    assert opts.delimiter == ";"
    prev = preview_csv(str(path), opts, limit=2)
    assert prev == [["Name", "Score"], ["Alice", "10"]]


def test_csv_round_trip(tmp_path: Path) -> None:
    doc = Document()
    doc.apply(
        SetCells(
            0,
            [
                (0, 0, cell_from_raw("Target")),
                (0, 1, cell_from_raw("Count")),
                (1, 0, cell_from_raw("Hoş Geldiniz!")),
                (1, 1, cell_from_raw("42")),
            ],
        )
    )
    path = tmp_path / "out.csv"
    write_csv(str(path), doc)
    loaded = read_csv(str(path), CsvOptions(delimiter=",", encoding="utf-8-sig"))
    assert loaded.active_sheet.to_rows() == [["Target", "Count"], ["Hoş Geldiniz!", "42"]]


def test_csv_cancel_raises(tmp_path: Path) -> None:
    path = tmp_path / "big.csv"
    path.write_text("a,b\n" * 100, encoding="utf-8")
    ev = threading.Event()
    ev.set()
    with pytest.raises(CancelledError):
        read_csv(str(path), cancel_event=ev)


def test_write_csv_streams_raw_rows_without_materialising_to_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sheet = Sheet()
    sheet.load_rows([["Target", "Count"], ["42"], []])
    sheet.set(2, 2, cell_from_raw("=1+1"))
    sheet.set(4, 3, Cell(raw="", value=None, fmt=CellFormat(bold=True)))
    expected_buffer = io.StringIO()
    csv.writer(expected_buffer, lineterminator="\n").writerows(
        sheet.to_rows(trim_trailing=True)
    )
    expected_text = expected_buffer.getvalue()
    doc = Document(sheets=[sheet])

    def fail_to_rows(self: Sheet, *args: object, **kwargs: object) -> object:
        raise AssertionError("write_csv must not materialise to_rows")

    monkeypatch.setattr(Sheet, "to_rows", fail_to_rows)
    path = tmp_path / "streamed.csv"
    write_csv(str(path), doc)
    assert path.read_text(encoding="utf-8") == expected_text
