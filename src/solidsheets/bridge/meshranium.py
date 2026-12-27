"""Meshranium Connect v1 named-pipe / Unix-socket transport server."""

from __future__ import annotations

import json
import os
import socket
import struct
import sys
import threading
import time
from typing import Any  # ctypes / pipe boundary

from PySide6.QtCore import QObject, Signal

from solidsheets.bridge.envelope import (
    CAPABILITIES,
    MAX_FRAME_BYTES,
    PIPE_NAME_UNIX,
    PIPE_NAME_WINDOWS,
    PROTOCOL_VERSION,
    dispatch_envelope,
    encode_frame,
)
from solidsheets.bridge.envelope import (
    friendly_timestamp as _friendly_timestamp,
)
from solidsheets.bridge.envelope import (
    normalize_table_payload as _normalize_table_payload,
)

__all__ = [
    "CAPABILITIES",
    "MAX_FRAME_BYTES",
    "PIPE_NAME_UNIX",
    "PIPE_NAME_WINDOWS",
    "PROTOCOL_VERSION",
    "SolidSheetsMeshraniumBridge",
    "_friendly_timestamp",
    "_normalize_table_payload",
    "dispatch_envelope",
    "encode_frame",
]


def _read_exact_win(kernel32: Any, handle: Any, size: int) -> bytes:
    import ctypes

    chunks: list[bytes] = []
    remaining = size
    read_cnt = ctypes.c_uint32(0)
    while remaining > 0:
        buf = ctypes.create_string_buffer(remaining)
        ok = kernel32.ReadFile(handle, buf, remaining, ctypes.byref(read_cnt), None)
        if not ok or read_cnt.value == 0:
            raise EOFError("Pipe closed")
        chunks.append(buf.raw[: read_cnt.value])
        remaining -= read_cnt.value
    return b"".join(chunks)


def _write_exact_win(kernel32: Any, handle: Any, data: bytes) -> None:
    import ctypes

    view = memoryview(data)
    offset = 0
    written = ctypes.c_uint32(0)
    while offset < len(data):
        chunk = bytes(view[offset:])
        ok = kernel32.WriteFile(handle, chunk, len(chunk), ctypes.byref(written), None)
        if not ok or written.value == 0:
            raise EOFError("Pipe write failed")
        offset += written.value


