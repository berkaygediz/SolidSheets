"""Tests for virtualised SheetView: clipboard, undoable paste, fill, freeze, navigation."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QItemSelection, QItemSelectionModel
from PySide6.QtWidgets import QApplication

from solidsheets.core.document import Document
from solidsheets.core.formula import FormulaEngine
from solidsheets.model import SheetModel
from solidsheets.ui.sheet_view import SheetView


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def view(qt_app) -> SheetView:
    doc = Document()
    FormulaEngine.for_document(doc)
    model = SheetModel(doc)
    return SheetView(model=model)


def test_copy_paste_and_single_undo_step(view: SheetView) -> None:
    view.go_to_cell(0, 0)
    assert view.paste_text("10\t20\n=A1+B1\t40") is True
    assert view.raw_text(0, 0) == "10"
    assert view.raw_text(1, 0) == "=A1+B1"
    assert view.source_model.sheet.value_at(1, 0) == 30
    assert len(view.source_model.document.undo_stack) == 1

    res = view.source_model.document.undo()
    view.source_model.apply_command_result(res)
    assert view.raw_text(0, 0) == ""
    assert view.raw_text(1, 0) == ""


def test_copy_rectangular_range_tsv(view: SheetView) -> None:
    view.go_to_cell(0, 0)
    view.paste_text("a\tb\nc\td")
    tl = view.proxy_model.index(0, 0)
    br = view.proxy_model.index(1, 1)
    view.selectionModel().select(QItemSelection(tl, br), QItemSelectionModel.SelectionFlag.ClearAndSelect)
    assert view.copy_selection() == "a\tb\nc\td"


def test_paste_values_only_strips_formula(view: SheetView) -> None:
    view.go_to_cell(0, 0)
    view.paste_text("=1+1\t5", values_only=True)
    assert view.raw_text(0, 0) == ""
    assert view.raw_text(0, 1) == "5"


def test_fill_down_and_fill_right(view: SheetView) -> None:
    view.set_raw_text(0, 0, "seed")
    tl = view.proxy_model.index(0, 0)
    br = view.proxy_model.index(2, 0)
    view.selectionModel().select(QItemSelection(tl, br), QItemSelectionModel.SelectionFlag.ClearAndSelect)
    view.fill_down()
    assert view.raw_text(2, 0) == "seed"

    br2 = view.proxy_model.index(0, 2)
    view.selectionModel().select(QItemSelection(tl, br2), QItemSelectionModel.SelectionFlag.ClearAndSelect)
    view.fill_right()
    assert view.raw_text(0, 2) == "seed"


def test_freeze_panes_and_used_range_selection(view: SheetView) -> None:
    view.resize(600, 400)
    view.set_raw_text(3, 4, "end")
    view.set_freeze_panes(True, True)
    assert view.source_model.sheet.frozen_rows == 1
    assert view.source_model.sheet.frozen_cols == 1
    view.select_used_range()
    rect = view.selected_rect()
    assert rect is not None
    assert rect.bottom >= 3 and rect.right >= 4
