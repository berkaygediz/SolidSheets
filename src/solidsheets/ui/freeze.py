"""Synchronized frozen header row/column overlay views for SheetView."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableView

from solidsheets.ui.cell_delegate import CellDelegate
from solidsheets.ui.theme import ThemeTokens


class FrozenOverlayManager:
    """Manages optional frozen row-0 and column-0 QTableView overlays."""

    def __init__(self, host: QTableView, tokens: ThemeTokens) -> None:
        self._host = host
        self._tokens = tokens
        self._row_view: QTableView | None = None
        self._col_view: QTableView | None = None
        self._freeze_row = False
        self._freeze_col = False

    def set_tokens(self, tokens: ThemeTokens) -> None:
        self._tokens = tokens
        for view in (self._row_view, self._col_view):
            if view is not None:
                delegate = view.itemDelegate()
                if isinstance(delegate, CellDelegate):
                    delegate.set_tokens(tokens)
                view.viewport().update()

    def configure(self, freeze_row: bool, freeze_col: bool) -> None:
        self._freeze_row = freeze_row
        self._freeze_col = freeze_col
        if freeze_row and self._row_view is None:
            self._row_view = self._make_overlay(is_row=True)
        if freeze_col and self._col_view is None:
            self._col_view = self._make_overlay(is_row=False)

        if self._row_view is not None:
            self._row_view.setVisible(freeze_row)
        if self._col_view is not None:
            self._col_view.setVisible(freeze_col)
        self.sync_geometry()

    def _make_overlay(self, is_row: bool) -> QTableView:
        view = QTableView(self._host)
        view.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        view.setModel(self._host.model())
        view.setSelectionModel(self._host.selectionModel())
        view.setItemDelegate(CellDelegate(self._tokens, parent=view))
        view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        view.setFrameShape(QTableView.Shape.NoFrame)
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        view.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        view.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)

        if is_row:
            view.horizontalHeader().hide()
            view.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
            view.verticalHeader().setFixedWidth(self._host.verticalHeader().width())
            self._host.horizontalScrollBar().valueChanged.connect(view.horizontalScrollBar().setValue)
            self._host.horizontalHeader().sectionResized.connect(
                lambda col, _o, new: view.setColumnWidth(col, new)
            )
        else:
            view.verticalHeader().hide()
            view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
            view.horizontalHeader().setFixedHeight(self._host.horizontalHeader().height())
            self._host.verticalScrollBar().valueChanged.connect(view.verticalScrollBar().setValue)
            self._host.verticalHeader().sectionResized.connect(
                lambda row, _o, new: view.setRowHeight(row, new)
            )
        return view

    def sync_geometry(self) -> None:
        model = self._host.model()
        if model is None:
            return
        rows = model.rowCount()
        cols = model.columnCount()

        if self._row_view is not None and self._freeze_row and rows > 0:
            for r in range(1, rows):
                self._row_view.setRowHidden(r, True)
            self._row_view.setRowHidden(0, False)
            for c in range(cols):
                self._row_view.setColumnWidth(c, self._host.columnWidth(c))
            vh_w = self._host.verticalHeader().width()
            hh_h = self._host.horizontalHeader().height()
            r0_h = self._host.rowHeight(0)
            self._row_view.setRowHeight(0, r0_h)
            self._row_view.verticalHeader().setFixedWidth(vh_w)
            self._row_view.setGeometry(
                self._host.frameWidth(),
                self._host.frameWidth() + hh_h,
                self._host.viewport().width() + vh_w,
                r0_h,
            )
            self._row_view.raise_()

        if self._col_view is not None and self._freeze_col and cols > 0:
            for c in range(1, cols):
                self._col_view.setColumnHidden(c, True)
            self._col_view.setColumnHidden(0, False)
            c0_w = self._host.columnWidth(0)
            self._col_view.setColumnWidth(0, c0_w)
            vh_w = self._host.verticalHeader().width()
            hh_h = self._host.horizontalHeader().height()
            self._col_view.horizontalHeader().setFixedHeight(hh_h)
            self._col_view.setGeometry(
                self._host.frameWidth() + vh_w,
                self._host.frameWidth(),
                c0_w,
                self._host.viewport().height() + hh_h,
            )
            self._col_view.raise_()
