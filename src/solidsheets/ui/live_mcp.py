"""Qt-thread-safe Live MCP controller executing GUI commands inside MainWindow."""

from __future__ import annotations

import threading
from dataclasses import asdict
from typing import Any  # IPC payload dict boundary

from PySide6.QtCore import QItemSelection, QItemSelectionModel, QObject, Qt, Signal

from solidsheets.core.cell import cell_from_raw
from solidsheets.core.commands import (
    AddSheet,
    ClearRange,
    DeleteSheet,
    DuplicateSheet,
    RenameSheet,
    SetCells,
    SetFormat,
)
from solidsheets.core.selection import Rect, cell_to_a1, parse_a1
from solidsheets.core.stats import describe_selection
from solidsheets.io.dispatch import write_document
from solidsheets.mcp.live_ipc import LIVE_MCP_ENDPOINT, LiveMcpPipeServer


def _parse_rect(expr: str) -> Rect | None:
    if ":" in expr:
        a, b = expr.split(":", 1)
        ca, cb = parse_a1(a), parse_a1(b)
        if ca is not None and cb is not None:
            return Rect(ca[0], ca[1], cb[0], cb[1]).normalized()
        return None
    ca = parse_a1(expr)
    return Rect(ca[0], ca[1], ca[0], ca[1]) if ca is not None else None