class SolidSheetsMeshraniumBridge(QObject):
    """Background Meshranium named-pipe/socket listener emitting Qt table signals."""

    table_received = Signal(dict)
    embedded_chart_requested = Signal(dict)

    def __init__(
        self,
        parent: QObject | None = None,
        pipe_name: str | None = None,
    ) -> None:
        super().__init__(parent)
        self._stop_ev = threading.Event()
        self._ready_ev = threading.Event()
        self._thread: threading.Thread | None = None
        self._running = False
        self._endpoint = pipe_name or (
            PIPE_NAME_WINDOWS if sys.platform == "win32" else PIPE_NAME_UNIX
        )

    @property
    def endpoint(self) -> str:
        return self._endpoint

    def is_running(self) -> bool:
        return self._running

    def start(self, wait_ready_s: float = 0.0) -> bool:
        if self._thread is not None and self._thread.is_alive():
            return True
        self._stop_ev.clear()
        self._ready_ev.clear()
        self._running = True
        self._thread = threading.Thread(
            target=self._serve_loop, name="SolidSheetsMeshranium", daemon=True
        )
        self._thread.start()
        if wait_ready_s > 0:
            self._ready_ev.wait(timeout=wait_ready_s)
        return True

    def stop(self) -> None:
        self._stop_ev.set()
        self._running = False
        if sys.platform == "win32":
            try:
                import ctypes
                from ctypes import wintypes

                k32 = ctypes.WinDLL("kernel32", use_last_error=True)
                k32.CreateFileW.restype = wintypes.HANDLE
                h = k32.CreateFileW(self._endpoint, 0x80000000 | 0x40000000, 0, None, 3, 0, None)
                if h != wintypes.HANDLE(-1).value:
                    k32.CloseHandle(h)
            except Exception:
                pass
        elif os.path.exists(self._endpoint):
            try:
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                sock.settimeout(0.2)
                sock.connect(self._endpoint)
                sock.close()
            except OSError:
                pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None

    def _handle_raw_request(self, body: bytes) -> bytes:
        try:
            raw = json.loads(body.decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            resp = {
                "v": PROTOCOL_VERSION,
                "id": "",
                "status": "error",
                "code": "invalid_json",
                "message": str(exc),
            }
            return encode_frame(resp)
        resp = dispatch_envelope(
            raw,
            on_table=lambda d: self.table_received.emit(d),
            endpoint=self._endpoint,
            on_embedded_chart=lambda d: self.embedded_chart_requested.emit(d),
        )
        return encode_frame(resp)

    def _serve_loop(self) -> None:
        if sys.platform == "win32":
            self._serve_windows()
        else:
            self._serve_unix()
        self._running = False

    def _serve_windows(self) -> None:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        pipe_duplex = 0x00000003
        pipe_byte_wait = 0x00000000
        invalid_handle = wintypes.HANDLE(-1).value
        error_pipe_connected = 535

        kernel32.CreateNamedPipeW.restype = wintypes.HANDLE
        kernel32.ConnectNamedPipe.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
        kernel32.ReadFile.argtypes = [
            wintypes.HANDLE,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
            ctypes.c_void_p,
        ]
        kernel32.WriteFile.argtypes = [
            wintypes.HANDLE,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
            ctypes.c_void_p,
        ]
        kernel32.FlushFileBuffers.argtypes = [wintypes.HANDLE]
        kernel32.DisconnectNamedPipe.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

        while not self._stop_ev.is_set():
            handle = kernel32.CreateNamedPipeW(
                self._endpoint,
                pipe_duplex,
                pipe_byte_wait,
                8,
                65536,
                65536,
                250,
                None,
            )
            if handle == invalid_handle:
                self._ready_ev.set()
                time.sleep(0.25)
                continue
            self._ready_ev.set()
            try:
                connected = kernel32.ConnectNamedPipe(handle, None)
                if not connected and ctypes.get_last_error() != error_pipe_connected:
                    time.sleep(0.05)
                    continue
                if self._stop_ev.is_set():
                    break
                hdr = _read_exact_win(kernel32, handle, 4)
                length = struct.unpack_from("<I", hdr, 0)[0]
                if length <= MAX_FRAME_BYTES:
                    body = _read_exact_win(kernel32, handle, length)
                    out = self._handle_raw_request(body)
                    _write_exact_win(kernel32, handle, out)
                    kernel32.FlushFileBuffers(handle)
                kernel32.DisconnectNamedPipe(handle)
            except Exception:
                pass
            finally:
                kernel32.CloseHandle(handle)

    def _serve_unix(self) -> None:
        if os.path.exists(self._endpoint):
            try:
                os.unlink(self._endpoint)
            except OSError:
                self._ready_ev.set()
                return
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.settimeout(0.5)
        try:
            srv.bind(self._endpoint)
            srv.listen(8)
            self._ready_ev.set()
            while not self._stop_ev.is_set():
                try:
                    conn, _ = srv.accept()
                except TimeoutError:
                    continue
                with conn:
                    hdr = conn.recv(4)
                    if len(hdr) < 4:
                        continue
                    length = struct.unpack_from("<I", hdr, 0)[0]
                    if length > MAX_FRAME_BYTES:
                        continue
                    chunks: list[bytes] = []
                    rem = length
                    while rem > 0:
                        chunk = conn.recv(rem)
                        if not chunk:
                            break
                        chunks.append(chunk)
                        rem -= len(chunk)
                    if rem == 0:
                        conn.sendall(self._handle_raw_request(b"".join(chunks)))
        finally:
            srv.close()
            if os.path.exists(self._endpoint):
                try:
                    os.unlink(self._endpoint)
                except OSError:
                    pass
