"""SSFS and encrypted SSFS64 workbook readers and writers."""

from __future__ import annotations

import csv
import io
import json
import threading
from dataclasses import asdict
from pathlib import Path

from solidsheets.core.cell import Cell, cell_from_raw
from solidsheets.core.crypto import CryptoEngine
from solidsheets.core.document import Document
from solidsheets.core.formatting import DEFAULT_FORMAT, CellFormat
from solidsheets.core.sheet import Sheet
from solidsheets.io.csv_io import CancelledError, ProgressCallback

_WORKBOOK_HEADER = "#SSFS2-WORKBOOK\n"


def _has_rich_metadata(doc: Document) -> bool:
    if len(doc.sheets) > 1:
        return True
    sheet = doc.sheets[0]
    if sheet.frozen_rows or sheet.frozen_cols or sheet.col_widths or sheet.row_heights:
        return True
    return any(not cell.fmt.is_default() for _, _, cell in sheet.iter_populated())


def _serialize_document(doc: Document) -> str:
    if not _has_rich_metadata(doc):
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerows(doc.sheets[0].to_rows(trim_trailing=True))
        return buf.getvalue()

    sheets_payload: list[dict[str, object]] = []
    for sheet in doc.sheets:
        cells: list[list[object]] = []
        for r, c, cell in sheet.iter_populated():
            fmt_dict = None if cell.fmt.is_default() else asdict(cell.fmt)
            cells.append([r, c, cell.raw, fmt_dict])
        sheets_payload.append(
            {
                "name": sheet.name,
                "rows": sheet.row_count,
                "cols": sheet.col_count,
                "frozen_rows": sheet.frozen_rows,
                "frozen_cols": sheet.frozen_cols,
                "col_widths": sheet.col_widths,
                "row_heights": sheet.row_heights,
                "cells": cells,
            }
        )
    payload = {"active_index": doc.active_index, "sheets": sheets_payload}
    return _WORKBOOK_HEADER + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _deserialize_document(content: str, path: str) -> Document:
    if not content.startswith(_WORKBOOK_HEADER):
        sheet = Sheet(name=Path(path).stem[:31] or "Sheet1")
        sheet.load_rows(csv.reader(content.splitlines()), clear=True)
        doc = Document(sheets=[sheet], path=path)
        doc.dirty = False
        return doc

    raw_json = content[len(_WORKBOOK_HEADER) :]
    data = json.loads(raw_json)
    sheets: list[Sheet] = []
    for s_obj in data.get("sheets", []):
        sheet = Sheet(
            name=str(s_obj.get("name") or "Sheet1"),
            row_count=int(s_obj.get("rows") or 60),
            col_count=int(s_obj.get("cols") or 20),
        )
        sheet.frozen_rows = int(s_obj.get("frozen_rows") or 0)
        sheet.frozen_cols = int(s_obj.get("frozen_cols") or 0)
        sheet.col_widths = {int(k): int(v) for k, v in (s_obj.get("col_widths") or {}).items()}
        sheet.row_heights = {int(k): int(v) for k, v in (s_obj.get("row_heights") or {}).items()}
        edits: list[tuple[int, int, Cell]] = []
        for entry in s_obj.get("cells", []):
            r, c, raw_text, fmt_obj = entry
            fmt = CellFormat(**fmt_obj) if isinstance(fmt_obj, dict) else DEFAULT_FORMAT
            edits.append((int(r), int(c), cell_from_raw(str(raw_text), fmt=fmt)))
        if edits:
            sheet.apply_bulk(edits)
        sheets.append(sheet)

    doc = Document(sheets=sheets or [Sheet("Sheet1")], path=path)
    active = int(data.get("active_index") or 0)
    doc.set_active_index(active)
    doc.dirty = False
    return doc


def read_ssfs(
    path: str,
    decrypt: bool = False,
    passphrase: str = "SolidSheets",
    cancel_event: threading.Event | None = None,
    progress_cb: ProgressCallback | None = None,
) -> Document:
    """Read an `.ssfs` or `.ssfs64` document."""
    if cancel_event is not None and cancel_event.is_set():
        raise CancelledError("Cancelled")
    if progress_cb is not None:
        progress_cb(20, "")
    content = Path(path).read_text(encoding="utf-8").strip()
    if decrypt:
        content = CryptoEngine(passphrase).b64_decrypt(content)
    if progress_cb is not None:
        progress_cb(80, "")
    doc = _deserialize_document(content, path)
    if progress_cb is not None:
        progress_cb(100, "")
    return doc


def write_ssfs(
    path: str,
    doc: Document,
    encrypt: bool = False,
    passphrase: str = "SolidSheets",
    cancel_event: threading.Event | None = None,
    progress_cb: ProgressCallback | None = None,
) -> None:
    """Write a Document to `.ssfs` or `.ssfs64`."""
    if cancel_event is not None and cancel_event.is_set():
        raise CancelledError("Cancelled")
    if progress_cb is not None:
        progress_cb(30, "")
    content = _serialize_document(doc)
    if encrypt:
        content = CryptoEngine(passphrase).b64_encrypt(content)
    if cancel_event is not None and cancel_event.is_set():
        raise CancelledError("Cancelled")
    Path(path).write_text(content, encoding="utf-8")
    if progress_cb is not None:
        progress_cb(100, "")
