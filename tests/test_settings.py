"""Tests for AppSettings normalization, serialization, and responsive SettingsDialog."""

from __future__ import annotations

from solidsheets.core.settings import AppSettings
from solidsheets.ui.settings_dialog import SettingsDialog


def test_app_settings_clamps_bounds() -> None:
    raw = {
        "theme": "unknown_theme",
        "language": "en",
        "density": "mega",
        "font_size": 99,
        "decimal_separator": "semi",
        "formula_cache_size": 10,
        "stream_chunk_size": 999999,
        "max_undo_steps": 1,
        "default_chart_sort": "random",
        "max_chart_history": 200,
    }
    cfg = AppSettings.from_dict(raw)
    assert cfg.theme == "system"
    assert cfg.density == "compact"
    assert cfg.font_size == 18
    assert cfg.row_height == 22
    assert cfg.decimal_separator == "auto"
    assert cfg.formula_cache_size == 1024
    assert cfg.stream_chunk_size == 20000
    assert cfg.max_undo_steps == 20
    assert cfg.default_chart_sort == "none"
    assert cfg.max_chart_history == 50
    assert AppSettings().meshranium_enabled is False
    assert AppSettings().mcp_live_enabled is False


def test_app_settings_comfortable_roundtrip() -> None:
    cfg = AppSettings(
        theme="dark",
        language="tr",
        density="comfortable",
        font_size=12,
        show_gridlines=False,
        alternating_rows=False,
        decimal_separator="comma",
        auto_recalculate=False,
        formula_cache_size=4096,
        stream_chunk_size=5000,
        max_undo_steps=300,
        default_chart_sort="desc",
        max_chart_history=15,
        meshranium_enabled=False,
    ).normalized()
    assert cfg.row_height == 26
    loaded = AppSettings.from_dict(cfg.to_dict())
    assert loaded == cfg


def test_settings_dialog_apply_and_restore_defaults(qtbot) -> None:
    initial = AppSettings(theme="dark", density="comfortable", font_size=12, decimal_separator="comma")
    cleared: list[bool] = []
    applied: list[AppSettings] = []

    dlg = SettingsDialog(
        current=initial,
        translator=lambda key: key,
        bridge_endpoint=r"\\.\pipe\test",
        on_clear_bridge_history=lambda: cleared.append(True),
    )
    qtbot.addWidget(dlg)
    dlg.settingsApplied.connect(lambda s: applied.append(s))

    assert dlg.theme_combo.currentData() == "dark"
    assert dlg.density_combo.currentData() == "comfortable"
    assert dlg.font_spin.value() == 12
    assert dlg.dec_combo.currentData() == "comma"

    dlg._restore_defaults()
    assert dlg.theme_combo.currentData() == "system"
    assert dlg.density_combo.currentData() == "compact"
    assert dlg.dec_combo.currentData() == "auto"

    dlg._emit_apply()
    assert len(applied) == 1
    assert applied[0].theme == "system"

    # Simulate narrow (mobile) top category strip vs wider (desktop) left vertical sidebar rail
    dlg.show()
    qtbot.waitExposed(dlg)
    dlg.resize(420, 500)
    qtbot.waitUntil(lambda: dlg.view._compact is True, timeout=2000)
    assert dlg.view._nav_scroll.isVisible() is True
    assert dlg.view._rail.isVisible() is False
    assert dlg.view._nav_scroll.height() == 44

    dlg.resize(700, 500)
    qtbot.waitUntil(lambda: dlg.view._compact is False, timeout=2000)
    assert dlg.view._rail.isVisible() is True
    assert dlg.view._nav_scroll.isVisible() is False