class LiveMcpController(QObject):
    """Bridges background IPC calls onto MainWindow's Qt GUI thread."""

    _dispatch_sig = Signal(str, dict, object, object)

    def __init__(self, win, endpoint: str = LIVE_MCP_ENDPOINT) -> None:
        super().__init__(win)
        self._win = win
        self._dispatch_sig.connect(self._on_gui_dispatch, Qt.ConnectionType.QueuedConnection)
        self._server = LiveMcpPipeServer(self._handle_from_thread, endpoint=endpoint)

    @property
    def endpoint(self) -> str:
        return self._server.endpoint

    def is_running(self) -> bool:
        return self._server.is_running()

    def start(self, wait_ready_s: float = 0.0) -> bool:
        return self._server.start(wait_ready_s=wait_ready_s)

    def stop(self) -> None:
        self._server.stop()

    def _handle_from_thread(self, action: str, params: dict[str, Any]) -> dict[str, Any]:
        done = threading.Event()
        box: dict[str, Any] = {}
        self._dispatch_sig.emit(action, params, done, box)
        if not done.wait(timeout=4.5):
            raise TimeoutError("MainWindow GUI did not respond in time")
        if "error" in box:
            raise RuntimeError(str(box["error"]))
        return dict(box.get("result") or {})

    def _on_gui_dispatch(
        self,
        action: str,
        params: dict[str, Any],
        done: threading.Event,
        box: dict[str, Any],
    ) -> None:
        try:
            box["result"] = self._execute(action, params)
        except Exception as exc:  # noqa: BLE001
            box["error"] = str(exc)
        finally:
            done.set()

    def _pick_sheet(self, name: str | None):
        doc = self._win.document
        if name:
            found = doc.sheet_by_name(name)
            if found is None:
                raise ValueError(f"Unknown sheet: {name}")
            return doc.sheets.index(found), found
        return doc.active_index, doc.active_sheet

    def _execute(self, action: str, params: dict[str, Any]) -> dict[str, Any]:
        win = self._win
        doc = win.document

        if action == "status":
            r, c = win.grid.current_coord()
            return {
                "path": doc.path,
                "dirty": doc.dirty,
                "active_index": doc.active_index,
                "active_sheet": doc.active_sheet.name,
                "cursor": cell_to_a1(r, c),
                "charts_count": win.graph_dock.chart_count(),
                "sheets": [
                    {"name": s.name, "used_rows": s.used_bounds()[0], "used_cols": s.used_bounds()[1]}
                    for s in doc.sheets
                ],
            }

        if action == "read":
            _, sheet = self._pick_sheet(params.get("sheet"))
            sr = max(0, int(params.get("start_row", 0)))
            sc = max(0, int(params.get("start_col", 0)))
            ur, uc = sheet.used_bounds()
            mr = min(ur, sr + max(1, int(params.get("max_rows", 100))))
            mc = min(uc, sc + max(1, int(params.get("max_cols", 26))))
            rows = [[sheet.display_at(r, c) for c in range(sc, mc)] for r in range(sr, mr)]
            return {"sheet": sheet.name, "used_rows": ur, "used_cols": uc, "rows": rows}

        if action == "write_cells":
            idx, sheet = self._pick_sheet(params.get("sheet"))
            edits = []
            for item in params["edits"]:
                if "a1" in item and item["a1"]:
                    coord = parse_a1(str(item["a1"]))
                    if coord is None:
                        raise ValueError(f"Invalid A1 coordinate: {item['a1']}")
                    r, c = coord
                else:
                    r, c = int(item["row"]), int(item["col"])
                edits.append((r, c, cell_from_raw(str(item["raw"]))))
            win.sheet_model.apply_command_result(doc.apply(SetCells(idx, edits)))
            win.grid.apply_initial_column_widths()
            return {"sheet": sheet.name, "applied": len(edits), "used_bounds": list(sheet.used_bounds())}

        if action == "format_cells":
            rect = _parse_rect(str(params["range"]))
            if rect is None:
                raise ValueError(f"Invalid range: {params.get('range')}")
            allowed = ("bold", "italic", "underline", "align", "number_format", "fg_color", "bg_color")
            changes = {k: params[k] for k in allowed if k in params and params[k] is not None}
            win.sheet_model.apply_command_result(doc.apply(SetFormat(doc.active_index, rect, changes)))
            return {"range": rect.to_a1(), "applied": list(changes)}

        if action == "run_chart":
            kind = str(params["kind"])
            if params.get("range"):
                rect = _parse_rect(str(params["range"]))
                if rect is None:
                    raise ValueError(f"Invalid range: {params['range']}")
                tl = win.grid.proxy_model.index(rect.top, rect.left)
                br = win.grid.proxy_model.index(rect.bottom, rect.right)
                win.grid.selectionModel().select(
                    QItemSelection(tl, br), QItemSelectionModel.SelectionFlag.ClearAndSelect
                )
            win.run_chart(kind)
            return {"kind": kind, "charts_count": win.graph_dock.chart_count()}

        if action == "describe_stats":
            _, sheet = self._pick_sheet(params.get("sheet"))
            ur, uc = sheet.used_bounds()
            rng = params.get("range")
            rect = _parse_rect(str(rng)) if rng else Rect(0, 0, max(0, ur - 1), max(0, uc - 1))
            if rect is None:
                raise ValueError(f"Invalid range: {rng}")
            cols = describe_selection(sheet, rect, win.app_settings.decimal_separator)
            return {"sheet": sheet.name, "columns": [asdict(c) for c in cols]}

        if action == "manage_sheet":
            op = str(params["operation"])
            if op == "add":
                name = str(params.get("name") or win.t("sheet_default_name"))
                win.sheet_model.apply_command_result(doc.apply(AddSheet(name)))
            elif op == "duplicate":
                idx = int(params.get("index", doc.active_index))
                win.sheet_model.apply_command_result(doc.apply(DuplicateSheet(idx)))
            elif op == "rename":
                idx = int(params.get("index", doc.active_index))
                win.sheet_model.apply_command_result(doc.apply(RenameSheet(idx, str(params["name"]))))
            elif op == "select":
                if "name" in params:
                    idx, _ = self._pick_sheet(str(params["name"]))
                else:
                    idx = int(params["index"])
                win.session.select_sheet(idx)
            elif op == "clear":
                idx = self._pick_sheet(str(params["name"]))[0] if "name" in params else int(params.get("index", doc.active_index))
                ur, uc = doc.sheets[idx].used_bounds()
                if ur > 0 and uc > 0:
                    win.sheet_model.apply_command_result(
                        doc.apply(ClearRange(idx, Rect(0, 0, ur - 1, uc - 1), clear_values=True, clear_formats=True))
                    )
            elif op == "delete":
                idx = self._pick_sheet(str(params["name"]))[0] if "name" in params else int(params.get("index", doc.active_index))
                if len(doc.sheets) > 1:
                    win.sheet_model.apply_command_result(doc.apply(DeleteSheet(idx)))
            else:
                raise ValueError(f"Unknown sheet operation: {op}")
            return {"active_index": doc.active_index, "active_sheet": doc.active_sheet.name}

        if action == "clear_charts":
            win.graph_dock.clear_charts()
            return {"charts_count": win.graph_dock.chart_count()}

        if action == "save":
            target = str(params.get("path") or doc.path or "")
            if not target:
                raise ValueError("No file path set; pass 'path' to live_save")
            write_document(target, doc)
            doc.path = target
            doc.dirty = False
            win._update_title()
            return {"path": target, "saved": True}

        raise ValueError(f"Unknown action: {action}")
