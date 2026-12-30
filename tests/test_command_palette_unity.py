"""Regression tests for unified window-bounded CommandPaletteDialog in SolidSheets."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMainWindow

from solidsheets.ui.actions import ActionRegistry
from solidsheets.ui.command_palette import CommandPaletteDialog


def _t(key: str) -> str:
    return key.replace("_", " ").title()


def test_command_palette_stays_bounded_inside_parent_and_supports_multi_token_search(qtbot) -> None:
    win = QMainWindow()
    win.resize(960, 640)
    win.move(180, 90)
    win.show()
    qtbot.addWidget(win)
    qtbot.wait(20)

    triggered: list[str] = []
    reg = ActionRegistry(win, _t)
    reg.register("sort.asc", "sort_ascending", lambda: triggered.append("sort"), category_key="menu_data")
    reg.register("file.save", "save_workbook", lambda: triggered.append("save"), category_key="menu_file")

    pal = CommandPaletteDialog(reg, _t, win)
    qtbot.addWidget(pal)
    pal.show()
    qtbot.wait(20)

    # Backdrop stays bounded inside the parent MainWindow
    assert pal.geometry().topLeft() == win.geometry().topLeft()
    assert pal.width() == win.width()
    assert pal.height() == win.height()

    # Vector close button carries no raw character text and uses pointing cursor
    assert pal.close_btn.text() == ""
    assert pal.close_btn.cursor().shape() == Qt.CursorShape.PointingHandCursor

    # Multi-token search matches across category + label
    pal.search.setText("data asc")
    assert pal.list_widget.count() == 1
    pal._run_item(pal.list_widget.item(0))
    assert triggered == ["sort"]


def test_command_palette_mobile_compact_touch_targets(qtbot) -> None:
    win = QMainWindow()
    win.resize(400, 760)
    win.show()
    qtbot.addWidget(win)
    qtbot.wait(20)

    reg = ActionRegistry(win, _t)
    reg.register("file.new", "new_workbook", lambda: None, category_key="menu_file")
    pal = CommandPaletteDialog(reg, _t, win)
    qtbot.addWidget(pal)
    assert pal.search.minimumHeight() >= 44
    assert pal.close_btn.height() >= 40
    assert pal.card.width() <= win.width()
