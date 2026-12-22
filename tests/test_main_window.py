"""Behavioural pytest-qt tests for MainWindow workflows."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QItemSelection, QItemSelectionModel, Qt

from solidsheets.ui.main_window import MainWindow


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


def test_main_window_new_and_dirty_title(window: MainWindow) -> None:
    assert "SolidSheets" in window.windowTitle()
    window.grid.set_raw_text(0, 0, "hello")
    assert window.document.dirty is True
    assert window.windowTitle().startswith("*")


def test_main_window_paste_and_undo(window: MainWindow) -> None:
    window.grid.go_to_cell(0, 0)
    assert window.grid.paste_text("10\t20\n30\t40") is True
    assert window.document.active_sheet.raw_at(1, 1) == "40"
    window.undo()
    assert window.document.active_sheet.raw_at(1, 1) == ""
    window.redo()
    assert window.document.active_sheet.raw_at(1, 1) == "40"


def test_main_window_save_and_open_async(window: MainWindow, qtbot, tmp_path: Path) -> None:
    target = tmp_path / "test_book.ssfs"
    window.grid.set_raw_text(0, 0, "ColA")
    window.grid.set_raw_text(1, 0, "99")
    window.document.path = str(target)
    window.save_document(save_as=False)
    qtbot.waitUntil(lambda: target.exists() and not window.document.dirty, timeout=3000)

    window.document.dirty = False
    window.new_document()
    assert window.document.active_sheet.raw_at(0, 0) == ""

    window.open_file(str(target))
    qtbot.waitUntil(lambda: window.document.active_sheet.raw_at(1, 0) == "99", timeout=3000)


def test_main_window_theme_switch(window: MainWindow) -> None:
    window.session.set_theme("dark")
    assert window.theme_name == "dark"
    window.session.set_theme("high_contrast")
    assert window.theme_name == "high_contrast"
    for expected in ("frutiger_aero", "win98", "luna", "aqua", "light"):
        window.session.cycle_theme()
        assert window.theme_name == expected


def test_main_window_language_switch_and_rtl(window: MainWindow) -> None:
    window.session.change_language("tr")
    assert window.t("save") == "Kaydet"
    assert window.layoutDirection() == Qt.LayoutDirection.LeftToRight

    window.session.change_language("ar")
    assert window.layoutDirection() == Qt.LayoutDirection.RightToLeft
    assert window.grid.layoutDirection() == Qt.LayoutDirection.LeftToRight

    window.session.change_language("en")
    assert window.layoutDirection() == Qt.LayoutDirection.LeftToRight


def test_main_window_find_and_replace_across_sheets(window: MainWindow) -> None:
    window.grid.set_raw_text(0, 0, "alpha")
    window.session.add_sheet()
    window.grid.set_raw_text(0, 0, "alpha-2")

    window.session.show_find_replace(replace=True)
    assert window.find_dialog is not None
    window.find_dialog.chk_all_sheets.setChecked(True)
    window.find_dialog.find_input.setText("alpha")
    window.find_dialog.replace_input.setText("beta")
    count = window.find_dialog.replace_all()
    assert count == 2
    assert window.document.sheets[0].raw_at(0, 0) == "beta"
    assert window.document.sheets[1].raw_at(0, 0) == "beta-2"
    window.find_dialog.close()


def test_main_window_chart_generation(window: MainWindow) -> None:
    window.grid.go_to_cell(0, 0)
    window.grid.paste_text("10\n20\n30\n40")
    tl = window.grid.proxy_model.index(0, 0)
    br = window.grid.proxy_model.index(3, 0)
    window.grid.selectionModel().select(QItemSelection(tl, br), QItemSelectionModel.SelectionFlag.ClearAndSelect)
    window.run_chart("bar")
    assert window.graph_dock.chart_count() == 1


def test_main_window_bridge_ingest(window: MainWindow) -> None:
    window.session.on_bridge_table(
        {
            "title": "Bridge Test",
            "action": "import_table",
            "headers": ["K", "V"],
            "rows": [["FPS", "120"]],
            "target": "active_cell",
        }
    )
    # Zero silent writes until user confirms in consent popup.
    assert window.document.active_sheet.raw_at(0, 0) == ""
    popup = getattr(window, "_meshranium_popup", None)
    assert popup is not None and not popup.isHidden()
    popup.apply_btn.click()
    assert window.document.active_sheet.raw_at(0, 0) == "K"
    assert window.document.active_sheet.raw_at(1, 1) == "120"
    assert len(window.bridge_history) == 1


def test_main_window_formatting_and_freeze(window: MainWindow) -> None:
    window.grid.go_to_cell(0, 0)
    window.grid.set_raw_text(0, 0, "12.5")
    window.toggle_format_flag("bold")
    window.apply_format(number_format="currency")
    assert window.document.active_sheet.format_at(0, 0).bold is True
    assert window.document.active_sheet.display_at(0, 0) == "$12.50"

    window.registry.get("view.freeze_row").setChecked(True)
    window.toggle_freeze()
    assert window.document.active_sheet.frozen_rows == 1


def test_main_window_goto_and_formula_bar(window: MainWindow) -> None:
    window.formula_bar.name_box.setText("C4")
    window.formula_bar.name_box.returnPressed.emit()
    assert window.grid.current_coord() == (3, 2)
    window.formula_bar.editor.setPlainText("=2+3")
    window.formula_bar.formulaCommitted.emit("=2+3")
    assert window.document.active_sheet.value_at(3, 2) == 5
