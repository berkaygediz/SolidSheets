"""Virtualised QTableView spreadsheet surface with clipboard, freeze panes, and menus."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import (
    QItemSelection,
    QItemSelectionModel,
    QModelIndex,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtWidgets import QAbstractItemView, QTableView

import solidsheets.core.commands as cmds
from solidsheets.core.cell import cell_from_raw
from solidsheets.core.selection import Rect
from solidsheets.model.proxy import SheetFilterProxyModel
from solidsheets.model.sheet_model import SheetModel
from solidsheets.ui.cell_delegate import CellDelegate
from solidsheets.ui.clipboard import (
    build_cell_context_menu,
    clear_rect,
    copy_rect_as_tsv,
    fill_rect,
    paste_tsv_at,
)
from solidsheets.ui.freeze import FrozenOverlayManager
from solidsheets.ui.header_menus import show_column_header_menu, show_row_header_menu
from solidsheets.ui.theme import LIGHT, ThemeTokens
from solidsheets.ui.touch_scroll import install_touch_scroll, uninstall_touch_scroll


class SheetView(QTableView):
    """Virtualised spreadsheet view operating on SheetModel via SheetFilterProxyModel."""

    currentCoordChanged = Signal(int, int)
    selectionStatsChanged = Signal(object, int, float, float)
    filterRequested = Signal(int)
    chartRequested = Signal(str)
    statsRequested = Signal()
    zoomRequested = Signal(float)

    def __init__(
        self,
        model: SheetModel | None = None,
        tokens: ThemeTokens = LIGHT,
        translator: Callable[[str], str] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._t = translator or (lambda k: k)
        self._tokens = tokens
        self.source_model = model or SheetModel(tokens=tokens, parent=self)
        self.proxy_model = SheetFilterProxyModel(self)
        self.proxy_model.setSourceModel(self.source_model)
        self.setModel(self.proxy_model)

        self.delegate = CellDelegate(tokens=tokens, parent=self)
        self.setItemDelegate(self.delegate)
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
            | QAbstractItemView.EditTrigger.AnyKeyPressed
        )
        self.setAlternatingRowColors(True)
        self.setShowGrid(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.horizontalHeader().setStretchLastSection(False)
        self.horizontalHeader().setDefaultSectionSize(100)
        self.verticalHeader().setDefaultSectionSize(tokens.row_height)
        self.setWordWrap(False)

        self.horizontalHeader().setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.horizontalHeader().customContextMenuRequested.connect(self._on_col_header_menu)
        self.verticalHeader().setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.verticalHeader().customContextMenuRequested.connect(self._on_row_header_menu)

        self._smooth_scroll_enabled = True
        self._enter_direction = "down"
        self._freeze_mgr = FrozenOverlayManager(self, tokens)
        self._scroll_targets: dict[str, float | None] = {"v": None, "h": None}
        self._scroll_timer = QTimer(self)
        self._scroll_timer.setInterval(16)
        self._scroll_timer.timeout.connect(self._tick_smooth_scroll)
        self.selectionModel().currentChanged.connect(self._on_current_changed)
        self.selectionModel().selectionChanged.connect(self._emit_selection_stats)
        self.horizontalHeader().sectionResized.connect(
            lambda col, _o, new: self.source_model.sheet.col_widths.__setitem__(col, new)
        )
        self.verticalHeader().sectionResized.connect(
            lambda row, _o, new: self.source_model.sheet.row_heights.__setitem__(row, new)
        )

    def set_translator(self, translator: Callable[[str], str]) -> None:
        self._t = translator

    def set_tokens(self, tokens: ThemeTokens) -> None:
        self._tokens = tokens
        self.source_model.set_tokens(tokens)
        self.delegate.set_tokens(tokens)
        self._freeze_mgr.set_tokens(tokens)
        self.viewport().update()

    def set_touch_mode(
        self,
        enabled: bool,
        desktop_row_height: int = 23,
        density: str = "auto",
    ) -> None:
        """Enable kinetic touch scrolling and larger row targets on mobile or touch mode."""
        if enabled:
            touch_h = 32 if density == "compact" else (42 if density == "normal" else 34)
            self.verticalHeader().setDefaultSectionSize(touch_h)
            install_touch_scroll(self, horizontal=True, vertical=True)
        else:
            self.verticalHeader().setDefaultSectionSize(desktop_row_height)
            uninstall_touch_scroll(self)

    def _to_source(self, proxy_index: QModelIndex) -> tuple[int, int]:
        src = self.proxy_model.mapToSource(proxy_index)
        return src.row(), src.column()

    def current_coord(self) -> tuple[int, int]:
        idx = self.currentIndex()
        return self._to_source(idx) if idx.isValid() else (0, 0)

    def go_to_cell(self, row: int, col: int) -> None:
        sheet = self.source_model.sheet
        row = max(0, min(sheet.row_count - 1, row))
        col = max(0, min(sheet.col_count - 1, col))
        proxy_idx = self.proxy_model.mapFromSource(self.source_model.index(row, col))
        if not proxy_idx.isValid():
            return
        self.setCurrentIndex(proxy_idx)
        self.selectionModel().select(proxy_idx, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        self.scrollTo(proxy_idx, QAbstractItemView.ScrollHint.EnsureVisible)

    def raw_text(self, row: int, col: int) -> str:
        return self.source_model.sheet.raw_at(row, col)

    def set_raw_text(self, row: int, col: int, text: str) -> None:
        doc = self.source_model.document
        fmt = self.source_model.sheet.format_at(row, col)
        res = doc.apply(cmds.SetCells(self.source_model.sheet_index, [(row, col, cell_from_raw(text, fmt=fmt))]))
        self.source_model.apply_command_result(res)

    def selected_rect(self) -> Rect | None:
        sel = self.selectionModel()
        if sel is None:
            return None
        ranges = sel.selection()
        if not ranges:
            idx = self.currentIndex()
            if not idx.isValid():
                return None
            r, c = self._to_source(idx)
            return Rect(r, c, r, c)
        rows: list[int] = []
        cols: list[int] = []
        for rng in ranges:
            tl = self._to_source(rng.topLeft())
            br = self._to_source(rng.bottomRight())
            rows.extend((tl[0], br[0]))
            cols.extend((tl[1], br[1]))
        return Rect(min(rows), min(cols), max(rows), max(cols))

    def _on_current_changed(self, current: QModelIndex, _prev: QModelIndex) -> None:
        if current.isValid():
            self.currentCoordChanged.emit(*self._to_source(current))
        self._emit_selection_stats()

    def _emit_selection_stats(self) -> None:
        rect = self.selected_rect()
        if rect is None:
            self.selectionStatsChanged.emit(None, 0, 0.0, 0.0)
            return
        sheet = self.source_model.sheet
        norm = rect.normalized()
        count, total = 0, 0.0
        if norm.cell_count <= 25_000:
            for r in range(norm.top, norm.bottom + 1):
                for c in range(norm.left, norm.right + 1):
                    val = sheet.value_at(r, c)
                    if isinstance(val, (int, float)) and not isinstance(val, bool):
                        count += 1
                        total += float(val)
        self.selectionStatsChanged.emit(norm, count, total, total / count if count else 0.0)

    def copy_selection(self) -> str:
        return copy_rect_as_tsv(self.source_model, self.selected_rect())

    def cut_selection(self) -> str:
        text = self.copy_selection()
        self.clear_selection(clear_values=True, clear_formats=False)
        return text

    def paste_text(self, text: str | None = None, values_only: bool = False) -> bool:
        r, c = self.current_coord()
        return paste_tsv_at(self.source_model, r, c, text=text, values_only=values_only)

    def fill_down(self) -> None:
        fill_rect(self.source_model, self.selected_rect(), "down")

    def fill_right(self) -> None:
        fill_rect(self.source_model, self.selected_rect(), "right")

    def clear_selection(self, clear_values: bool = True, clear_formats: bool = False) -> None:
        clear_rect(self.source_model, self.selected_rect(), clear_values, clear_formats)

    def insert_row_above(self, row: int | None = None) -> None:
        target = self.current_coord()[0] if row is None else row
        self.source_model.apply_command_result(self.source_model.document.apply(cmds.InsertRows(self.source_model.sheet_index, target, 1)))

    def insert_row_below(self, row: int | None = None) -> None:
        target = (self.current_coord()[0] if row is None else row) + 1
        self.source_model.apply_command_result(self.source_model.document.apply(cmds.InsertRows(self.source_model.sheet_index, target, 1)))

    def delete_current_row(self, row: int | None = None) -> None:
        target = self.current_coord()[0] if row is None else row
        if self.source_model.sheet.row_count > 1:
            self.source_model.apply_command_result(self.source_model.document.apply(cmds.DeleteRows(self.source_model.sheet_index, target, 1)))

    def insert_column_left(self, col: int | None = None) -> None:
        target = self.current_coord()[1] if col is None else col
        self.source_model.apply_command_result(self.source_model.document.apply(cmds.InsertColumns(self.source_model.sheet_index, target, 1)))

    def insert_column_right(self, col: int | None = None) -> None:
        target = (self.current_coord()[1] if col is None else col) + 1
        self.source_model.apply_command_result(self.source_model.document.apply(cmds.InsertColumns(self.source_model.sheet_index, target, 1)))

    def delete_current_column(self, col: int | None = None) -> None:
        target = self.current_coord()[1] if col is None else col
        if self.source_model.sheet.col_count > 1:
            self.source_model.apply_command_result(self.source_model.document.apply(cmds.DeleteColumns(self.source_model.sheet_index, target, 1)))

    def sort_column(self, col: int, ascending: bool = True) -> None:
        self.source_model.apply_command_result(
            self.source_model.document.apply(
                cmds.SortRows(self.source_model.sheet_index, col=col, ascending=ascending, start_row=None)
            )
        )

    def apply_initial_column_widths(self, sample_rows: int = 200) -> None:
        sheet = self.source_model.sheet
        used_r, used_c = sheet.used_bounds()
        fm = self.fontMetrics()
        for col in range(min(used_c, sheet.col_count)):
            if col in sheet.col_widths:
                self.setColumnWidth(col, sheet.col_widths[col])
                continue
            max_px = self._tokens.min_col_width
            for r in range(min(used_r, sample_rows)):
                text = sheet.display_at(r, col)
                if text:
                    max_px = max(max_px, fm.horizontalAdvance(text[:64]) + 24)
            self.setColumnWidth(col, min(max_px, self._tokens.max_col_width))

    def autofit_column(self, col: int) -> None:
        sheet = self.source_model.sheet
        used_r, _ = sheet.used_bounds()
        fm = self.fontMetrics()
        max_px = self._tokens.min_col_width
        for r in range(min(used_r, 2000)):
            text = sheet.display_at(r, col)
            if text:
                max_px = max(max_px, fm.horizontalAdvance(text[:80]) + 24)
        width = min(max_px, self._tokens.max_col_width * 2)
        self.setColumnWidth(col, width)
        sheet.col_widths[col] = width

    def autofit_row(self, row: int) -> None:
        self.resizeRowToContents(row)
        self.source_model.sheet.row_heights[row] = self.rowHeight(row)

    def set_freeze_panes(self, freeze_row: bool, freeze_col: bool) -> None:
        sheet = self.source_model.sheet
        sheet.frozen_rows = 1 if freeze_row else 0
        sheet.frozen_cols = 1 if freeze_col else 0
        self._freeze_mgr.configure(freeze_row, freeze_col)
        self.viewport().update()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._freeze_mgr.sync_geometry()

    def set_behavior_options(self, smooth_scroll: bool, enter_direction: str) -> None:
        self._smooth_scroll_enabled = bool(smooth_scroll)
        self._enter_direction = enter_direction if enter_direction in ("down", "right", "stay") else "down"

    def _tick_smooth_scroll(self) -> None:
        active = False
        for axis, bar in (("v", self.verticalScrollBar()), ("h", self.horizontalScrollBar())):
            target = self._scroll_targets[axis]
            if target is None:
                continue
            cur = bar.value()
            diff = target - cur
            if abs(diff) < 1.0:
                bar.setValue(int(round(target)))
                self._scroll_targets[axis] = None
                continue
            step = diff * 0.36
            if abs(step) < 1.0:
                step = 1.0 if diff > 0 else -1.0
            bar.setValue(int(round(cur + step)))
            active = True
        if not active:
            self._scroll_timer.stop()

    def _animate_scroll(self, axis: str, bar, delta: int, base_px: int) -> None:
        step = -delta / 120.0 * base_px
        if not self._smooth_scroll_enabled:
            bar.setValue(max(bar.minimum(), min(bar.maximum(), int(round(bar.value() + step)))))
            return
        cur_target = self._scroll_targets[axis]
        if cur_target is None or ((step > 0) != (cur_target > bar.value())):
            base = float(bar.value())
        else:
            base = cur_target
        self._scroll_targets[axis] = float(max(bar.minimum(), min(bar.maximum(), int(round(base + step)))))
        if not self._scroll_timer.isActive():
            self._scroll_timer.start()

    def wheelEvent(self, event) -> None:  # noqa: N802
        mods = event.modifiers()
        if mods & Qt.KeyboardModifier.ControlModifier:
            if (delta := event.angleDelta().y()) != 0:
                self.zoomRequested.emit(1.08 if delta > 0 else 1 / 1.08)
                event.accept()
                return
        px = event.pixelDelta()
        if not px.isNull() and abs(px.x()) <= 24 and abs(px.y()) <= 24:
            super().wheelEvent(event)
            return
        dy, dx = event.angleDelta().y(), event.angleDelta().x()
        if (mods & Qt.KeyboardModifier.ShiftModifier) and dy and not dx:
            dx, dy = dy, 0
        if dy:
            self._animate_scroll("v", self.verticalScrollBar(), dy, max(96, self.verticalHeader().defaultSectionSize() * 4))
        if dx:
            self._animate_scroll("h", self.horizontalScrollBar(), dx, 120)
        if dx or dy:
            event.accept()
            return
        super().wheelEvent(event)

    def select_current_row(self) -> None:
        self.selectRow(self.current_coord()[0])

    def select_current_column(self) -> None:
        self.selectColumn(self.current_coord()[1])

    def select_used_range(self) -> None:
        ur, uc = self.source_model.sheet.used_bounds()
        if ur == 0 or uc == 0:
            self.go_to_cell(0, 0)
            return
        tl = self.proxy_model.mapFromSource(self.source_model.index(0, 0))
        br = self.proxy_model.mapFromSource(self.source_model.index(ur - 1, uc - 1))
        if tl.isValid() and br.isValid():
            self.selectionModel().select(QItemSelection(tl, br), QItemSelectionModel.SelectionFlag.ClearAndSelect)

    def _on_row_header_menu(self, pos) -> None:
        row = self.verticalHeader().logicalIndexAt(pos)
        if row >= 0:
            show_row_header_menu(
                self.verticalHeader().mapToGlobal(pos), row, self._t,
                self.insert_row_above, self.insert_row_below, self.delete_current_row, self.autofit_row, self,
            )

    def _on_col_header_menu(self, pos) -> None:
        col = self.horizontalHeader().logicalIndexAt(pos)
        if col >= 0:
            show_column_header_menu(
                self.horizontalHeader().mapToGlobal(pos), col, self._t,
                self.insert_column_left, self.insert_column_right, self.delete_current_column,
                lambda c: self.sort_column(c, True), lambda c: self.sort_column(c, False),
                lambda c: self.filterRequested.emit(c), self.proxy_model.clear_filter,
                self.autofit_column, filter_active=self.proxy_model.filter_active, parent=self,
            )

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        build_cell_context_menu(self, self._t).exec(event.globalPos())

    def keyPressEvent(self, event) -> None:  # noqa: N802
        mods, key = event.modifiers(), event.key()
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        if ctrl and shift and key == Qt.Key.Key_V:
            self.paste_text(values_only=True)
        elif ctrl and not shift and key in (Qt.Key.Key_C, Qt.Key.Key_X, Qt.Key.Key_V, Qt.Key.Key_A, Qt.Key.Key_D, Qt.Key.Key_R):
            {
                Qt.Key.Key_C: self.copy_selection,
                Qt.Key.Key_X: self.cut_selection,
                Qt.Key.Key_V: self.paste_text,
                Qt.Key.Key_A: self.selectAll,
                Qt.Key.Key_D: self.fill_down,
                Qt.Key.Key_R: self.fill_right,
            }[key]()
        elif ctrl and key == Qt.Key.Key_Home:
            self.go_to_cell(0, 0)
        elif ctrl and key == Qt.Key.Key_End:
            ur, uc = self.source_model.sheet.used_bounds()
            self.go_to_cell(max(0, ur - 1), max(0, uc - 1))
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.state() != QAbstractItemView.State.EditingState:
            r, c = self.current_coord()
            if self._enter_direction == "right":
                self.go_to_cell(r, c + (-1 if shift else 1))
            elif self._enter_direction == "down":
                self.go_to_cell(r + (-1 if shift else 1), c)
        elif key == Qt.Key.Key_Tab and self.state() != QAbstractItemView.State.EditingState:
            r, c = self.current_coord()
            self.go_to_cell(r, c + (-1 if shift else 1))
        elif key == Qt.Key.Key_Delete and not mods:
            self.clear_selection(True, False)
        else:
            super().keyPressEvent(event)
            return
        event.accept()
