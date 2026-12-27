"""Regression tests for Meshranium v2 embedded-chart editing bridge in SolidSheets."""

from __future__ import annotations

import base64
from typing import Any

from solidsheets.bridge.envelope import CAPABILITIES, dispatch_envelope


def test_edit_embedded_chart_capability_and_dispatch() -> None:
    assert "edit_embedded_chart" in CAPABILITIES
    received: list[dict[str, Any]] = []
    sample_xlsx = b"PK\x03\x04dummy-xlsx-payload"
    resp = dispatch_envelope(
        {
            "v": 2,
            "id": "chart-edit-1",
            "app": "solidsheets",
            "action": "edit_embedded_chart",
            "payload": {
                "block_id": "chart_42",
                "title": "Quarterly Revenue",
                "xlsx_base64": base64.b64encode(sample_xlsx).decode("ascii"),
                "callback_app": "solidwriting",
                "callback_action": "apply_embedded_chart_update",
            },
        },
        on_embedded_chart=received.append,
    )
    assert resp["status"] == "ok"
    assert resp["data"]["accepted"] is True
    assert resp["data"]["block_id"] == "chart_42"
    assert resp["data"]["bytes"] == len(sample_xlsx)
    assert len(received) == 1
    assert received[0]["block_id"] == "chart_42"
    assert received[0]["xlsx_bytes"] == sample_xlsx


def test_edit_embedded_chart_rejects_invalid_payload() -> None:
    resp_missing = dispatch_envelope(
        {
            "v": 2,
            "id": "chart-edit-2",
            "app": "solidsheets",
            "action": "edit_embedded_chart",
            "payload": {"block_id": "", "xlsx_base64": ""},
        }
    )
    assert resp_missing["status"] == "error"
    assert resp_missing["code"] == "invalid_message"

    resp_bad_b64 = dispatch_envelope(
        {
            "v": 2,
            "id": "chart-edit-3",
            "app": "solidsheets",
            "action": "edit_embedded_chart",
            "payload": {"block_id": "c1", "xlsx_base64": "%%%not-base64%%%"},
        }
    )
    assert resp_bad_b64["status"] == "error"
    assert resp_bad_b64["code"] == "invalid_message"
