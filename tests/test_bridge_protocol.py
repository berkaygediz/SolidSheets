"""Meshranium bridge protocol unit tests: dispatch, normalisation, timestamps, history."""

from __future__ import annotations

from solidsheets.bridge import BridgeHistory, dispatch_envelope, encode_frame
from solidsheets.bridge.envelope import friendly_timestamp, normalize_table_payload


def test_ping_hello_capabilities() -> None:
    ping = dispatch_envelope({"v": 1, "app": "solidsheets", "action": "ping"})
    assert ping["status"] == "ok"
    assert ping["data"]["demo"] is False
    assert "import_moderation_log" in ping["data"]["capabilities"]

    for action in ("hello", "capabilities"):
        resp = dispatch_envelope({"v": 1, "app": "solidsheets", "action": action})
        assert resp["status"] == "ok"
        assert resp["data"]["protocol"] == "v1"


def test_unknown_app_and_unknown_action_rejected() -> None:
    assert dispatch_envelope({"v": 1, "app": "other", "action": "ping"})["code"] == "unknown_app"
    assert dispatch_envelope({"v": 1, "app": "solidsheets", "action": "bogus"})["code"] == "invalid_message"


def test_moderation_log_and_wordlists_normalisation() -> None:
    mod = normalize_table_payload(
        "import_moderation_log",
        {
            "source": {
                "entries": [
                    {
                        "target": "ayıp oluyo yani",
                        "action": "Remove Post",
                        "moderator": "brky35",
                        "reason": "spam",
                        "community": "Kariyer",
                        "timestamp": "2026-12-13T10:00:00Z",
                    }
                ]
            }
        },
    )
    assert mod["headers"] == ["Target", "Action", "Moderator", "Reason", "Community", "Timestamp"]
    assert mod["rows"][0][2] == "brky35"
    assert mod["rows"][0][5].startswith("2026-12-13 ")

    wl = normalize_table_payload("export_wordlists", {"lists": [{"word": "elma", "definition": "apple"}]})
    assert wl["headers"][0] == "Word"
    assert wl["rows"][0][:2] == ["elma", "apple"]


def test_friendly_timestamp_and_bounded_history() -> None:
    assert friendly_timestamp("") == ""
    assert friendly_timestamp("bad") == "bad"
    framed = encode_frame({"v": 1, "status": "ok"})
    assert int.from_bytes(framed[:4], "little") == len(framed) - 4

    hist = BridgeHistory(max_items=3)
    for i in range(5):
        hist.record(f"T{i}", "import_table", i, 2)
    assert len(hist) == 3
    assert hist.latest().title == "T4"  # type: ignore[union-attr]


def test_v2_prepare_commit_undo_and_consent_popup(qtbot) -> None:
    prep = dispatch_envelope(
        {
            "v": 2,
            "id": "v2-1",
            "app": "solidsheets",
            "action": "prepare",
            "payload": {
                "target_action": "export_wordlists",
                "title": "Ekşi Words",
                "lists": [{"word": "kalem", "definition": "pen"}],
            },
        }
    )
    assert prep["status"] == "ok" and prep["v"] == 2
    assert prep["data"]["pending_consent"] is True
    tok = prep["data"]["preview_token"]

    committed: list[dict] = []
    ok = dispatch_envelope(
        {
            "v": 2,
            "id": "v2-2",
            "app": "solidsheets",
            "action": "commit",
            "payload": {"preview_token": tok, "target": "new_sheet"},
        },
        on_table=committed.append,
    )
    assert ok["status"] == "ok" and ok["data"]["target"] == "new_sheet"
    assert len(committed) == 1

    dup = dispatch_envelope(
        {"v": 2, "id": "v2-3", "app": "solidsheets", "action": "commit", "payload": {"preview_token": tok}},
    )
    assert dup["code"] == "conflict"
    assert dispatch_envelope({"v": 99, "app": "solidsheets", "action": "ping"})["code"] == "unsupported_version"

    from solidsheets.ui.main_window import MainWindow

    win = MainWindow()
    try:
        win.resize(1100, 760)
        win.show()
        win.session.on_bridge_table(
            {
                "action": "import_table",
                "title": "Consent Check",
                "headers": ["A", "B"],
                "rows": [["1", "2"]],
            }
        )
        assert len(win.document.sheets) == 1
        assert win.document.active_sheet.value_at(0, 0) is None
        popup = getattr(win, "_meshranium_popup", None)
        assert popup is not None and popup.isVisible()
        assert popup.x() < 40 and popup.y() + popup.height() > win.height() // 2
        popup.apply_btn.click()
        assert len(win.document.sheets) == 2
        assert win.document.active_sheet.value_at(1, 0) == 1 or win.document.active_sheet.raw_at(1, 0) == "1"
        popup.undo_btn.click()
        assert len(win.document.sheets) == 1
    finally:
        win.document.dirty = False
        win.close()
