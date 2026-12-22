"""Tests for the Qt-free MCP JSON-RPC 2.0 server and all 7 exposed spreadsheet tools."""

from __future__ import annotations

import json
from pathlib import Path

from solidsheets.mcp import SolidSheetsMcpServer


def _call_tool(srv: SolidSheetsMcpServer, req_id: int, name: str, arguments: dict) -> dict:
    resp = srv.handle_request(
        {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
    )
    assert resp is not None and "result" in resp, resp
    return json.loads(resp["result"]["content"][0]["text"])


def test_mcp_initialize_list_and_all_tools(tmp_path: Path) -> None:
    srv = SolidSheetsMcpServer()
    init = srv.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init is not None
    assert init["result"]["protocolVersion"] == "2024-11-05"
    assert srv.handle_request({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None

    tools_resp = srv.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert tools_resp is not None
    names = {t["name"] for t in tools_resp["result"]["tools"]}
    assert names == {
        "list_sheets",
        "read_spreadsheet",
        "write_cells",
        "evaluate_formula",
        "describe_stats",
        "search_spreadsheet",
        "convert_spreadsheet",
        "live_status",
        "live_read",
        "live_write_cells",
        "live_format_cells",
        "live_run_chart",
        "live_describe_stats",
        "live_manage_sheet",
        "live_clear_charts",
        "live_save",
    }

    csv_path = tmp_path / "book.csv"
    csv_path.write_text("Name,Val\nA,10\nB,20\n", encoding="utf-8")

    listed = _call_tool(srv, 3, "list_sheets", {"path": str(csv_path)})
    assert listed["sheets"][0]["used_rows"] == 3

    _call_tool(
        srv,
        4,
        "write_cells",
        {"path": str(csv_path), "edits": [{"row": 3, "col": 0, "raw": "C"}, {"row": 3, "col": 1, "raw": "30"}]},
    )

    read_res = _call_tool(srv, 5, "read_spreadsheet", {"path": str(csv_path)})
    assert read_res["used_rows"] == 4
    assert read_res["rows"][3] == ["C", "30"]

    ev_res = _call_tool(srv, 6, "evaluate_formula", {"path": str(csv_path), "expr_or_cell": "=SUM(B2:B4)"})
    assert ev_res["value"] == 60

    st_res = _call_tool(srv, 7, "describe_stats", {"path": str(csv_path)})
    assert st_res["columns"][0]["mean"] == 20.0

    sr_res = _call_tool(srv, 8, "search_spreadsheet", {"path": str(csv_path), "query": "30"})
    assert sr_res["count"] == 1 and sr_res["matches"][0]["a1"] == "B4"

    md_path = tmp_path / "out.md"
    conv_res = _call_tool(srv, 9, "convert_spreadsheet", {"input_path": str(csv_path), "output_path": str(md_path)})
    assert conv_res["sheets"] == 1 and md_path.exists()


def test_mcp_live_gui_control_e2e(qtbot, tmp_path: Path) -> None:
    import sys
    import threading

    from solidsheets.ui.live_mcp import LiveMcpController
    from solidsheets.ui.main_window import MainWindow

    endpoint = (
        rf"\\.\pipe\solidsheets.mcp.test.{id(tmp_path)}"
        if sys.platform == "win32"
        else str(tmp_path / "live_mcp.sock")
    )
    win = MainWindow()
    win.bridge.stop()
    ctrl = LiveMcpController(win, endpoint=endpoint)
    assert win.app_settings.meshranium_enabled is False
    assert win.app_settings.mcp_live_enabled is False
    ctrl.start(wait_ready_s=2.0)

    try:
        srv = SolidSheetsMcpServer(live_endpoint=endpoint)
        results: dict[str, dict] = {}
        errors: list[Exception] = []

        def _worker() -> None:
            try:
                results["write"] = _call_tool(
                    srv,
                    10,
                    "live_write_cells",
                    {
                        "edits": [
                            {"a1": "A1", "raw": "Item"},
                            {"a1": "B1", "raw": "Value"},
                            {"a1": "A2", "raw": "Alpha"},
                            {"a1": "B2", "raw": "10"},
                            {"a1": "A3", "raw": "Beta"},
                            {"a1": "B3", "raw": "30"},
                            {"a1": "B4", "raw": "=SUM(B2:B3)"},
                        ]
                    },
                )
                results["fmt"] = _call_tool(
                    srv, 11, "live_format_cells", {"range": "A1:B1", "bold": True}
                )
                results["read"] = _call_tool(srv, 12, "live_read", {})
                results["chart"] = _call_tool(
                    srv, 13, "live_run_chart", {"kind": "bar", "range": "A1:B3"}
                )
                results["stats"] = _call_tool(
                    srv, 14, "live_describe_stats", {"range": "A1:B3"}
                )
                results["sheet"] = _call_tool(
                    srv, 15, "live_manage_sheet", {"operation": "add", "name": "Summary"}
                )
                results["status"] = _call_tool(srv, 16, "live_status", {})
                out_file = tmp_path / "live_saved.ssfs"
                results["save"] = _call_tool(srv, 17, "live_save", {"path": str(out_file)})
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        t = threading.Thread(target=_worker, daemon=True)
        t.start()
        qtbot.waitUntil(lambda: not t.is_alive(), timeout=5000)
        assert not errors, errors

        assert results["write"]["applied"] == 7
        assert results["read"]["rows"][3] == ["", "40"]
        assert results["chart"]["charts_count"] == 1
        assert results["stats"]["columns"][0]["mean"] == 20.0
        assert results["sheet"]["active_sheet"] == "Summary"
        assert results["status"]["dirty"] is True
        assert results["save"]["saved"] is True
    finally:
        ctrl.stop()
        win.document.dirty = False
        win.close()
        win.deleteLater()


def test_mcp_utf8_turkish_roundtrip_over_stdio(tmp_path: Path) -> None:
    import io
    import json
    import sys

    from solidsheets.mcp.server import run_stdio_server

    csv_path = tmp_path / "tupras.csv"
    csv_path.write_text("Kalem,2026T\nNet satış,1502775\n", encoding="utf-8")

    req = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 99,
            "method": "tools/call",
            "params": {
                "name": "write_cells",
                "arguments": {
                    "path": str(csv_path),
                    "edits": [{"row": 2, "col": 0, "raw": "Tüpraş Brüt Kâr - 3Ç26"}],
                },
            },
        },
        ensure_ascii=False,
    )

    old_in, old_out = sys.stdin, sys.stdout
    sys.stdin = io.StringIO(req + "\n")
    sys.stdout = io.StringIO()
    try:
        assert run_stdio_server() == 0
        out_line = sys.stdout.getvalue().strip()
    finally:
        sys.stdin, sys.stdout = old_in, old_out

    assert "applied" in out_line
    saved = csv_path.read_text(encoding="utf-8")
    assert "Tüpraş Brüt Kâr - 3Ç26" in saved
    assert "Ã" not in saved
