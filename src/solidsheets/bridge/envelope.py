"""Meshranium Connect v1/v2 protocol framing, payload normalisation, and dispatch."""

from __future__ import annotations

import base64
import datetime
import json
import struct
import sys
from collections.abc import Callable
from threading import Lock
from time import monotonic
from typing import Any  # JSON envelope boundary
from uuid import uuid4

PROTOCOL_VERSION = 1
PROTOCOL_VERSION_V2 = 2
SUPPORTED_VERSIONS: tuple[int, ...] = (PROTOCOL_VERSION, PROTOCOL_VERSION_V2)
MAX_FRAME_BYTES = 8 * 1024 * 1024
PIPE_NAME_WINDOWS = r"\\.\pipe\meshranium.solidsheets"
PIPE_NAME_UNIX = "/tmp/solidsheets.sock"

FRIENDLY_ERROR_CODES: tuple[str, ...] = (
    "app_not_running",
    "unsupported_action",
    "unsupported_version",
    "permission_denied",
    "conflict",
    "preview_expired",
    "invalid_message",
    "unknown_app",
)

TYPED_TEMPLATES: tuple[str, ...] = (
    "eksi.entries",
    "eksi.entry",
    "eksi.wordlists",
    "kick.chat",
    "kick.stream",
    "moderation.report",
)

CAPABILITIES = (
    "ping",
    "hello",
    "capabilities",
    "prepare",
    "commit",
    "undo",
    "import_table",
    "export_wordlists",
    "import_moderation_log",
    "edit_embedded_chart",
)

_PREVIEW_TTL_SECONDS = 300.0
_STAGED_LOCK = Lock()
_STAGED_TABLES: dict[str, dict[str, Any]] = {}


def encode_frame(obj: dict[str, Any]) -> bytes:
    """Encode a JSON response object with a 4-byte little-endian length header."""
    body = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(body) > MAX_FRAME_BYTES:
        raise ValueError(f"Frame too large: {len(body)}")
    return struct.pack("<I", len(body)) + body


def friendly_timestamp(raw: Any) -> str:
    """Format an ISO timestamp as `YYYY-MM-DD HH:MM` in local time."""
    text = str(raw or "").strip()
    if not text:
        return ""
    try:
        cleaned = text.replace("Z", "+00:00")
        dt = datetime.datetime.fromisoformat(cleaned)
        if dt.tzinfo is not None:
            dt = dt.astimezone()
        return dt.strftime("%Y-%m-%d %H:%M")
    except (ValueError, TypeError):
        return text


