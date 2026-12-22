"""Cross-platform local IPC transport for live GUI control from the MCP server."""

from __future__ import annotations

import os
import sys
import threading
from collections.abc import Callable
from multiprocessing.connection import Client, Listener
from typing import Any  # JSON-serializable IPC command payloads

LIVE_MCP_ENDPOINT = (
    r"\\.\pipe\solidsheets.mcp" if sys.platform == "win32" else "/tmp/solidsheets.mcp.sock"
)


def send_live_request(
    action: str,
    params: dict[str, Any] | None = None,
    endpoint: str = LIVE_MCP_ENDPOINT,
    timeout: float = 5.0,
) -> dict[str, Any]:
    """Send a synchronous command to a running SolidSheets GUI window."""
    try:
        conn = Client(endpoint)
    except OSError as exc:
        raise RuntimeError(
            "SolidSheets live GUI MCP is not running. Enable 'MCP Live GUI Control' in "
            "Tools > Settings > Meshranium, MCP & CLI while SolidSheets is open."
        ) from exc
    try:
        conn.send({"action": action, "params": params or {}})
        if not conn.poll(timeout):
            raise TimeoutError("Timed out waiting for SolidSheets GUI response.")
        resp = conn.recv()
        if not isinstance(resp, dict):
            raise RuntimeError("Invalid response from SolidSheets GUI.")
        if not resp.get("ok"):
            raise RuntimeError(str(resp.get("error") or "Live GUI command failed"))
        return dict(resp.get("result") or {})
    finally:
        conn.close()


class LiveMcpPipeServer:
    """Background IPC listener that forwards live MCP commands to a GUI callback."""

    def __init__(
        self,
        handler: Callable[[str, dict[str, Any]], dict[str, Any]],
        endpoint: str = LIVE_MCP_ENDPOINT,
    ) -> None:
        self._handler = handler
        self._endpoint = endpoint
        self._stop_ev = threading.Event()
        self._ready_ev = threading.Event()
        self._thread: threading.Thread | None = None
        self._listener: Listener | None = None

    @property
    def endpoint(self) -> str:
        return self._endpoint

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, wait_ready_s: float = 0.0) -> bool:
        if self.is_running():
            return True
        self._stop_ev.clear()
        self._ready_ev.clear()
        self._thread = threading.Thread(target=self._serve, name="SolidSheetsLiveMCP", daemon=True)
        self._thread.start()
        if wait_ready_s > 0:
            self._ready_ev.wait(timeout=wait_ready_s)
        return True

    def stop(self) -> None:
        self._stop_ev.set()
        if self.is_running():
            try:
                c = Client(self._endpoint)
                c.close()
            except OSError:
                pass
            if self._thread is not None:
                self._thread.join(timeout=1.5)
        if sys.platform != "win32" and os.path.exists(self._endpoint):
            try:
                os.unlink(self._endpoint)
            except OSError:
                pass

    def _serve(self) -> None:
        if sys.platform != "win32" and os.path.exists(self._endpoint):
            try:
                os.unlink(self._endpoint)
            except OSError:
                pass
        try:
            self._listener = Listener(self._endpoint)
        except OSError:
            self._ready_ev.set()
            return
        self._ready_ev.set()
        try:
            while not self._stop_ev.is_set():
                try:
                    conn = self._listener.accept()
                except OSError:
                    break
                if self._stop_ev.is_set():
                    conn.close()
                    break
                try:
                    if conn.poll(2.0):
                        msg = conn.recv()
                        if isinstance(msg, dict) and "action" in msg:
                            try:
                                res = self._handler(str(msg["action"]), dict(msg.get("params") or {}))
                                conn.send({"ok": True, "result": res})
                            except Exception as exc:  # noqa: BLE001
                                conn.send({"ok": False, "error": str(exc)})
                except (EOFError, OSError):
                    pass
                finally:
                    conn.close()
        finally:
            if self._listener is not None:
                try:
                    self._listener.close()
                except OSError:
                    pass
                self._listener = None
