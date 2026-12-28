"""Format detection and dispatch for Document IO."""

from __future__ import annotations

import os
import threading

from solidsheets.core.document import Document
from solidsheets.io.csv_io import CsvOptions, ProgressCallback, read_csv, write_csv
from solidsheets.io.export_formats import write_json, write_markdown
from solidsheets.io.ods_io import read_ods, write_ods
from solidsheets.io.ssfs_io import read_ssfs, write_ssfs
from solidsheets.io.xls_io import read_xls
from solidsheets.io.xlsx_io import read_xlsx, write_xlsx

FILE_FILTERS = (
    "All supported (*.ssfs *.ssfs64 *.csv *.xlsx *.xls *.ods *.xsrc);;"
    "SolidSheets (*.ssfs *.ssfs64);;CSV (*.csv);;"
    "Spreadsheet (*.xlsx *.xls *.ods);;All files (*)"
)


def read_document(
    path: str,
    csv_options: CsvOptions | None = None,
    passphrase: str = "SolidSheets",
    cancel_event: threading.Event | None = None,
    progress_cb: ProgressCallback | None = None,
    chunk_size: int = 2000,
) -> Document:
    """Read any supported spreadsheet file into a Document."""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".csv", ".xsrc"):
        return read_csv(
            path,
            options=csv_options,
            cancel_event=cancel_event,
            progress_cb=progress_cb,
            chunk_size=chunk_size,
        )
    if ext == ".xlsx":
        return read_xlsx(path, cancel_event=cancel_event, progress_cb=progress_cb)
    if ext == ".xls":
        return read_xls(path, cancel_event=cancel_event, progress_cb=progress_cb)
    if ext in (".ods", ".ots", ".fods"):
        return read_ods(path, cancel_event=cancel_event, progress_cb=progress_cb)
    if ext == ".ssfs":
        return read_ssfs(
            path, decrypt=False, cancel_event=cancel_event, progress_cb=progress_cb
        )
    if ext == ".ssfs64":
        return read_ssfs(
            path,
            decrypt=True,
            passphrase=passphrase,
            cancel_event=cancel_event,
            progress_cb=progress_cb,
        )
    raise ValueError(f"Unsupported file type: {ext or path}")


def write_document(
    path: str,
    doc: Document,
    passphrase: str = "SolidSheets",
    cancel_event: threading.Event | None = None,
    progress_cb: ProgressCallback | None = None,
    chunk_size: int = 2000,
) -> None:
    """Write a Document to the format implied by `path`."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".xlsx":
        write_xlsx(
            path,
            doc,
            cancel_event=cancel_event,
            progress_cb=progress_cb,
            chunk_size=chunk_size,
        )
    elif ext == ".xls":
        raise ValueError("Writing legacy .xls is not supported; save as .xlsx")
    elif ext in (".ods", ".ots"):
        write_ods(path, doc, cancel_event=cancel_event, progress_cb=progress_cb)
    elif ext == ".ssfs":
        write_ssfs(path, doc, encrypt=False, cancel_event=cancel_event, progress_cb=progress_cb)
    elif ext == ".ssfs64":
        write_ssfs(
            path,
            doc,
            encrypt=True,
            passphrase=passphrase,
            cancel_event=cancel_event,
            progress_cb=progress_cb,
        )
    elif ext == ".json":
        write_json(path, doc, cancel_event=cancel_event, progress_cb=progress_cb)
    elif ext in (".md", ".markdown"):
        write_markdown(path, doc, cancel_event=cancel_event, progress_cb=progress_cb)
    else:
        write_csv(
            path,
            doc,
            cancel_event=cancel_event,
            progress_cb=progress_cb,
            chunk_size=chunk_size,
        )
