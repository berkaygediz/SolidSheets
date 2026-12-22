"""End-to-end named-pipe / Unix-socket Meshranium bridge test."""

from __future__ import annotations

import json
import socket
import struct
import sys
import uuid

import pytest
from PySide6.QtWidgets import QApplication

from solidsheets.bridge import SolidSheetsMeshraniumBridge, encode_frame


def _send_windows_pipe(pipe_name: str, payload: dict) -> dict:
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    generic_rw = 0x80000000 | 0x40000000
    open_existing = 3
    invalid_handle = wintypes.HANDLE(-1).value

    handle = invalid_handle
    for _ in range(25):
        kernel32.WaitNamedPipeW(pipe_name, 200)
        handle = kernel32.CreateFileW(pipe_name, generic_rw, 0, None, open_existing, 0, None)
        if handle != invalid_handle:
            break
    assert handle != invalid_handle, "Failed to connect to test named pipe"
    try:
        frame = encode_frame(payload)
        written = ctypes.c_uint32(0)
        ok = kernel32.WriteFile(handle, frame, len(frame), ctypes.byref(written), None)
        assert ok and written.value == len(frame)

        hdr = ctypes.create_string_buffer(4)
        read_cnt = ctypes.c_uint32(0)
        ok = kernel32.ReadFile(handle, hdr, 4, ctypes.byref(read_cnt), None)
        assert ok and read_cnt.value == 4
        length = struct.unpack_from("<I", hdr.raw, 0)[0]
        body = ctypes.create_string_buffer(length)
        ok = kernel32.ReadFile(handle, body, length, ctypes.byref(read_cnt), None)
        assert ok and read_cnt.value == length
        return json.loads(body.raw[:length].decode("utf-8"))
    finally:
        kernel32.CloseHandle(handle)


def _send_unix_socket(sock_path: str, payload: dict) -> dict:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as cli:
        cli.settimeout(2.0)
        cli.connect(sock_path)
        cli.sendall(encode_frame(payload))
        hdr = cli.recv(4)
        length = struct.unpack_from("<I", hdr, 0)[0]
        chunks = []
        rem = length
        while rem > 0:
            c = cli.recv(rem)
            if not c:
                break
            chunks.append(c)
            rem -= len(c)
        return json.loads(b"".join(chunks).decode("utf-8"))


def test_bridge_end_to_end_moderation_log(qtbot) -> None:
    _ = QApplication.instance() or QApplication([])
    uid = uuid.uuid4().hex[:8]
    endpoint = (
        rf"\\.\pipe\meshranium.solidsheets.test.{uid}"
        if sys.platform == "win32"
        else f"/tmp/solidsheets-test-{uid}.sock"
    )
    bridge = SolidSheetsMeshraniumBridge(pipe_name=endpoint)
    received: list[dict] = []
    bridge.table_received.connect(received.append)
    assert bridge.start(wait_ready_s=2.0) is True
    try:
        envelope = {
            "v": 1,
            "id": "e2e-1",
            "app": "solidsheets",
            "action": "import_moderation_log",
            "payload": {
                "title": "Lemmy Log",
                "source": {
                    "entries": [
                        {
                            "target": "Post Title",
                            "action": "Remove Post",
                            "moderator": "brky35",
                            "reason": "off-topic",
                            "community": "Tech",
                            "timestamp": "2026-12-13T10:00:00Z",
                        }
                    ]
                },
            },
        }
        resp = (
            _send_windows_pipe(endpoint, envelope)
            if sys.platform == "win32"
            else _send_unix_socket(endpoint, envelope)
        )
        assert resp["status"] == "ok"
        assert resp["data"]["rows"] == 1
        qtbot.waitUntil(lambda: len(received) == 1, timeout=2000)
        table = received[0]
        assert table["headers"] == ["Target", "Action", "Moderator", "Reason", "Community", "Timestamp"]
        assert len(table["rows"][0]) == 6
        assert table["rows"][0][2] == "brky35"
        assert len(table["rows"][0][5]) == 16 and table["rows"][0][5][10] == " "
    finally:
        bridge.stop()


@pytest.fixture(scope="module", autouse=True)
def _qt_ensure():
    return QApplication.instance() or QApplication([])
