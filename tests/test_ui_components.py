"""Tests for GraphDock, FormulaBar, CommandPalette, Dialogs, IoController, and Printing."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings, QTimer
from PySide6.QtGui import QPdfWriter
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QProgressBar, QPushButton

from solidsheets.charts import build_chart
from solidsheets.core.cell import cell_from_raw
from solidsheets.core.commands import SetCells
from solidsheets.core.document import Document
from solidsheets.io import IoTask
from solidsheets.io.csv_io import CancelledError
from solidsheets.io.pdf_export import render_sheet_to_device
from solidsheets.locales import load_locale
from solidsheets.ui.about_help import AboutDialog
from solidsheets.ui.actions import ActionRegistry
from solidsheets.ui.clipboard import build_cell_context_menu
from solidsheets.ui.command_palette import CommandPaletteDialog
from solidsheets.ui.dialogs import CsvImportDialog, HelpDialog, ShortcutsDialog
from solidsheets.ui.formula_bar import FormulaBar, toggle_absolute_ref_at_cursor
from solidsheets.ui.graph_dock import MAX_CHART_HISTORY, MIN_DOCK_WIDTH, GraphDock
from solidsheets.ui.io_controller import IoController
from solidsheets.ui.sheet_view import SheetView


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


def _t(key: str) -> str:
    return load_locale("en").get(key, key)


def test_graph_dock_minimum_width_and_bounded_history(qt_app) -> None:
    dock = GraphDock(_t)
    assert dock.minimumWidth() >= MIN_DOCK_WIDTH >= 380
    requested: list[str] = []
    dock.chartRequested.connect(requested.append)
    dock._quick_btns[0][0].click()
    assert requested == ["line"]

    first = build_chart("line", [1, 2, 3])
    card = dock.add_chart(first)
    assert first.widget.maximumHeight() == 260
    assert card.sizePolicy().verticalPolicy().name == "Maximum"

    # Expand chart modal restores widget cleanly back into its card without disappearing
    dock.show()
    QTimer.singleShot(
        30,
        lambda: [d.accept() for d in qt_app.topLevelWidgets() if isinstance(d, QDialog) and d.isVisible()],
    )
    dock._expand_chart(first, card.layout(), 260)
    assert first.widget.parentWidget() is card
    assert first.widget.isVisible() is True
    assert first.widget.maximumHeight() == 260

    for i in range(MAX_CHART_HISTORY + 5):
        res = build_chart("line", [1, 2, float(i + 3)])
        dock.add_chart(res)
    assert dock.chart_count() == MAX_CHART_HISTORY
    dock.clear_charts()
    assert dock.chart_count() == 0
    dock.deleteLater()


def test_formula_bar_f4_cycle(qt_app) -> None:
    text = "=A1+B2"
    text, pos = toggle_absolute_ref_at_cursor(text, 2)
    assert text == "=$A$1+B2"
    text, pos = toggle_absolute_ref_at_cursor(text, pos - 1)
    assert text == "=A$1+B2"
    text, pos = toggle_absolute_ref_at_cursor(text, pos - 1)
    assert text == "=$A1+B2"
    text, _ = toggle_absolute_ref_at_cursor(text, pos - 1)
    assert text == "=A1+B2"

    bar = FormulaBar(_t)
    bar.set_cell(2, 3, "=SUM(A1:A2)")
    assert bar.name_box.text() == "D3"
    bar.deleteLater()


def test_command_palette_filters_and_triggers(qt_app) -> None:
    triggered: list[str] = []
    reg = ActionRegistry(None, _t)
    reg.register("file.new", "new", lambda: triggered.append("new"), category_key="menu_file")
    reg.register("file.save", "save", lambda: triggered.append("save"), category_key="menu_file")
    pal = CommandPaletteDialog(reg, _t)
    pal.search.setText("save")
    assert pal.list_widget.count() == 1
    pal._run_item(pal.list_widget.item(0))
    assert triggered == ["save"]
    pal.deleteLater()


def test_dialogs_and_csv_preview(qt_app, tmp_path: Path) -> None:
    csv_file = tmp_path / "preview.csv"
    csv_file.write_text("A;B\n1;2\n3;4\n", encoding="utf-8")
    csv_dlg = CsvImportDialog(str(csv_file), _t)
    assert csv_dlg.selected_options().delimiter == ";"
    assert csv_dlg.preview_table.rowCount() == 3
    csv_dlg.deleteLater()

    sc = ShortcutsDialog(_t)
    hlp = HelpDialog(_t)
    abt = AboutDialog(_t)
    assert sc.windowTitle() and hlp.windowTitle() and abt.windowTitle()
    total_fns = hlp.formula_table.rowCount()
    assert total_fns >= 25
    assert hlp.mcp_tools_table.rowCount() >= 15
    hlp.formula_search.setText("VLOOKUP")
    assert hlp.formula_table.rowCount() == 1
    assert hlp.formula_table.item(0, 0).text() == "VLOOKUP"
    sc.deleteLater()
    hlp.deleteLater()
    abt.deleteLater()


def test_cell_context_menu_submenus_populated(qt_app) -> None:
    view = SheetView(translator=_t)
    menu = build_cell_context_menu(view, _t)
    submenus = [act.menu() for act in menu.actions() if act.menu() is not None]
    assert len(submenus) == 4  # Borders, Charts, Rows, Columns
    for sub in submenus:
        assert len(sub.actions()) >= 3
    view.deleteLater()


def test_io_controller_confirm_discard_and_worker_cancel(qt_app, monkeypatch, tmp_path: Path) -> None:
    parent = QPushButton()
    pb = QProgressBar(parent)
    btn = QPushButton(parent)
    ctrl = IoController(parent, QSettings(), _t, pb, btn, lambda _m, _t: None)

    doc = Document()
    assert ctrl.confirm_discard(doc) is True
    doc.dirty = True
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.StandardButton.No)
    assert ctrl.confirm_discard(doc) is False
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.StandardButton.Yes)
    assert ctrl.confirm_discard(doc) is True

    cancelled: list[bool] = []
    task = IoTask(lambda ev, _cb: (_ for _ in ()).throw(CancelledError("stop")) if ev.is_set() else None)
    task.cancel()
    task.signals.cancelled.connect(lambda: cancelled.append(True))
    task.run()
    qt_app.processEvents()
    assert cancelled == [True]

    # Paginated QPdfWriter render smoke check (shared with QPrintPreviewDialog)
    doc.apply(SetCells(0, [(0, 0, cell_from_raw("Item")), (1, 0, cell_from_raw("123"))]))
    out_pdf = tmp_path / "printer_out.pdf"
    writer = QPdfWriter(str(out_pdf))
    render_sheet_to_device(writer, doc.active_sheet, title="Print Test")
    assert out_pdf.exists() and out_pdf.stat().st_size > 100
    _ = time
    parent.deleteLater()
