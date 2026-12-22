"""Structured JSON and GitHub-flavored Markdown exporters for Documents."""

from __future__ import annotations

import json
import threading
from pathlib import Path

from solidsheets.core.document import Document
from solidsheets.io.csv_io import CancelledError, ProgressCallback


def _sheet_rows(sheet) -> list[list[str]]:
    ur, uc = sheet.used_bounds()
    if ur == 0 or uc == 0:
        return []
    return [[sheet.display_at(r, c) for c in range(uc)] for r in range(ur)]


def write_json(
    path: str,
    doc: Document,
    cancel_event: threading.Event | None = None,
    progress_cb: ProgressCallback | None = None,
) -> None:
    """Export all sheets in `doc` as `{sheets: {name: {headers, rows}}}` JSON."""
    payload: dict[str, object] = {"active_sheet": doc.active_sheet.name, "sheets": {}}
    sheets_map: dict[str, object] = {}
    total = max(1, len(doc.sheets))
    for idx, sheet in enumerate(doc.sheets):
        if cancel_event is not None and cancel_event.is_set():
            raise CancelledError("Cancelled")
        rows = _sheet_rows(sheet)
        headers = rows[0] if rows else []
        body = rows[1:] if len(rows) > 1 else []
        sheets_map[sheet.name] = {"headers": headers, "rows": body}
        if progress_cb is not None:
            progress_cb(min(95, int((idx + 1) * 95 / total)), "")
    payload["sheets"] = sheets_map
    Path(path).write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    if progress_cb is not None:
        progress_cb(100, "")


def _esc_md(text: str) -> str:
    return text.replace("|", "\\|").replace("\r\n", " ").replace("\n", " ")


def write_markdown(
    path: str,
    doc: Document,
    cancel_event: threading.Event | None = None,
    progress_cb: ProgressCallback | None = None,
) -> None:
    """Export all sheets in `doc` as GitHub-flavored Markdown tables."""
    parts: list[str] = []
    total = max(1, len(doc.sheets))
    for idx, sheet in enumerate(doc.sheets):
        if cancel_event is not None and cancel_event.is_set():
            raise CancelledError("Cancelled")
        parts.append(f"## {sheet.name}\n")
        rows = _sheet_rows(sheet)
        if not rows:
            parts.append("_Empty sheet_\n")
        else:
            cols = max(len(r) for r in rows)
            header = [_esc_md(rows[0][c] if c < len(rows[0]) else "") for c in range(cols)]
            parts.append("| " + " | ".join(header) + " |\n")
            parts.append("| " + " | ".join("---" for _ in range(cols)) + " |\n")
            for row in rows[1:]:
                cells = [_esc_md(row[c] if c < len(row) else "") for c in range(cols)]
                parts.append("| " + " | ".join(cells) + " |\n")
        parts.append("\n")
        if progress_cb is not None:
            progress_cb(min(95, int((idx + 1) * 95 / total)), "")
    Path(path).write_text("".join(parts).rstrip() + "\n", encoding="utf-8")
    if progress_cb is not None:
        progress_cb(100, "")
