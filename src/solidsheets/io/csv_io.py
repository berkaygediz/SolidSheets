"""CSV detection, preview, streaming read, and write helpers."""

from __future__ import annotations

import csv
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from solidsheets.core.document import Document
from solidsheets.core.sheet import Sheet


class CancelledError(RuntimeError):
    """Raised when an IO operation is cancelled by the user."""


ProgressCallback = Callable[[int, str], None]


@dataclass(frozen=True, slots=True)
class CsvOptions:
    """Import options for delimited text files."""

    delimiter: str = ","
    encoding: str = "utf-8-sig"
    has_header: bool = True


def detect_csv_options(path: str) -> CsvOptions:
    """Sniff encoding and delimiter from the first 16 KiB of a CSV file."""
    raw = Path(path).read_bytes()[:16384]
    encoding = "utf-8-sig"
    if raw.startswith(b"\xef\xbb\xbf"):
        encoding = "utf-8-sig"
        sample = raw[3:].decode("utf-8", errors="replace")
    else:
        for enc in ("utf-8", "cp1254", "latin-1"):
            try:
                sample = raw.decode(enc)
                encoding = enc
                break
            except UnicodeDecodeError:
                continue
        else:
            sample = raw.decode("utf-8", errors="replace")

    delimiter = ","
    try:
        delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        for cand in (",", ";", "\t", "|"):
            if cand in sample:
                delimiter = cand
                break
    return CsvOptions(delimiter=delimiter, encoding=encoding, has_header=True)


def preview_csv(path: str, options: CsvOptions | None = None, limit: int = 10) -> list[list[str]]:
    """Read up to `limit` rows for the CSV import preview table."""
    opts = options or detect_csv_options(path)
    rows: list[list[str]] = []
    with open(path, encoding=opts.encoding, newline="") as handle:
        reader = csv.reader(handle, delimiter=opts.delimiter)
        for idx, row in enumerate(reader):
            if idx >= limit:
                break
            rows.append(row)
    return rows


def read_csv(
    path: str,
    options: CsvOptions | None = None,
    cancel_event: threading.Event | None = None,
    progress_cb: ProgressCallback | None = None,
    chunk_size: int = 2000,
) -> Document:
    """Load a CSV file into a single-sheet Document."""
    opts = options or detect_csv_options(path)
    file_size = max(1, Path(path).stat().st_size)
    sheet = Sheet(name=Path(path).stem[:31] or "Sheet1")

    with open(path, encoding=opts.encoding, newline="") as handle:
        reader = csv.reader(handle, delimiter=opts.delimiter)
        rows_iter = _progress_rows(reader, handle, file_size, cancel_event, progress_cb, max(250, chunk_size))
        sheet.load_rows(rows_iter, clear=True)

    doc = Document(sheets=[sheet], path=path)
    doc.dirty = False
    return doc


def _progress_rows(
    reader,
    handle,
    file_size: int,
    cancel_event: threading.Event | None,
    progress_cb: ProgressCallback | None,
    chunk_size: int = 2000,
):
    for idx, row in enumerate(reader):
        if idx % chunk_size == 0:
            if cancel_event is not None and cancel_event.is_set():
                raise CancelledError("Cancelled")
            if progress_cb is not None:
                try:
                    pos = handle.buffer.tell() if hasattr(handle, "buffer") else 0
                except OSError:
                    pos = 0
                pct = min(99, int(pos * 100 / file_size))
                progress_cb(pct, "")
        yield row


def write_csv(
    path: str,
    doc: Document,
    sheet_index: int | None = None,
    cancel_event: threading.Event | None = None,
    progress_cb: ProgressCallback | None = None,
    chunk_size: int = 2000,
) -> None:
    """Write the active (or specified) sheet to CSV using RFC 4180 rules."""
    idx = doc.active_index if sheet_index is None else sheet_index
    sheet = doc.sheets[idx]
    max_r, _ = sheet.used_bounds()
    total = max(1, max_r)
    step = max(250, chunk_size)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        for r_idx, row in enumerate(sheet.iter_rows_raw(trim_trailing=True)):
            if r_idx % step == 0:
                if cancel_event is not None and cancel_event.is_set():
                    raise CancelledError("Cancelled")
                if progress_cb is not None:
                    progress_cb(min(99, int(r_idx * 100 / total)), "")
            writer.writerow(row)
    if progress_cb is not None:
        progress_cb(100, "")
