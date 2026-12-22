"""Tests for SheetModel and SheetFilterProxyModel."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from solidsheets.core.cell import cell_from_raw
from solidsheets.core.commands import SetCells
from solidsheets.core.document import Document
from solidsheets.core.formula import FormulaEngine
from solidsheets.model import SheetFilterProxyModel, SheetModel


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_sheet_model_edit_and_undo() -> None:
    _app()
    doc = Document()
    FormulaEngine.for_document(doc)
    model = SheetModel(doc)
    idx = model.index(0, 0)
    assert model.setData(idx, "42", Qt.ItemDataRole.EditRole) is True
    assert model.data(idx, Qt.ItemDataRole.DisplayRole) == "42"
    assert model.setData(model.index(1, 0), "=A1*2", Qt.ItemDataRole.EditRole) is True
    assert model.data(model.index(1, 0), Qt.ItemDataRole.DisplayRole) == "84"
    assert model.data(model.index(1, 0), Qt.ItemDataRole.EditRole) == "=A1*2"

    res = doc.undo()
    model.apply_command_result(res)
    assert model.data(model.index(1, 0), Qt.ItemDataRole.DisplayRole) == ""


def test_proxy_filter_keeps_header_and_sorts_numerically() -> None:
    _app()
    doc = Document()
    doc.apply(
        SetCells(
            0,
            [
                (0, 0, cell_from_raw("Name")),
                (0, 1, cell_from_raw("Score")),
                (1, 0, cell_from_raw("Alpha")),
                (1, 1, cell_from_raw("100")),
                (2, 0, cell_from_raw("Beta")),
                (2, 1, cell_from_raw("20")),
            ],
        )
    )
    model = SheetModel(doc)
    proxy = SheetFilterProxyModel()
    proxy.setSourceModel(model)
    proxy.set_column_filter(0, "beta", keep_header_row=True)
    visible = [
        proxy.data(proxy.index(r, 0), Qt.ItemDataRole.DisplayRole)
        for r in range(proxy.rowCount())
        if proxy.data(proxy.index(r, 0), Qt.ItemDataRole.DisplayRole)
    ]
    assert visible == ["Name", "Beta"]
    proxy.clear_filter()
    assert proxy.lessThan(model.index(2, 1), model.index(1, 1)) is True
