"""Tests for mobile/tablet/desktop responsive layout, settings integration, and manual F9 recalc."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QItemSelection, QItemSelectionModel, QPoint, Qt
from PySide6.QtWidgets import QTabWidget

from solidsheets.core.settings import AppSettings
from solidsheets.mcp.guide import build_mcp_prompt_guide
from solidsheets.ui.about_help import AboutDialog, HelpDialog
from solidsheets.ui.command_palette import CommandPaletteDialog
from solidsheets.ui.formula_presets import build_fx_presets, preview_formula
from solidsheets.ui.fx_popup import FxPopup
from solidsheets.ui.main_window import MainWindow
from solidsheets.ui.responsive import mode_for_width
from solidsheets.ui.theme import THEMES, chrome_stylesheet


@pytest.fixture
def window(qtbot):
    win = MainWindow()
    win.bridge.stop()
    try:
        yield win
    finally:
        win.document.dirty = False
        win.close()
        win.deleteLater()


def test_mode_for_width_breakpoints() -> None:
    assert mode_for_width(380) == "mobile"
    assert mode_for_width(639) == "mobile"
    assert mode_for_width(640) == "tablet"
    assert mode_for_width(1023) == "tablet"
    assert mode_for_width(1024) == "desktop"


def test_main_window_responsive_modes(window: MainWindow, qtbot) -> None:
    window.show()
    qtbot.waitExposed(window)

    assert window.graph_dock.isVisible() is False

    window.resize(1280, 820)
    qtbot.waitUntil(lambda: window.responsive.mode == "desktop", timeout=2000)
    assert window.ribbon.isVisible() is True
    assert window.mobile_header.isVisible() is False
    assert window.menuBar().isVisible() is False
    assert window.main_toolbar.isVisible() is False
    assert window.fmt_toolbar.isVisible() is False
    assert window.graph_dock.drawer_placement == "right"
    assert window.formula_bar.name_box.width() == 84
    assert window.sheet_tabs.width() >= window.centralWidget().width() - 4

    window.resize(800, 700)
    qtbot.waitUntil(lambda: window.responsive.mode == "tablet", timeout=2000)
    assert window.ribbon.isVisible() is True
    assert window.mobile_header.isVisible() is False
    assert window.menuBar().isVisible() is False
    assert window.graph_dock.drawer_placement == "right"
    assert window.formula_bar.name_box.width() == 70

    window.resize(420, 660)
    qtbot.waitUntil(lambda: window.responsive.mode == "mobile", timeout=2000)
    assert window.ribbon.isVisible() is True
    assert window.menuBar().isVisible() is False
    assert window.mobile_header.isVisible() is True
    window.ribbon._build_mobile_overflow_menu()
    assert len(window._mobile_overflow_menu.actions()) == 8
    assert all(a.menu() is None for a in window._mobile_overflow_menu.actions())
    assert window.fmt_toolbar.isVisible() is False
    assert window.graph_dock.drawer_placement == "bottom"
    assert window.formula_bar.name_box.width() == 58


def test_apply_settings_and_manual_recalculate(window: MainWindow) -> None:
    cfg = AppSettings(
        theme="high_contrast",
        density="comfortable",
        font_size=12,
        decimal_separator="comma",
        auto_recalculate=False,
        max_undo_steps=50,
    )
    window.session.apply_settings(cfg)
    assert window.theme_name == "high_contrast"
    assert window.document.auto_recalculate is False
    assert window.document.max_undo_steps == 50

    window.grid.set_raw_text(0, 0, "10")
    window.grid.set_raw_text(0, 1, "=A1*3")
    assert window.document.active_sheet.value_at(0, 1) is None
    window.session.recalculate_now()
    assert window.document.active_sheet.value_at(0, 1) == 30
    window.grid.set_raw_text(0, 0, "20")
    assert window.document.active_sheet.value_at(0, 1) == 30
    window.session.recalculate_now()
    assert window.document.active_sheet.value_at(0, 1) == 60

    # Bottom zoom slider and shortcut sync
    window.sheet_tabs.zoom_slider.setValue(130)
    assert window.sheet_tabs.zoom_label.text() == "130%"
    window.registry.get("view.zoom_out").trigger()
    assert window.sheet_tabs.zoom_slider.value() < 130


def test_single_row_bottom_bar_and_fx_presets_and_mcp_guide(window: MainWindow, qtbot) -> None:
    window.resize(1280, 820)
    window.show()
    qtbot.waitExposed(window)
    from PySide6.QtWidgets import QApplication

    QApplication.processEvents()

    # Single unified bottom bar: QStatusBar hidden, Sheet1 + '+' immediately adjacent
    assert window.statusBar().isVisible() is False
    tab_right = window.sheet_tabs.tab_bar.geometry().right()
    add_left = window.sheet_tabs.add_btn.geometry().left()
    assert 0 <= add_left - tab_right <= 12

    # QComboBox arrow icon is baked into theme stylesheet for all themes
    for tokens in THEMES.values():
        qss = chrome_stylesheet(tokens)
        assert "QComboBox::down-arrow" in qss
        assert ".png" in qss

    # Smart fx presets detect selected numeric range and compute accurate live previews
    window.grid.go_to_cell(0, 0)
    window.grid.paste_text("10\tA\t100\n20\tB\t200\n30\tC\t300")
    tl = window.grid.proxy_model.index(0, 0)
    br = window.grid.proxy_model.index(2, 0)
    window.grid.selectionModel().select(QItemSelection(tl, br), QItemSelectionModel.SelectionFlag.ClearAndSelect)
    ctx = window.session.get_fx_context()
    presets = build_fx_presets(*ctx)
    by_name = {p.name: p for p in presets}
    assert by_name["SUM"].formula == "=SUM(A1:A3)"
    assert by_name["SUM"].target_row == 3 and by_name["SUM"].target_col == 0
    assert preview_formula(window.document, 0, by_name["SUM"].formula) == "60"
    assert preview_formula(window.document, 0, by_name["AVERAGE"].formula) == "20"
    assert preview_formula(window.document, 0, by_name["COUNT"].formula) == "3"
    assert preview_formula(window.document, 0, by_name["MIN"].formula) == "10"
    assert preview_formula(window.document, 0, by_name["MAX"].formula) == "30"
    assert preview_formula(window.document, 0, by_name["MEDIAN"].formula) == "20"
    assert preview_formula(window.document, 0, by_name["PRODUCT"].formula) == "6000"
    assert preview_formula(window.document, 0, "=VLOOKUP(20, A1:C3, 3, FALSE)") == "200"
    assert preview_formula(window.document, 0, by_name["ROUND"].formula) == "10"

    # FxPopup filtering & live result display
    popup = FxPopup(window.t, window)
    popup.open_for_context(QPoint(100, 100), *ctx)
    assert popup.list_widget.count() >= 15
    popup.search_box.setText("STDEV")
    assert popup.list_widget.count() == 1
    popup.close()
    popup.deleteLater()

    # FormulaBar suppresses collapsed scrollbars and uses overlay expansion without grid jump
    assert window.formula_bar.editor.verticalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    grid_h_before = window.grid.height()
    window.formula_bar.expand_btn.setChecked(True)
    assert window.formula_bar._overlay_editor is not None
    assert window.formula_bar._overlay_editor.isVisible() is True
    assert window.grid.height() == grid_h_before
    window.formula_bar.expand_btn.setChecked(False)

    # Centered CommandPalette inside MainWindow & active screen bounds
    window.resize(700, 520)
    pal = CommandPaletteDialog(window.registry, window.t, window)
    pal.show()
    assert abs(pal.frameGeometry().center().x() - window.frameGeometry().center().x()) <= 20
    pal.close()
    pal.deleteLater()
    window.resize(1280, 820)

    # Enriched Settings options apply cleanly to model & view
    rich_cfg = AppSettings(
        density="spacious",
        default_col_width=130,
        hide_zero_values=True,
        decimal_places=2,
        smooth_scroll=False,
        ui_animations=False,
        enter_move_direction="right",
        autosave_minutes=5,
        chart_height=300,
        chart_line_width=3,
        chart_show_points=True,
    )
    window.session.apply_settings(rich_cfg)
    assert window.grid.horizontalHeader().defaultSectionSize() == 130
    assert window.grid.verticalHeader().defaultSectionSize() == 30
    window.grid.set_raw_text(4, 0, "0")
    assert window.sheet_model.data(window.sheet_model.index(4, 0)) == ""
    window.grid.set_raw_text(4, 1, "12.5")
    assert window.sheet_model.data(window.sheet_model.index(4, 1)) == "12.50"

    # About Libraries tab, 2026 copyright, and 4-column Help Formula Reference
    abt = AboutDialog(window.t, window)
    assert abt.findChild(QTabWidget).count() == 3
    assert "Copyright 2026 Berkay Gediz and SolidSheets contributors" in abt._sys_info
    assert "Meshranium" in abt._sys_info
    hlp = HelpDialog(window.t, window, lang_tag="tr")
    assert hlp.formula_table.columnCount() == 4
    assert hlp.formula_table.item(0, 3).text() != ""
    abt.deleteLater()
    hlp.deleteLater()

    # Copyable MCP prompt & matrix covers both live and disk tools
    guide = build_mcp_prompt_guide()
    assert "live_status" in guide and "live_run_chart" in guide and "read_spreadsheet" in guide

    # Theme keeps grid cells readable light paper unless apply_theme_to_grid=True
    window.session.apply_settings(AppSettings(theme="dark", apply_theme_to_grid=False))
    assert window.theme_name == "dark"
    assert window.grid.delegate._tokens.is_dark is False
    window.session.apply_settings(AppSettings(theme="dark", apply_theme_to_grid=True))
    assert window.grid.delegate._tokens.is_dark is True

    # Language switching across English, Turkish, and German
    window.session.change_language("de")
    assert window.t("save") == "Speichern"
    window.session.change_language("tr")
    assert window.t("save") == "Kaydet"
    window.session.change_language("en")
    assert window.t("save") == "Save"
