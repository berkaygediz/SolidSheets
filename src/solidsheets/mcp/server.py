"""Qt-free MCP JSON-RPC 2.0 stdio server exposing SolidSheets spreadsheet tools."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from dataclasses import asdict
from typing import Any  # JSON-RPC envelope payloads at MCP stdio boundary

from solidsheets import __version__
from solidsheets.core.cell import cell_from_raw
from solidsheets.core.commands import SetCells
from solidsheets.core.formula import FormulaEngine
from solidsheets.core.selection import Rect, cell_to_a1, parse_a1
from solidsheets.core.stats import describe_selection
from solidsheets.io.dispatch import read_document, write_document
from solidsheets.mcp.live_ipc import LIVE_MCP_ENDPOINT
from solidsheets.mcp.live_tools import LIVE_TOOL_SCHEMAS, make_live_handlers

_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "list_sheets",
        "description": "List worksheet names, active sheet index, and used bounds in a file.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    },
    {
        "name": "read_spreadsheet",
        "description": "Read a rectangular slice of cells from a spreadsheet file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "sheet": {"type": "string"},
                "start_row": {"type": "integer", "default": 0},
                "start_col": {"type": "integer", "default": 0},
                "max_rows": {"type": "integer", "default": 100},
                "max_cols": {"type": "integer", "default": 26},
            },
            "required": ["path"],
        },
    },
    {
        "name": "write_cells",
        "description": "Apply cell edits ({row, col, raw}) to a spreadsheet file and save it.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "sheet": {"type": "string"},
                "edits": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "row": {"type": "integer"},
                            "col": {"type": "integer"},
                            "raw": {"type": "string"},
                        },
                        "required": ["row", "col", "raw"],
                    },
                },
            },
            "required": ["path", "edits"],
        },
    },
    {
        "name": "evaluate_formula",
        "description": "Evaluate a formula string (e.g. =SUM(A1:A10)) or A1 reference against a file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "expr_or_cell": {"type": "string"},
                "sheet": {"type": "string"},
            },
            "required": ["path", "expr_or_cell"],
        },
    },
    {
        "name": "describe_stats",
        "description": "Compute descriptive statistics (mean, median, std, quartiles) for numeric columns.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "sheet": {"type": "string"},
                "range": {"type": "string"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "search_spreadsheet",
        "description": "Search cells across sheets for matching text and return coordinates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "query": {"type": "string"},
                "sheet": {"type": "string"},
                "match_case": {"type": "boolean", "default": False},
            },
            "required": ["path", "query"],
        },
    },
    {
        "name": "convert_spreadsheet",
        "description": "Convert between CSV, SSFS, SSFS64, XLSX, JSON, and Markdown formats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
            },
            "required": ["input_path", "output_path"],
        },
    },
    *LIVE_TOOL_SCHEMAS,
]


def _parse_range_str(expr: str) -> Rect | None:
    if ":" in expr:
        a, b = expr.split(":", 1)
        ca, cb = parse_a1(a), parse_a1(b)
        if ca is not None and cb is not None:
            return Rect(ca[0], ca[1], cb[0], cb[1]).normalized()
        return None
    ca = parse_a1(expr)
    return Rect(ca[0], ca[1], ca[0], ca[1]) if ca is not None else None


def _pick_sheet(doc, sheet_name: str | None):
    if sheet_name:
        target = doc.sheet_by_name(sheet_name)
        if target is None:
            raise ValueError(f"Unknown sheet: {sheet_name}")
        return doc.sheets.index(target), target
    return doc.active_index, doc.active_sheet


class SolidSheetsMcpServer:
    """Handles MCP JSON-RPC 2.0 requests for SolidSheets."""

    def __init__(self, live_endpoint: str = LIVE_MCP_ENDPOINT) -> None:
        self._handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
            "list_sheets": self._tool_list_sheets,
            "read_spreadsheet": self._tool_read_spreadsheet,
            "write_cells": self._tool_write_cells,
            "evaluate_formula": self._tool_evaluate_formula,
            "describe_stats": self._tool_describe_stats,
            "search_spreadsheet": self._tool_search_spreadsheet,
            "convert_spreadsheet": self._tool_convert_spreadsheet,
            **make_live_handlers(live_endpoint),
        }

    def handle_request(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        """Process a single JSON-RPC 2.0 message; returns None for notifications."""
        method = msg.get("method")
        req_id = msg.get("id")
        if method == "notifications/initialized" or req_id is None:
            return None
        try:
            if method == "initialize":
                return self._ok(
                    req_id,
                    {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "solidsheets", "version": __version__},
                        "instructions": (
                            "Use live_* tools to control the open SolidSheets GUI window directly "
                            "(never inspect source code). Typical flow: live_clear_charts -> "
                            "live_manage_sheet (add/rename/clear/delete/select) -> live_write_cells "
                            "-> live_format_cells -> live_run_chart."
                        ),
                    },
                )
            if method == "ping":
                return self._ok(req_id, {})
            if method == "tools/list":
                return self._ok(req_id, {"tools": _TOOL_SCHEMAS})
            if method == "tools/call":
                params = msg.get("params") or {}
                name = str(params.get("name", ""))
                args = dict(params.get("arguments") or {})
                handler = self._handlers.get(name)
                if handler is None:
                    return self._err(req_id, -32601, f"Unknown tool: {name}")
                result = handler(args)
                return self._ok(
                    req_id,
                    {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]},
                )
            return self._err(req_id, -32601, f"Unsupported method: {method}")
        except Exception as exc:  # noqa: BLE001 - surface JSON-RPC error instead of crashing stdio
            return self._err(req_id, -32000, str(exc))

    @staticmethod
    def _ok(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    @staticmethod
    def _err(req_id: Any, code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}

    def _tool_list_sheets(self, args: dict[str, Any]) -> dict[str, Any]:
        doc = read_document(str(args["path"]))
        return {
            "active_index": doc.active_index,
            "sheets": [
                {"name": s.name, "used_rows": s.used_bounds()[0], "used_cols": s.used_bounds()[1]}
                for s in doc.sheets
            ],
        }

    def _tool_read_spreadsheet(self, args: dict[str, Any]) -> dict[str, Any]:
        doc = read_document(str(args["path"]))
        FormulaEngine.for_document(doc).recalculate_document()
        _, sheet = _pick_sheet(doc, args.get("sheet"))
        sr = max(0, int(args.get("start_row", 0)))
        sc = max(0, int(args.get("start_col", 0)))
        ur, uc = sheet.used_bounds()
        mr = min(ur, sr + max(1, int(args.get("max_rows", 100))))
        mc = min(uc, sc + max(1, int(args.get("max_cols", 26))))
        rows = [[sheet.display_at(r, c) for c in range(sc, mc)] for r in range(sr, mr)]
        return {"sheet": sheet.name, "used_rows": ur, "used_cols": uc, "rows": rows}

    def _tool_write_cells(self, args: dict[str, Any]) -> dict[str, Any]:
        path = str(args["path"])
        doc = read_document(path)
        FormulaEngine.for_document(doc).recalculate_document()
        idx, sheet = _pick_sheet(doc, args.get("sheet"))
        edits = [(int(e["row"]), int(e["col"]), cell_from_raw(str(e["raw"]))) for e in args["edits"]]
        doc.apply(SetCells(idx, edits))
        write_document(path, doc)
        return {"sheet": sheet.name, "applied": len(edits), "used_bounds": list(sheet.used_bounds())}

    def _tool_evaluate_formula(self, args: dict[str, Any]) -> dict[str, Any]:
        doc = read_document(str(args["path"]))
        engine = FormulaEngine.for_document(doc)
        engine.recalculate_document()
        _, sheet = _pick_sheet(doc, args.get("sheet"))
        expr = str(args["expr_or_cell"]).strip()
        if expr.startswith("="):
            val = engine.evaluate_expression(expr, sheet.name)
            return {"expression": expr, "value": val}
        coord = parse_a1(expr)
        if coord is None:
            raise ValueError(f"Expected '=FORMULA' or A1 reference, got: {expr}")
        r, c = coord
        return {"cell": expr.upper(), "raw": sheet.raw_at(r, c), "value": sheet.value_at(r, c)}

    def _tool_describe_stats(self, args: dict[str, Any]) -> dict[str, Any]:
        doc = read_document(str(args["path"]))
        FormulaEngine.for_document(doc).recalculate_document()
        _, sheet = _pick_sheet(doc, args.get("sheet"))
        ur, uc = sheet.used_bounds()
        rng = args.get("range")
        rect = _parse_range_str(str(rng)) if rng else Rect(0, 0, max(0, ur - 1), max(0, uc - 1))
        if rect is None:
            raise ValueError(f"Invalid range: {rng}")
        return {"sheet": sheet.name, "columns": [asdict(s) for s in describe_selection(sheet, rect)]}

    def _tool_search_spreadsheet(self, args: dict[str, Any]) -> dict[str, Any]:
        doc = read_document(str(args["path"]))
        FormulaEngine.for_document(doc).recalculate_document()
        query = str(args["query"])
        match_case = bool(args.get("match_case", False))
        needle = query if match_case else query.casefold()
        target_sheets = [doc.sheet_by_name(args["sheet"])] if args.get("sheet") else doc.sheets
        matches: list[dict[str, object]] = []
        for s in target_sheets:
            if s is None:
                continue
            for r, c, cell in s.iter_populated():
                disp = cell.display_text
                hay = disp if match_case else disp.casefold()
                if needle in hay:
                    matches.append({"sheet": s.name, "a1": cell_to_a1(r, c), "row": r, "col": c, "value": disp})
        return {"count": len(matches), "matches": matches[:200]}

    def _tool_convert_spreadsheet(self, args: dict[str, Any]) -> dict[str, Any]:
        inp = str(args["input_path"])
        out = str(args["output_path"])
        doc = read_document(inp)
        FormulaEngine.for_document(doc).recalculate_document()
        write_document(out, doc)
        return {"input": inp, "output": out, "sheets": len(doc.sheets)}


def run_stdio_server() -> int:
    """Run the line-delimited JSON-RPC 2.0 MCP server on UTF-8 stdin/stdout."""
    for stream in (sys.stdin, sys.stdout):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            reconf(encoding="utf-8", errors="replace")
    server = SolidSheetsMcpServer()
    for line in sys.stdin:
        text = line.strip()
        if not text:
            continue
        try:
            msg = json.loads(text)
        except json.JSONDecodeError as exc:
            resp: dict[str, Any] | None = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": str(exc)},
            }
        else:
            resp = server.handle_request(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0