def normalize_table_payload(action: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Normalise an incoming Meshranium payload into `{action, title, headers, rows}`."""
    raw_src = payload.get("source")
    source = raw_src if isinstance(raw_src, dict) else payload
    title = str(source.get("title") or payload.get("title") or action).strip()
    headers: list[str] = []
    rows: list[list[str]] = []

    if action == "export_wordlists":
        lists_raw = source.get("lists") or source.get("words") or source.get("items") or []
        headers = ["Word", "Definition", "List / Tag", "Notes"]
        if isinstance(lists_raw, list):
            for entry in lists_raw:
                if isinstance(entry, dict):
                    rows.append(
                        [
                            str(entry.get("word") or entry.get("term") or ""),
                            str(entry.get("definition") or entry.get("meaning") or ""),
                            str(entry.get("list") or entry.get("category") or "Default"),
                            str(entry.get("notes") or entry.get("example") or ""),
                        ]
                    )
                else:
                    rows.append([str(entry), "", "Default", ""])
    elif action == "import_moderation_log":
        entries = source.get("entries") or source.get("items") or payload.get("items") or []
        community = str(source.get("community") or payload.get("community") or "")
        headers = ["Target", "Action", "Moderator", "Reason", "Community", "Timestamp"]
        if isinstance(entries, list):
            for entry in entries:
                if isinstance(entry, dict):
                    rows.append(
                        [
                            str(entry.get("target") or entry.get("user") or entry.get("name") or ""),
                            str(entry.get("action") or entry.get("type") or "note"),
                            str(entry.get("moderator") or entry.get("mod") or ""),
                            str(entry.get("reason") or entry.get("note") or ""),
                            str(entry.get("community") or community),
                            friendly_timestamp(
                                entry.get("timestamp") or entry.get("created_at") or ""
                            ),
                        ]
                    )
                else:
                    rows.append([str(entry), "note", "", "", community, ""])
    else:
        raw_table = source.get("table") if isinstance(source.get("table"), dict) else source
        if isinstance(raw_table.get("headers"), list):
            headers = [str(h) for h in raw_table["headers"]]
        if isinstance(raw_table.get("rows"), list):
            for row in raw_table["rows"]:
                if isinstance(row, (list, tuple)):
                    rows.append([str(c) for c in row])
        elif isinstance(source.get("items"), list):
            headers = ["Item", "Detail"]
            for item in source["items"]:
                if isinstance(item, dict):
                    rows.append(
                        [
                            str(item.get("name") or item.get("title") or item.get("id") or ""),
                            str(item.get("value") or item.get("url") or item.get("category") or ""),
                        ]
                    )
                else:
                    rows.append([str(item), ""])
    return {"action": action, "title": title, "headers": headers, "rows": rows}


def dispatch_envelope(
    raw: dict[str, Any],
    on_table: Callable[[dict[str, Any]], None] | None = None,
    endpoint: str | None = None,
    on_undo: Callable[[], bool] | None = None,
    on_embedded_chart: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Validate and dispatch one v1/v2 Meshranium request envelope."""
    if not isinstance(raw, dict):
        return {
            "v": PROTOCOL_VERSION,
            "id": "",
            "status": "error",
            "code": "invalid_message",
            "message": "Object expected",
        }
    req_v_raw = raw.get("v", PROTOCOL_VERSION)
    try:
        rv = int(req_v_raw)
    except (TypeError, ValueError):
        rv = 0
    if rv not in SUPPORTED_VERSIONS:
        return {
            "v": PROTOCOL_VERSION,
            "id": str(raw.get("id") or "").strip(),
            "status": "error",
            "code": "unsupported_version",
            "message": f"Unsupported protocol version {req_v_raw!r}",
        }
    req_id = str(raw.get("id") or "").strip()
    action = str(raw.get("action") or "").strip()
    if action in ("ping", "hello", "capabilities") and not req_id:
        req_id = "probe"
    app = str(raw.get("app") or "").strip().lower()
    if app not in ("solidsheets", "*"):
        return {
            "v": rv,
            "id": req_id,
            "status": "error",
            "code": "unknown_app",
            "message": f"Unsupported app {app!r}",
        }
    if action in ("ping", "hello", "capabilities"):
        default_pipe = PIPE_NAME_WINDOWS if sys.platform == "win32" else PIPE_NAME_UNIX
        return {
            "v": rv,
            "id": req_id,
            "status": "ok",
            "data": {
                "ok": True,
                "demo": False,
                "app": "solidsheets",
                "protocol": f"v{rv}",
                "supported_versions": list(SUPPORTED_VERSIONS),
                "pipe": endpoint or default_pipe,
                "capabilities": list(CAPABILITIES),
                "typed_templates": list(TYPED_TEMPLATES),
                "max_frame_bytes": MAX_FRAME_BYTES,
            },
        }
    if action == "prepare":
        payload = raw.get("payload") if isinstance(raw.get("payload"), dict) else {}
        inner_action = str(payload.get("target_action") or "import_table").strip()
        table_data = normalize_table_payload(inner_action, payload)
        token = uuid4().hex[:12]
        with _STAGED_LOCK:
            _STAGED_TABLES[token] = {
                "table_data": table_data,
                "created_at": monotonic(),
                "committed": False,
            }
        return {
            "v": rv,
            "id": req_id,
            "status": "ok",
            "data": {
                "pending_consent": True,
                "preview_token": token,
                "title": table_data["title"],
                "headers": table_data["headers"],
                "rows": len(table_data["rows"]),
                "sample_rows": table_data["rows"][:3],
                "target_options": ["new_sheet", "active_sheet_append", "active_cell"],
                "expires_in_s": int(_PREVIEW_TTL_SECONDS),
            },
        }
    if action == "commit":
        payload = raw.get("payload") if isinstance(raw.get("payload"), dict) else {}
        token = str(payload.get("preview_token") or "").strip()
        target = str(payload.get("target") or "new_sheet").strip()
        with _STAGED_LOCK:
            entry = _STAGED_TABLES.get(token)
            if entry is None:
                return {
                    "v": rv,
                    "id": req_id,
                    "status": "error",
                    "code": "conflict",
                    "message": "No prepared preview matches preview_token.",
                }
            if monotonic() - float(entry["created_at"]) > _PREVIEW_TTL_SECONDS:
                _STAGED_TABLES.pop(token, None)
                return {
                    "v": rv,
                    "id": req_id,
                    "status": "error",
                    "code": "preview_expired",
                    "message": "Prepared preview expired before commit.",
                }
            if entry.get("committed"):
                return {
                    "v": rv,
                    "id": req_id,
                    "status": "error",
                    "code": "conflict",
                    "message": "Preview token already committed.",
                }
            entry["committed"] = True
            table_data = dict(entry["table_data"], target=target)
        if callable(on_table):
            on_table(table_data)
        return {
            "v": rv,
            "id": req_id,
            "status": "ok",
            "data": {
                "app": "SolidSheets",
                "imported": True,
                "target": target,
                "title": table_data["title"],
                "rows": len(table_data["rows"]),
            },
        }
    if action == "undo":
        if callable(on_undo) and on_undo():
            return {"v": rv, "id": req_id, "status": "ok", "data": {"undone": True}}
        return {
            "v": rv,
            "id": req_id,
            "status": "error",
            "code": "conflict",
            "message": "No Meshranium operation available to undo.",
        }
    if action == "edit_embedded_chart":
        payload = raw.get("payload") if isinstance(raw.get("payload"), dict) else {}
        block_id = str(payload.get("block_id") or "").strip()
        data_b64 = payload.get("xlsx_base64")
        if not block_id or not isinstance(data_b64, str) or not data_b64.strip():
            return {
                "v": rv,
                "id": req_id,
                "status": "error",
                "code": "invalid_message",
                "message": "edit_embedded_chart requires block_id and xlsx_base64.",
            }
        try:
            xlsx_bytes = base64.b64decode(data_b64, validate=True)
        except Exception as exc:  # noqa: BLE001
            return {
                "v": rv,
                "id": req_id,
                "status": "error",
                "code": "invalid_message",
                "message": f"Invalid xlsx_base64: {exc}",
            }
        if len(xlsx_bytes) > MAX_FRAME_BYTES:
            return {
                "v": rv,
                "id": req_id,
                "status": "error",
                "code": "invalid_message",
                "message": "Embedded chart workbook exceeds size limit.",
            }
        chart_req = {
            "block_id": block_id,
            "title": str(payload.get("title") or "Chart Data").strip() or "Chart Data",
            "xlsx_bytes": xlsx_bytes,
            "callback_app": str(payload.get("callback_app") or "solidwriting").strip(),
            "callback_action": str(
                payload.get("callback_action") or "apply_embedded_chart_update"
            ).strip(),
        }
        if callable(on_embedded_chart):
            on_embedded_chart(chart_req)
        return {
            "v": rv,
            "id": req_id,
            "status": "ok",
            "data": {
                "app": "SolidSheets",
                "accepted": True,
                "block_id": block_id,
                "bytes": len(xlsx_bytes),
            },
        }
    if action in ("import_table", "export_wordlists", "import_moderation_log"):
        payload = raw.get("payload") if isinstance(raw.get("payload"), dict) else {}
        table_data = normalize_table_payload(action, payload)
        if isinstance(raw.get("target"), str) and raw["target"].strip():
            table_data["target"] = raw["target"].strip()
        if callable(on_table):
            on_table(table_data)
        return {
            "v": rv,
            "id": req_id,
            "status": "ok",
            "data": {
                "app": "SolidSheets",
                "imported": True,
                "action": action,
                "title": table_data["title"],
                "rows": len(table_data["rows"]),
                "lists": len(table_data["rows"]) if action == "export_wordlists" else 0,
            },
        }
    return {
        "v": rv,
        "id": req_id,
        "status": "error",
        "code": "invalid_message",
        "message": f"Unknown SolidSheets action {action!r}",
    }
