"""Live GUI tool schemas and handlers exposed through SolidSheetsMcpServer."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any  # MCP JSON-RPC schema & argument boundaries

from solidsheets.mcp.live_ipc import LIVE_MCP_ENDPOINT, send_live_request

LIVE_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "live_status",
        "description": "Inspect the currently open SolidSheets GUI window (path, active sheet, bounds, cursor, charts).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "live_read",
        "description": "Read evaluated cells from the open SolidSheets GUI window without requiring a disk save.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sheet": {"type": "string"},
                "start_row": {"type": "integer", "default": 0},
                "start_col": {"type": "integer", "default": 0},
                "max_rows": {"type": "integer", "default": 100},
                "max_cols": {"type": "integer", "default": 26},
            },
        },
    },
    {
        "name": "live_write_cells",
        "description": "Write cell edits ({row, col, raw} or {a1, raw}) directly into the open SolidSheets window as one undoable step.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sheet": {"type": "string"},
                "edits": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "a1": {"type": "string"},
                            "row": {"type": "integer"},
                            "col": {"type": "integer"},
                            "raw": {"type": "string"},
                        },
                        "required": ["raw"],
                    },
                },
            },
            "required": ["edits"],
        },
    },
    {
        "name": "live_format_cells",
        "description": "Format a cell range (bold, italic, underline, align, number_format, fg_color, bg_color) in the open SolidSheets window.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "range": {"type": "string"},
                "bold": {"type": "boolean"},
                "italic": {"type": "boolean"},
                "underline": {"type": "boolean"},
                "align": {"type": "string", "enum": ["auto", "left", "center", "right"]},
                "number_format": {
                    "type": "string",
                    "enum": ["general", "integer", "decimal2", "percent", "currency", "date"],
                },
                "fg_color": {"type": "string"},
                "bg_color": {"type": "string"},
            },
            "required": ["range"],
        },
    },
    {
        "name": "live_run_chart",
        "description": "Select a range and render an interactive chart in the open SolidSheets Charts dock.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {
                    "type": "string",
                    "enum": ["line", "bar", "pie", "point", "histogram", "regression"],
                },
                "range": {"type": "string"},
            },
            "required": ["kind"],
        },
    },
    {
        "name": "live_describe_stats",
        "description": "Compute descriptive statistics on the open SolidSheets window's active sheet or range.",
        "inputSchema": {
            "type": "object",
            "properties": {"sheet": {"type": "string"}, "range": {"type": "string"}},
        },
    },
    {
        "name": "live_manage_sheet",
        "description": "Add, rename, duplicate, select, clear, or delete a sheet tab in the open SolidSheets window.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "operation": {"type": "string", "enum": ["add", "rename", "duplicate", "select", "clear", "delete"]},
                "name": {"type": "string"},
                "index": {"type": "integer"},
            },
            "required": ["operation"],
        },
    },
    {
        "name": "live_clear_charts",
        "description": "Clear all chart cards from the Charts dock in the open SolidSheets window.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "live_save",
        "description": "Save the currently open workbook in SolidSheets to disk (current path or specified path).",
        "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}}},
    },
]


def make_live_handlers(
    endpoint: str = LIVE_MCP_ENDPOINT,
) -> dict[str, Callable[[dict[str, Any]], dict[str, Any]]]:
    """Build MCP tool handlers forwarding to a live SolidSheets GUI IPC endpoint."""
    return {
        "live_status": lambda args: send_live_request("status", args, endpoint=endpoint),
        "live_read": lambda args: send_live_request("read", args, endpoint=endpoint),
        "live_write_cells": lambda args: send_live_request("write_cells", args, endpoint=endpoint),
        "live_format_cells": lambda args: send_live_request("format_cells", args, endpoint=endpoint),
        "live_run_chart": lambda args: send_live_request("run_chart", args, endpoint=endpoint),
        "live_describe_stats": lambda args: send_live_request("describe_stats", args, endpoint=endpoint),
        "live_manage_sheet": lambda args: send_live_request("manage_sheet", args, endpoint=endpoint),
        "live_clear_charts": lambda args: send_live_request("clear_charts", args, endpoint=endpoint),
        "live_save": lambda args: send_live_request("save", args, endpoint=endpoint),
    }
