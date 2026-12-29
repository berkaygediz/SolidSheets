"""Custom QPainter SheetCanvas (SheetView) with 4-quadrant freeze panes, fluid drag, and multi-range selection."""

from __future__ import annotations

from collections.abc import Callable
from math import exp
from time import monotonic

from PySide6.QtCore import (
    QItemSelection,
    QModelIndex,
    QPoint,
    QRect,
    QRectF,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QFontMetrics, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractScrollArea,
    QLineEdit,
    QMenu,
    QToolButton,
)

import solidsheets.core.commands as cmds
from solidsheets.core.cell import Cell, cell_from_raw
from solidsheets.core.selection import Rect
from solidsheets.model.proxy import SheetFilterProxyModel
from solidsheets.model.sheet_model import SheetModel
from solidsheets.ui.clipboard import (
    build_cell_context_menu,
    clear_rect,
    copy_rect_as_tsv,
    fill_rect,
    paste_tsv_at,
)
from solidsheets.ui.grid_engine import (
    SelectionGlide,
    extract_formula_ranges,
    find_data_edge,
    format_range_a1,
    generate_fill_series,
    hit_test_selection,
)
from solidsheets.ui.header_menus import show_column_header_menu, show_row_header_menu
from solidsheets.ui.sheet_geo import SheetGeo
from solidsheets.ui.sheet_painter import PaintState, paint_sheet_canvas
from solidsheets.ui.theme import LIGHT, ThemeTokens
from solidsheets.ui.touch_scroll import install_touch_scroll, uninstall_touch_scroll


class _HighlightHeaderView:
    """Lightweight header proxy preserving QHeaderView-compatible queries backed by SheetGeo."""

    def __init__(self, view: SheetView, orientation: Qt.Orientation) -> None:
        self._view = view
        self._orientation = orientation
        self._active_range: tuple[int, int] = (0, 0)

    def defaultSectionSize(self) -> int:  # noqa: N802
        if self._orientation == Qt.Orientation.Horizontal:
            return self._view._geo.default_col_w
        return self._view._geo.default_row_h

    def setDefaultSectionSize(self, size: int) -> None:  # noqa: N802
        size = max(12, int(size))
        if self._orientation == Qt.Orientation.Horizontal:
            self._view._geo.default_col_w = size
        else:
            self._view._geo.default_row_h = size
        self._view._geo.invalidate()
        self._view._sync_scrollbars()
        self._view.viewport().update()

    def sectionSize(self, index: int) -> int:  # noqa: N802
        if self._orientation == Qt.Orientation.Horizontal:
            return self._view._geo.col_w(index)
        return self._view._geo.row_h(index)

    def set_active_range(self, start: int, end: int) -> None:
        self._active_range = (min(start, end), max(start, end))


class _SelectionModelBridge:
    """Compatibility bridge so legacy callers/tests calling `selectionModel().select(...)` stay synced."""

    def __init__(self, view: SheetView) -> None:
        self._view = view

    def select(self, selection_or_idx, _flags=None) -> None:
        if isinstance(selection_or_idx, QItemSelection):
            if not selection_or_idx:
                return
            rng = selection_or_idx[0]
            tl = self._view._to_source(rng.topLeft())
            br = self._view._to_source(rng.bottomRight())
            self._view.select_range(Rect(tl[0], tl[1], br[0], br[1]), anchor=tl)
        elif isinstance(selection_or_idx, QModelIndex) and selection_or_idx.isValid():
            r, c = self._view._to_source(selection_or_idx)
            self._view.select_range(Rect(r, c, r, c), anchor=(r, c))

    def setCurrentIndex(self, index: QModelIndex, _flags=None) -> None:  # noqa: N802
        if index.isValid():
            r, c = self._view._to_source(index)
            self._view._set_active_and_range(r, c, Rect(r, c, r, c))

    def selection(self) -> QItemSelection:
        rect = self._view.selected_rect()
        if rect is None:
            return QItemSelection()
        n = rect.normalized()
        tl = self._view.proxy_model.mapFromSource(self._view.source_model.index(n.top, n.left))
        br = self._view.proxy_model.mapFromSource(self._view.source_model.index(n.bottom, n.right))
        return QItemSelection(tl, br) if (tl.isValid() and br.isValid()) else QItemSelection()


class SheetView(QAbstractScrollArea):
    """Custom QPainter spreadsheet canvas with fluid drag, 4-quadrant freeze panes, multi-range selection, and inline editor."""

    currentCoordChanged = Signal(int, int)
    selectionStatsChanged = Signal(object, int, float, float)
    filterRequested = Signal(int)
    chartRequested = Signal(str)
    statsRequested = Signal()
    zoomRequested = Signal(float)
    inlineFormulaChanged = Signal(str)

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
        self._chrome_tokens = tokens
        self.source_model = model or SheetModel(tokens=tokens, parent=self)
        self.proxy_model = SheetFilterProxyModel(self)
        self.proxy_model.setSourceModel(self.source_model)
        self._geo = SheetGeo(self.source_model.sheet, default_row_h=tokens.row_height, default_col_w=100)
        self._h_hdr = _HighlightHeaderView(self, Qt.Orientation.Horizontal)
        self._v_hdr = _HighlightHeaderView(self, Qt.Orientation.Vertical)
        self._sel_bridge = _SelectionModelBridge(self)

        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.viewport().setMouseTracking(True)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setFrameShape(QAbstractScrollArea.Shape.NoFrame)

        # Selection state: active cell, anchor, primary range, and Ctrl+Click extra ranges
        self._active: tuple[int, int] = (0, 0)
        self._anchor: tuple[int, int] = (0, 0)
        self._primary_range: Rect = Rect(0, 0, 0, 0)
        self._extra_ranges: list[Rect] = []

        # View options
        self._show_gridlines = True
        self._alternating_rows = True
        self._smooth_scroll_enabled = True
        self._animations_enabled = True
        self._enter_direction = "down"

        # Drag / Interaction state
        self._glide = SelectionGlide()
        self._mouse_down = False
        self._drag_mode: str = "none"  # none|select|row_select|col_select|resize_col|resize_row|fill|move|point
        self._drag_origin_rect: Rect | None = None
        self._drag_target_rect: Rect | None = None
        self._drag_grab_cell: tuple[int, int] = (0, 0)
        self._drag_ctrl: bool = False
        self._resize_index: int = -1
        self._resize_start_px: float = 0.0
        self._resize_orig_size: int = 0
        self._last_mouse_pos: QPoint = QPoint()

        # Copy marching ants & formula references
        self._copy_ants_rect: Rect | None = None
        self._formula_ref_ranges: list[Rect] = []
        self._point_handler: Callable[[str, bool], bool] | None = None
        self._point_mode_check: Callable[[], bool] | None = None
        self._point_anchor: tuple[int, int] | None = None
        self._last_autofill_info: tuple[Rect, Rect] | None = None

        # Inline cell editor (auto-expanding & 2-way synced with FormulaBar)
        self._editor: QLineEdit | None = None
        self._editor_cell: tuple[int, int] | None = None
        self._editor_orig_text: str = ""

        # Floating Auto Fill Options button
        self._autofill_tag = QToolButton(self.viewport())
        self._autofill_tag.setObjectName("RibbonQuickBtn")
        self._autofill_tag.setText("▾")
        self._autofill_tag.setFixedSize(20, 20)
        self._autofill_tag.hide()
        self._autofill_tag.clicked.connect(self._show_autofill_options_menu)

        # Timers: high-refresh (120Hz) overlay glide, dt-eased smooth scroll, and drag edge autoscroll
        self._overlay_timer = QTimer(self)
        self._overlay_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._overlay_timer.setInterval(8)
        self._overlay_timer.timeout.connect(self._tick_overlays)

        self._scroll_targets: dict[str, float | None] = {"v": None, "h": None}
        self._scroll_last_ts: float = 0.0
        self._scroll_timer = QTimer(self)
        self._scroll_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._scroll_timer.setInterval(8)
        self._scroll_timer.timeout.connect(self._tick_smooth_scroll)

        self._edge_scroll_timer = QTimer(self)
        self._edge_scroll_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._edge_scroll_timer.setInterval(12)
        self._edge_scroll_timer.timeout.connect(self._tick_edge_autoscroll)

        # Model signals
        self.source_model.documentMutated.connect(self._on_model_mutated)
        self.source_model.modelReset.connect(self._on_model_mutated)
        self.source_model.dataChanged.connect(lambda *_: self.viewport().update())
        self.proxy_model.layoutChanged.connect(self._sync_filter_rows)
        self.proxy_model.modelReset.connect(self._sync_filter_rows)

        self.horizontalScrollBar().valueChanged.connect(self._on_scrolled)
        self.verticalScrollBar().valueChanged.connect(self._on_scrolled)
        self._sync_scrollbars()
        self._sync_active_headers()

    # -------------------------------------------------------- compatibility shims
    def horizontalHeader(self) -> _HighlightHeaderView:  # noqa: N802
        return self._h_hdr

    @property
    def delegate(self) -> SheetView:
        return self

    def verticalHeader(self) -> _HighlightHeaderView:  # noqa: N802
        return self._v_hdr

    def selectionModel(self) -> _SelectionModelBridge:  # noqa: N802
        return self._sel_bridge

    def setShowGrid(self, show: bool) -> None:  # noqa: N802
        self._show_gridlines = bool(show)
        self.viewport().update()

    def setAlternatingRowColors(self, enable: bool) -> None:  # noqa: N802
        self._alternating_rows = bool(enable)
        self.viewport().update()

    def setColumnWidth(self, col: int, width: int) -> None:  # noqa: N802
        self.source_model.sheet.col_widths[col] = max(24, int(width))
        self._geo.invalidate()
        self._sync_scrollbars()
        self.viewport().update()

    def rowHeight(self, row: int) -> int:  # noqa: N802
        return self._geo.row_h(row)

    def currentIndex(self) -> QModelIndex:  # noqa: N802
        return self.proxy_model.mapFromSource(self.source_model.index(self._active[0], self._active[1]))

    def setCurrentIndex(self, idx: QModelIndex) -> None:  # noqa: N802
        if idx.isValid():
            r, c = self._to_source(idx)
            self.go_to_cell(r, c)

    def state(self) -> QAbstractItemView.State:
        return (
            QAbstractItemView.State.EditingState
            if self._editor is not None
            else QAbstractItemView.State.NoState
        )

    def visualRect(self, idx: QModelIndex) -> QRect:  # noqa: N802
        if not idx.isValid():
            return QRect()
        r, c = self._to_source(idx)
        return self._geo.cell_rect(r, c, self._sx(), self._sy()).toRect()

    def indexAt(self, pos: QPoint) -> QModelIndex:  # noqa: N802
        zone, r, c = self._geo.hit_test(float(pos.x()), float(pos.y()), self._sx(), self._sy())
        if zone != "cell" or r < 0 or c < 0:
            return QModelIndex()
        return self.proxy_model.mapFromSource(self.source_model.index(r, c))

    def edit(self, idx: QModelIndex) -> None:
        if idx.isValid():
            r, c = self._to_source(idx)
            self.begin_inline_edit(r, c)

    # -------------------------------------------------------- internal helpers
    def _sx(self) -> int:
        return self.horizontalScrollBar().value()

    def _sy(self) -> int:
        return self.verticalScrollBar().value()

    def _to_source(self, proxy_index: QModelIndex) -> tuple[int, int]:
        src = self.proxy_model.mapToSource(proxy_index)
        return src.row(), src.column()

    def _on_scrolled(self, _val: int = 0) -> None:
        self._reposition_editor()
        self._reposition_autofill_tag()
        self.viewport().update()

    def _on_model_mutated(self) -> None:
        self._geo.set_sheet(self.source_model.sheet)
        self._sync_filter_rows()
        self._clamp_selection()
        self._sync_scrollbars()
        self._sync_active_headers()
        self.viewport().update()

    def _sync_filter_rows(self) -> None:
        sheet = self.source_model.sheet
        if not self.proxy_model.filter_active:
            self._geo.set_filter_hidden_rows(set())
        else:
            hidden: set[int] = set()
            for r in range(sheet.row_count):
                if not self.proxy_model.filterAcceptsRow(r, QModelIndex()):
                    hidden.add(r)
            self._geo.set_filter_hidden_rows(hidden)
        self._sync_scrollbars()
        self.viewport().update()

    def _clamp_selection(self) -> None:
        sh = self.source_model.sheet
        mr, mc = max(0, sh.row_count - 1), max(0, sh.col_count - 1)
        self._active = (max(0, min(mr, self._active[0])), max(0, min(mc, self._active[1])))
        self._anchor = (max(0, min(mr, self._anchor[0])), max(0, min(mc, self._anchor[1])))
        n = self._primary_range.normalized()
        self._primary_range = Rect(
            max(0, min(mr, n.top)),
            max(0, min(mc, n.left)),
            max(0, min(mr, n.bottom)),
            max(0, min(mc, n.right)),
        )

    def _sync_scrollbars(self) -> None:
        vp = self.viewport().size()
        body_w = max(1, vp.width() - self._geo.row_hdr_w - self._geo.frozen_width())
        body_h = max(1, vp.height() - self._geo.col_hdr_h - self._geo.frozen_height())
        max_x = max(0, self._geo.total_width() - self._geo.frozen_width() - body_w + 40)
        max_y = max(0, self._geo.total_height() - self._geo.frozen_height() - body_h + 40)
        hbar = self.horizontalScrollBar()
        vbar = self.verticalScrollBar()
        hbar.setRange(0, max_x)
        hbar.setPageStep(body_w)
        hbar.setSingleStep(max(24, self._geo.default_col_w // 2))
        vbar.setRange(0, max_y)
        vbar.setPageStep(body_h)
        vbar.setSingleStep(max(16, self._geo.default_row_h))

    def _ensure_visible(self, row: int, col: int) -> None:
        if not self.isVisible():
            return
        vp = self.viewport().size()
        if vp.width() <= self._geo.row_hdr_w + 8 or vp.height() <= self._geo.col_hdr_h + 8:
            return
        if col >= self._geo.frozen_cols:
            cx0 = self._geo.col_x(col)
            cx1 = cx0 + self._geo.col_w(col)
            vis_l = self._sx() + self._geo.frozen_width()
            vis_r = self._sx() + max(1, vp.width() - self._geo.row_hdr_w)
            if cx0 < vis_l:
                self.horizontalScrollBar().setValue(max(0, cx0 - self._geo.frozen_width()))
            elif cx1 > vis_r:
                target_x = min(
                    max(0, cx0 - self._geo.frozen_width()),
                    max(0, cx1 - (vp.width() - self._geo.row_hdr_w)),
                )
                self.horizontalScrollBar().setValue(target_x)
        if row >= self._geo.frozen_rows:
            ry0 = self._geo.row_y(row)
            ry1 = ry0 + self._geo.row_h(row)
            vis_t = self._sy() + self._geo.frozen_height()
            vis_b = self._sy() + max(1, vp.height() - self._geo.col_hdr_h)
            if ry0 < vis_t:
                self.verticalScrollBar().setValue(max(0, ry0 - self._geo.frozen_height()))
            elif ry1 > vis_b:
                target_y = min(
                    max(0, ry0 - self._geo.frozen_height()),
                    max(0, ry1 - (vp.height() - self._geo.col_hdr_h)),
                )
                self.verticalScrollBar().setValue(target_y)

    def _set_active_and_range(
        self,
        row: int,
        col: int,
        rect: Rect,
        *,
        clear_extra: bool = True,
        ensure_visible: bool = True,
    ) -> None:
        sh = self.source_model.sheet
        mr, mc = max(0, sh.row_count - 1), max(0, sh.col_count - 1)
        row = max(0, min(mr, row))
        col = max(0, min(mc, col))
        merge = sh.merge_at(row, col)
        if merge is not None and rect.top == rect.bottom == row and rect.left == rect.right == col:
            row, col = merge.top, merge.left
            rect = merge
        norm = rect.normalized()
        clamped = Rect(
            max(0, min(mr, norm.top)),
            max(0, min(mc, norm.left)),
            max(0, min(mr, norm.bottom)),
            max(0, min(mc, norm.right)),
        )
        prev_active = self._active
        self._active = (row, col)
        self._primary_range = clamped
        if clear_extra:
            self._extra_ranges.clear()
        self._autofill_tag.hide()
        if ensure_visible:
            self._ensure_visible(row, col)
        self._sync_active_headers()
        if prev_active != self._active:
            self.currentCoordChanged.emit(row, col)
        self._emit_selection_stats()
        self.viewport().update()

    # -------------------------------------------------------- public API
    def set_translator(self, translator: Callable[[str], str]) -> None:
        self._t = translator

    def set_animations_enabled(self, enabled: bool) -> None:
        self._animations_enabled = bool(enabled)
        if not self._animations_enabled:
            self._glide.reset()

    def set_zoom_scale(self, scale: float) -> None:
        self._geo.zoom = max(0.1, min(4.0, float(scale)))
        self._geo.invalidate()
        self._sync_scrollbars()
        self._reposition_editor()
        self.viewport().update()

    def set_formula_point_bridge(
        self,
        is_active: Callable[[], bool],
        on_point: Callable[[str, bool], bool],
    ) -> None:
        self._point_mode_check = is_active
        self._point_handler = on_point

    def set_formula_preview(self, formula_text: str) -> None:
        new_ranges = extract_formula_ranges(formula_text)
        if new_ranges != self._formula_ref_ranges:
            self._formula_ref_ranges = new_ranges
            self.viewport().update()

    def set_tokens(self, tokens: ThemeTokens, chrome_tokens: ThemeTokens | None = None) -> None:
        self._tokens = tokens
        self._chrome_tokens = chrome_tokens or tokens
        self.source_model.set_tokens(tokens)
        self.viewport().update()

    def set_touch_mode(
        self,
        enabled: bool,
        desktop_row_height: int = 23,
        density: str = "auto",
    ) -> None:
        if enabled:
            touch_h = 32 if density == "compact" else (42 if density == "normal" else 34)
            self._geo.default_row_h = touch_h
            install_touch_scroll(self, horizontal=True, vertical=True)
        else:
            self._geo.default_row_h = desktop_row_height
            uninstall_touch_scroll(self)
        self._geo.invalidate()
        self._sync_scrollbars()
        self.viewport().update()

    def set_behavior_options(self, smooth_scroll: bool, enter_direction: str) -> None:
        self._smooth_scroll_enabled = bool(smooth_scroll)
        self._enter_direction = enter_direction if enter_direction in ("down", "right", "stay") else "down"

    def current_coord(self) -> tuple[int, int]:
        return self._active

    def selected_rect(self) -> Rect | None:
        return self._primary_range.normalized()

    def selected_ranges(self) -> list[Rect]:
        return [*self._extra_ranges, self._primary_range.normalized()]

    def select_range(self, rect: Rect, *, anchor: tuple[int, int] | None = None) -> None:
        norm = rect.normalized()
        act = anchor if anchor is not None else (norm.top, norm.left)
        self._anchor = act
        self._set_active_and_range(act[0], act[1], norm, clear_extra=True, ensure_visible=True)

    def go_to_cell(self, row: int, col: int) -> None:
        self.commit_inline_edit()
        self._anchor = (row, col)
        self._set_active_and_range(row, col, Rect(row, col, row, col), clear_extra=True, ensure_visible=True)

    def selectAll(self) -> None:  # noqa: N802
        sh = self.source_model.sheet
        self._anchor = (0, 0)
        self._set_active_and_range(
            self._active[0],
            self._active[1],
            Rect(0, 0, max(0, sh.row_count - 1), max(0, sh.col_count - 1)),
            clear_extra=True,
            ensure_visible=False,
        )

    def selectRow(self, row: int) -> None:  # noqa: N802
        sh = self.source_model.sheet
        r = max(0, min(sh.row_count - 1, row))
        self._anchor = (r, 0)
        self._set_active_and_range(r, 0, Rect(r, 0, r, max(0, sh.col_count - 1)), ensure_visible=False)

    def selectColumn(self, col: int) -> None:  # noqa: N802
        sh = self.source_model.sheet
        c = max(0, min(sh.col_count - 1, col))
        self._anchor = (0, c)
        self._set_active_and_range(0, c, Rect(0, c, max(0, sh.row_count - 1), c), ensure_visible=False)

    def select_current_row(self) -> None:
        self.selectRow(self._active[0])

    def select_current_column(self) -> None:
        self.selectColumn(self._active[1])

    def select_used_range(self) -> None:
        ur, uc = self.source_model.sheet.used_bounds()
        if ur == 0 or uc == 0:
            self.go_to_cell(0, 0)
            return
        self.select_range(Rect(0, 0, ur - 1, uc - 1), anchor=(0, 0))

    def raw_text(self, row: int, col: int) -> str:
        return self.source_model.sheet.raw_at(row, col)

    def set_raw_text(self, row: int, col: int, text: str) -> None:
        doc = self.source_model.document
        fmt = self.source_model.sheet.format_at(row, col)
        res = doc.apply(cmds.SetCells(self.source_model.sheet_index, [(row, col, cell_from_raw(text, fmt=fmt))]))
        self.source_model.apply_command_result(res)
        self.clear_copy_ants()

    def clear_copy_ants(self) -> None:
        if self._copy_ants_rect is not None:
            self._copy_ants_rect = None
            self._ensure_overlay_timer()
            self.viewport().update()

    # -------------------------------------------------------- inline cell editor
    def begin_inline_edit(self, row: int, col: int, *, initial_text: str | None = None) -> None:
        self.commit_inline_edit()
        sh = self.source_model.sheet
        mr = sh.merge_at(row, col)
        if mr is not None:
            row, col = mr.top, mr.left
        self._ensure_visible(row, col)
        self._editor_cell = (row, col)
        self._editor_orig_text = sh.raw_at(row, col)
        ed = QLineEdit(self.viewport())
        ed.setObjectName("InlineCellEditor")
        ed.setFont(self.font())
        ed.setText(self._editor_orig_text if initial_text is None else initial_text)
        ed.setFrame(False)
        ed.setStyleSheet(
            f"background-color: {self._tokens.base}; color: {self._tokens.text}; "
            f"border: 2px solid {self._chrome_tokens.sel_border}; padding: 0px 4px;"
        )
        ed.textChanged.connect(self._on_inline_text_changed)
        ed.installEventFilter(self)
        self._editor = ed
        self._reposition_editor()
        ed.show()
        ed.setFocus()
        if initial_text is None:
            ed.setCursorPosition(len(ed.text()))
        self.viewport().update()

    def _on_inline_text_changed(self, text: str) -> None:
        self._reposition_editor()
        self.set_formula_preview(text if text.startswith("=") else "")
        self.inlineFormulaChanged.emit(text)

    def _reposition_editor(self) -> None:
        if self._editor is None or self._editor_cell is None:
            return
        r, c = self._editor_cell
        rect = self._geo.cell_rect(r, c, self._sx(), self._sy())
        fm = QFontMetrics(self._editor.font())
        text_w = fm.horizontalAdvance(self._editor.text()) + 24
        max_w = max(int(rect.width()), self.viewport().width() - int(rect.left()) - 6)
        w = min(max_w, max(int(rect.width()), text_w))
        self._editor.setGeometry(int(rect.left()), int(rect.top()), w, max(20, int(rect.height())))

    def _is_inline_point_ready(self) -> bool:
        if self._editor is None:
            return False
        txt = self._editor.text()
        if not txt.startswith("="):
            return False
        pos = self._editor.cursorPosition()
        before = txt[:pos].rstrip()
        return before == "=" or (bool(before) and before[-1] in "(,+-*/^&=<>:")

    def _insert_inline_point_ref(self, ref: str, replace_last: bool) -> bool:
        if self._editor is None:
            return False
        txt = self._editor.text()
        pos = self._editor.cursorPosition()
        if replace_last:
            # Replace the token immediately before cursor
            i = pos - 1
            while i >= 0 and (txt[i].isalnum() or txt[i] in ":_$"):
                i -= 1
            start = i + 1
            new_txt = txt[:start] + ref + txt[pos:]
            self._editor.setText(new_txt)
            self._editor.setCursorPosition(start + len(ref))
        else:
            new_txt = txt[:pos] + ref + txt[pos:]
            self._editor.setText(new_txt)
            self._editor.setCursorPosition(pos + len(ref))
        self._editor.setFocus()
        return True

    def commit_inline_edit(self, *, move_dir: str | None = None) -> None:
        if self._editor is None or self._editor_cell is None:
            return
        r, c = self._editor_cell
        text = self._editor.text()
        ed = self._editor
        self._editor = None
        self._editor_cell = None
        ed.removeEventFilter(self)
        ed.deleteLater()
        self.set_formula_preview("")
        if text != self._editor_orig_text:
            rules = getattr(self.source_model.sheet, "validation_rules", None)
            rule = rules.get((r, c)) if isinstance(rules, dict) else None
            if rule is not None:
                from PySide6.QtWidgets import QMessageBox

                from solidsheets.core.validation import validate_cell_raw

                ok, msg = validate_cell_raw(rule, text)
                if not ok:
                    QMessageBox.warning(
                        self,
                        getattr(rule, "error_title", "Invalid Value") or "Invalid Value",
                        msg or "The entered value violates this cell's validation rule.",
                    )
                    if getattr(rule, "error_style", "stop") == "stop":
                        self.setFocus()
                        self.viewport().update()
                        return
            self.set_raw_text(r, c, text)
        self.setFocus()
        if move_dir == "down":
            self.go_to_cell(r + 1, c)
        elif move_dir == "up":
            self.go_to_cell(max(0, r - 1), c)
        elif move_dir == "right":
            self.go_to_cell(r, c + 1)
        elif move_dir == "left":
            self.go_to_cell(r, max(0, c - 1))
        self.viewport().update()

    def cancel_inline_edit(self) -> None:
        if self._editor is None:
            return
        ed = self._editor
        self._editor = None
        self._editor_cell = None
        ed.removeEventFilter(self)
        ed.deleteLater()
        self.set_formula_preview("")
        self.setFocus()
        self.viewport().update()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self._editor and event.type() == event.Type.KeyPress:
            key = event.key()
            shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            if key == Qt.Key.Key_Escape:
                self.cancel_inline_edit()
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if self._enter_direction == "right":
                    self.commit_inline_edit(move_dir="left" if shift else "right")
                elif self._enter_direction == "down":
                    self.commit_inline_edit(move_dir="up" if shift else "down")
                else:
                    self.commit_inline_edit()
                return True
            if key == Qt.Key.Key_Tab:
                self.commit_inline_edit(move_dir="left" if shift else "right")
                return True
        return super().eventFilter(obj, event)

    # -------------------------------------------------------- overlays & stats
    def _sync_active_headers(self) -> None:
        n = self._primary_range.normalized()
        self._h_hdr.set_active_range(n.left, n.right)
        self._v_hdr.set_active_range(n.top, n.bottom)

    def _emit_selection_stats(self) -> None:
        rect = self.selected_rect()
        if rect is None:
            self.selectionStatsChanged.emit(None, 0, 0.0, 0.0)
            return
        sheet = self.source_model.sheet
        norm = rect.normalized()
        count, total = 0, 0.0
        ranges = self.selected_ranges()
        total_cells = sum(r.normalized().cell_count for r in ranges)
        if total_cells <= 25_000:
            seen: set[tuple[int, int]] = set()
            for rng in ranges:
                rn = rng.normalized()
                for r in range(rn.top, rn.bottom + 1):
                    for c in range(rn.left, rn.right + 1):
                        if (r, c) in seen:
                            continue
                        seen.add((r, c))
                        val = sheet.value_at(r, c)
                        if isinstance(val, (int, float)) and not isinstance(val, bool):
                            count += 1
                            total += float(val)
        self.selectionStatsChanged.emit(norm, count, total, total / count if count else 0.0)

    def _ensure_overlay_timer(self) -> None:
        need = self._glide.is_gliding or (self._copy_ants_rect is not None and self._animations_enabled)
        if need and not self._overlay_timer.isActive():
            self._overlay_timer.start()
        elif not need and self._overlay_timer.isActive():
            self._overlay_timer.stop()

    def _tick_overlays(self) -> None:
        self.viewport().update()
        if not self._glide.is_gliding and self._copy_ants_rect is None:
            self._overlay_timer.stop()

    # -------------------------------------------------------- clipboard / fill / merges / structure
    def copy_selection(self) -> str:
        self._copy_ants_rect = self.selected_rect()
        self._ensure_overlay_timer()
        self.viewport().update()
        return copy_rect_as_tsv(self.source_model, self._copy_ants_rect)

    def cut_selection(self) -> str:
        rect = self.selected_rect()
        text = copy_rect_as_tsv(self.source_model, rect)
        self.clear_selection(clear_values=True, clear_formats=False)
        self._copy_ants_rect = rect
        self._ensure_overlay_timer()
        self.viewport().update()
        return text

    def paste_text(self, text: str | None = None, values_only: bool = False) -> bool:
        self.clear_copy_ants()
        r, c = self.current_coord()
        return paste_tsv_at(self.source_model, r, c, text=text, values_only=values_only)

    def fill_down(self) -> None:
        fill_rect(self.source_model, self.selected_rect(), "down")

    def fill_right(self) -> None:
        fill_rect(self.source_model, self.selected_rect(), "right")

    def toggle_merge_selection(self) -> None:
        rect = self.selected_rect()
        if rect is None:
            return
        sh = self.source_model.sheet
        norm = rect.normalized()
        if sh.unmerge_range(norm):
            self.source_model.document.dirty = True
            self.viewport().update()
            self.source_model.documentMutated.emit()
            return
        if sh.merge_range(norm):
            self.source_model.document.dirty = True
            self._set_active_and_range(norm.top, norm.left, norm)
            self.viewport().update()
            self.source_model.documentMutated.emit()

    def apply_borders_preset(self, preset: str) -> None:
        """Apply OOXML borders (`all`, `outer`, `bottom`, `top`, `thick_outer`, `none`) to selection."""
        rect = self.selected_rect()
        if rect is None:
            return
        norm = rect.normalized()
        sh = self.source_model.sheet
        edits: list[tuple[int, int, object]] = []
        for r in range(norm.top, norm.bottom + 1):
            for c in range(norm.left, norm.right + 1):
                cell = sh.get(r, c)
                f = cell.fmt
                if preset == "none":
                    nf = f.merged(border_top=None, border_right=None, border_bottom=None, border_left=None)
                elif preset == "all":
                    nf = f.merged(border_top="thin", border_right="thin", border_bottom="thin", border_left="thin")
                elif preset == "bottom":
                    nf = f.merged(border_bottom="thin") if r == norm.bottom else f
                elif preset == "top":
                    nf = f.merged(border_top="thin") if r == norm.top else f
                else:  # outer or thick_outer
                    st = "medium" if preset == "thick_outer" else "thin"
                    nf = f.merged(
                        border_top=st if r == norm.top else f.border_top,
                        border_bottom=st if r == norm.bottom else f.border_bottom,
                        border_left=st if c == norm.left else f.border_left,
                        border_right=st if c == norm.right else f.border_right,
                    )
                edits.append((r, c, Cell(raw=cell.raw, value=cell.value, error=cell.error, fmt=nf)))
        if edits:
            res = self.source_model.document.apply(cmds.SetCells(self.source_model.sheet_index, edits))
            self.source_model.apply_command_result(res)

    def apply_smart_autofill(
        self,
        src_rect: Rect,
        target_rect: Rect,
        *,
        force_increment: bool = False,
        mode: str = "series",
    ) -> None:
        """Smart AutoFill values, series, formatting, and relative formulas in 1 undo step."""
        src = src_rect.normalized()
        tgt = target_rect.normalized()
        if src == tgt:
            return
        sheet = self.source_model.sheet
        edits: list[tuple[int, int, object]] = []

        def _vals_for(raws: list[str], count: int, sr: int, sc: int, rev: bool) -> list[str]:
            if mode == "copy":
                return [raws[i % len(raws)] for i in range(count)]
            return generate_fill_series(
                raws, count, step_row=sr, step_col=sc, reverse=rev, force_increment=force_increment
            )

        def _make_cell(tr: int, tc: int, new_val: str, src_fmt) -> object:
            if mode == "format_only":
                return cell_from_raw(sheet.raw_at(tr, tc), fmt=src_fmt)
            if mode == "values_only":
                return cell_from_raw(new_val, fmt=sheet.format_at(tr, tc))
            return cell_from_raw(new_val, fmt=src_fmt)

        if tgt.bottom > src.bottom:
            count = tgt.bottom - src.bottom
            for c in range(src.left, src.right + 1):
                col_raws = [sheet.raw_at(r, c) for r in range(src.top, src.bottom + 1)]
                col_fmts = [sheet.format_at(r, c) for r in range(src.top, src.bottom + 1)]
                for i, val in enumerate(_vals_for(col_raws, count, 1, 0, False)):
                    edits.append((src.bottom + 1 + i, c, _make_cell(src.bottom + 1 + i, c, val, col_fmts[i % len(col_fmts)])))
        elif tgt.top < src.top:
            count = src.top - tgt.top
            for c in range(src.left, src.right + 1):
                col_raws = [sheet.raw_at(r, c) for r in range(src.top, src.bottom + 1)]
                col_fmts = [sheet.format_at(r, c) for r in range(src.top, src.bottom + 1)]
                for i, val in enumerate(_vals_for(col_raws, count, 1, 0, True)):
                    edits.append((src.top - 1 - i, c, _make_cell(src.top - 1 - i, c, val, col_fmts[i % len(col_fmts)])))
        elif tgt.right > src.right:
            count = tgt.right - src.right
            for r in range(src.top, src.bottom + 1):
                row_raws = [sheet.raw_at(r, c) for c in range(src.left, src.right + 1)]
                row_fmts = [sheet.format_at(r, c) for c in range(src.left, src.right + 1)]
                for i, val in enumerate(_vals_for(row_raws, count, 0, 1, False)):
                    edits.append((r, src.right + 1 + i, _make_cell(r, src.right + 1 + i, val, row_fmts[i % len(row_fmts)])))
        elif tgt.left < src.left:
            count = src.left - tgt.left
            for r in range(src.top, src.bottom + 1):
                row_raws = [sheet.raw_at(r, c) for c in range(src.left, src.right + 1)]
                row_fmts = [sheet.format_at(r, c) for c in range(src.left, src.right + 1)]
                for i, val in enumerate(_vals_for(row_raws, count, 0, 1, True)):
                    edits.append((r, src.left - 1 - i, _make_cell(r, src.left - 1 - i, val, row_fmts[i % len(row_fmts)])))
        if edits:
            res = self.source_model.document.apply(cmds.SetCells(self.source_model.sheet_index, edits))
            self.source_model.apply_command_result(res)
            self.select_range(tgt, anchor=(src.top, src.left))
            self._last_autofill_info = (src, tgt)
            self._reposition_autofill_tag(show=True)

    def _reposition_autofill_tag(self, *, show: bool = False) -> None:
        if self._last_autofill_info is None:
            self._autofill_tag.hide()
            return
        if not show and not self._autofill_tag.isVisible():
            return
        tgt = self._last_autofill_info[1]
        box = self._geo.range_rect(tgt, self._sx(), self._sy())
        x = min(self.viewport().width() - 24, int(box.right()) + 4)
        y = min(self.viewport().height() - 24, int(box.bottom()) + 4)
        self._autofill_tag.move(max(self._geo.row_hdr_w, x), max(self._geo.col_hdr_h, y))
        if show:
            self._autofill_tag.show()

    def _show_autofill_options_menu(self) -> None:
        if self._last_autofill_info is None:
            return
        src, tgt = self._last_autofill_info
        menu = QMenu(self)
        for label, mode in (
            ("Fill Series", "series"),
            ("Copy Cells", "copy"),
            ("Fill Formatting Only", "format_only"),
            ("Fill Without Formatting", "values_only"),
        ):
            menu.addAction(
                label,
                lambda _c=False, m=mode: (
                    self.source_model.apply_command_result(self.source_model.document.undo()),
                    self.apply_smart_autofill(src, tgt, mode=m),
                ),
            )
        menu.exec(self._autofill_tag.mapToGlobal(QPoint(0, self._autofill_tag.height())))

    def autofill_handle_double_click(self) -> bool:
        rect = self.selected_rect()
        if rect is None:
            return False
        src = rect.normalized()
        sheet = self.source_model.sheet
        used_r, _ = sheet.used_bounds()
        if used_r <= src.bottom + 1:
            return False
        target_bottom = src.bottom
        for adj_col in (src.left - 1, src.right + 1):
            if 0 <= adj_col < sheet.col_count and sheet.raw_at(src.bottom, adj_col):
                r = src.bottom
                while r + 1 < used_r and sheet.raw_at(r + 1, adj_col):
                    r += 1
                target_bottom = max(target_bottom, r)
                break
        if target_bottom <= src.bottom:
            return False
        self.apply_smart_autofill(src, Rect(src.top, src.left, target_bottom, src.right))
        return True

    def move_selection_range(self, src_rect: Rect, dest_top: int, dest_left: int) -> None:
        src = src_rect.normalized()
        sheet = self.source_model.sheet
        rows = src.bottom - src.top + 1
        cols = src.right - src.left + 1
        dest_top = max(0, min(sheet.row_count - rows, dest_top))
        dest_left = max(0, min(sheet.col_count - cols, dest_left))
        if dest_top == src.top and dest_left == src.left:
            return
        captured = [
            (dr, dc, sheet.raw_at(src.top + dr, src.left + dc), sheet.format_at(src.top + dr, src.left + dc))
            for dr in range(rows)
            for dc in range(cols)
        ]
        edits: list[tuple[int, int, object]] = [
            (r, c, cell_from_raw(""))
            for r in range(src.top, src.bottom + 1)
            for c in range(src.left, src.right + 1)
        ]
        for dr, dc, raw, fmt in captured:
            edits.append((dest_top + dr, dest_left + dc, cell_from_raw(raw, fmt=fmt)))
        res = self.source_model.document.apply(cmds.SetCells(self.source_model.sheet_index, edits))
        self.source_model.apply_command_result(res)
        self.select_range(Rect(dest_top, dest_left, dest_top + rows - 1, dest_left + cols - 1))

    def clear_selection(self, clear_values: bool = True, clear_formats: bool = False) -> None:
        for rng in self.selected_ranges():
            clear_rect(self.source_model, rng, clear_values, clear_formats)

    def insert_row_above(self, row: int | None = None) -> None:
        target = self._active[0] if row is None else row
        self.source_model.apply_command_result(
            self.source_model.document.apply(cmds.InsertRows(self.source_model.sheet_index, target, 1))
        )

    def insert_row_below(self, row: int | None = None) -> None:
        target = (self._active[0] if row is None else row) + 1
        self.source_model.apply_command_result(
            self.source_model.document.apply(cmds.InsertRows(self.source_model.sheet_index, target, 1))
        )

    def delete_current_row(self, row: int | None = None) -> None:
        target = self._active[0] if row is None else row
        if self.source_model.sheet.row_count > 1:
            self.source_model.apply_command_result(
                self.source_model.document.apply(cmds.DeleteRows(self.source_model.sheet_index, target, 1))
            )

    def insert_column_left(self, col: int | None = None) -> None:
        target = self._active[1] if col is None else col
        self.source_model.apply_command_result(
            self.source_model.document.apply(cmds.InsertColumns(self.source_model.sheet_index, target, 1))
        )

    def insert_column_right(self, col: int | None = None) -> None:
        target = (self._active[1] if col is None else col) + 1
        self.source_model.apply_command_result(
            self.source_model.document.apply(cmds.InsertColumns(self.source_model.sheet_index, target, 1))
        )

    def delete_current_column(self, col: int | None = None) -> None:
        target = self._active[1] if col is None else col
        if self.source_model.sheet.col_count > 1:
            self.source_model.apply_command_result(
                self.source_model.document.apply(cmds.DeleteColumns(self.source_model.sheet_index, target, 1))
            )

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
                continue
            max_px = self._tokens.min_col_width
            for r in range(min(used_r, sample_rows)):
                text = sheet.display_at(r, col)
                if text:
                    max_px = max(max_px, fm.horizontalAdvance(text[:64]) + 24)
            sheet.col_widths[col] = min(max_px, self._tokens.max_col_width)
        self._geo.invalidate()
        self._sync_scrollbars()
        self.viewport().update()

    def autofit_column(self, col: int) -> None:
        sheet = self.source_model.sheet
        used_r, _ = sheet.used_bounds()
        fm = self.fontMetrics()
        max_px = self._tokens.min_col_width
        for r in range(min(used_r, 2000)):
            text = sheet.display_at(r, col)
            if text:
                max_px = max(max_px, fm.horizontalAdvance(text[:80]) + 24)
        sheet.col_widths[col] = min(max_px, self._tokens.max_col_width * 2)
        self._geo.invalidate()
        self._sync_scrollbars()
        self.viewport().update()

    def autofit_row(self, row: int) -> None:
        sheet = self.source_model.sheet
        _, used_c = sheet.used_bounds()
        fm = self.fontMetrics()
        lines = 1
        for c in range(min(used_c, 200)):
            txt = sheet.display_at(row, c)
            if "\n" in txt:
                lines = max(lines, txt.count("\n") + 1)
        sheet.row_heights[row] = max(self._geo.default_row_h, lines * (fm.height() + 4) + 6)
        self._geo.invalidate()
        self._sync_scrollbars()
        self.viewport().update()

    def set_freeze_panes(self, freeze_row: bool, freeze_col: bool) -> None:
        sheet = self.source_model.sheet
        sheet.frozen_rows = 1 if freeze_row else 0
        sheet.frozen_cols = 1 if freeze_col else 0
        self._geo.invalidate()
        self._sync_scrollbars()
        self.viewport().update()

    def freeze_at_active_cell(self) -> None:
        """Freeze rows above and columns to the left of the active cell (4-quadrant split)."""
        r, c = self._active
        sheet = self.source_model.sheet
        sheet.frozen_rows = r
        sheet.frozen_cols = c
        self._geo.invalidate()
        self._sync_scrollbars()
        self.viewport().update()

    # -------------------------------------------------------- painting & resize
    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._sync_scrollbars()
        self._reposition_editor()
        self._reposition_autofill_tag()

    def paintEvent(self, event) -> None:  # noqa: N802
        sx, sy = self._sx(), self._sy()
        raw_box = self._geo.range_rect(self._primary_range, sx, sy)
        glided_box: QRectF | None = None
        if not raw_box.isNull():
            # Suppress glide lag during ANY mouse drag so selection stays 100% glued to cursor
            can_animate = self._animations_enabled and not self._mouse_down and self._drag_mode == "none"
            glided_box = self._glide.frame(
                self.source_model.sheet_index,
                self._primary_range.normalized(),
                raw_box,
                QRectF(self.viewport().rect()),
                animate=can_animate,
            )
        fill_preview = (
            self._geo.range_rect(self._drag_target_rect, sx, sy)
            if self._drag_mode == "fill" and self._drag_target_rect is not None
            else None
        )
        move_preview = (
            self._geo.range_rect(self._drag_target_rect, sx, sy)
            if self._drag_mode == "move" and self._drag_target_rect is not None
            else None
        )
        ants_box = (
            self._geo.range_rect(self._copy_ants_rect, sx, sy)
            if self._copy_ants_rect is not None
            else None
        )
        formula_boxes = [self._geo.range_rect(r, sx, sy) for r in self._formula_ref_ranges]
        filter_col = getattr(self.proxy_model, "_filter_col", None) if self.proxy_model.filter_active else None

        state = PaintState(
            scroll_x=sx,
            scroll_y=sy,
            active_cell=self._active,
            primary_range=self._primary_range,
            extra_ranges=self._extra_ranges,
            glided_box=glided_box,
            fill_preview=fill_preview,
            move_preview=move_preview,
            copy_ants=ants_box,
            ants_phase=float((monotonic() / 0.12) % 7.0),
            formula_ref_boxes=formula_boxes,
            is_editing=self._editor is not None,
            show_gridlines=self._show_gridlines,
            alternating_rows=self._alternating_rows,
            filter_col=filter_col,
            base_font=self.font(),
        )
        painter = QPainter(self.viewport())
        paint_sheet_canvas(
            painter,
            QRectF(self.viewport().rect()),
            self._geo,
            self.source_model,
            self._tokens,
            self._chrome_tokens,
            state,
        )
        painter.end()
        self._ensure_overlay_timer()

    # -------------------------------------------------------- mouse & 60Hz edge auto-scroll
    def _compute_fill_target(self, src: Rect, hover_r: int, hover_c: int) -> Rect:
        dr_down = max(0, hover_r - src.bottom)
        dr_up = max(0, src.top - hover_r)
        dc_right = max(0, hover_c - src.right)
        dc_left = max(0, src.left - hover_c)
        best = max(dr_down, dr_up, dc_right, dc_left)
        if best == 0:
            return src
        if best == dr_down:
            return Rect(src.top, src.left, hover_r, src.right)
        if best == dr_up:
            return Rect(hover_r, src.left, src.bottom, src.right)
        if best == dc_right:
            return Rect(src.top, src.left, src.bottom, hover_c)
        return Rect(src.top, hover_c, src.bottom, src.right)

    def _update_drag_at(self, pos: QPoint) -> None:
        sx, sy = self._sx(), self._sy()
        sh = self.source_model.sheet
        r = self._geo.row_at_screen_y(float(pos.y()), sy)
        c = self._geo.col_at_screen_x(float(pos.x()), sx)
        if self._drag_mode == "select":
            ar, ac = self._anchor
            self._set_active_and_range(ar, ac, Rect(ar, ac, r, c), clear_extra=False, ensure_visible=False)
        elif self._drag_mode == "row_select":
            ar = self._anchor[0]
            self._set_active_and_range(ar, 0, Rect(ar, 0, r, max(0, sh.col_count - 1)), clear_extra=False, ensure_visible=False)
        elif self._drag_mode == "col_select":
            ac = self._anchor[1]
            self._set_active_and_range(0, ac, Rect(0, ac, max(0, sh.row_count - 1), c), clear_extra=False, ensure_visible=False)
        elif self._drag_mode == "point" and self._point_anchor is not None:
            rng = Rect(self._point_anchor[0], self._point_anchor[1], r, c).normalized()
            ref_str = format_range_a1(rng)
            if self._editor is not None:
                self._insert_inline_point_ref(ref_str, True)
            elif self._point_handler is not None:
                self._point_handler(ref_str, True)
        elif self._drag_mode == "fill" and self._drag_origin_rect is not None:
            self._drag_target_rect = self._compute_fill_target(self._drag_origin_rect, r, c)
            self.viewport().update()
        elif self._drag_mode == "move" and self._drag_origin_rect is not None:
            src = self._drag_origin_rect
            dr = r - self._drag_grab_cell[0]
            dc = c - self._drag_grab_cell[1]
            h = src.bottom - src.top
            w = src.right - src.left
            nt = max(0, min(sh.row_count - 1 - h, src.top + dr))
            nl = max(0, min(sh.col_count - 1 - w, src.left + dc))
            self._drag_target_rect = Rect(nt, nl, nt + h, nl + w)
            self.viewport().update()

    def _tick_edge_autoscroll(self) -> None:
        if not self._mouse_down or self._drag_mode in ("none", "resize_col", "resize_row"):
            self._edge_scroll_timer.stop()
            return
        vp = self.viewport().rect()
        p = self._last_mouse_pos
        dx = 0
        dy = 0
        left_edge = self._geo.scrollable_origin_x()
        top_edge = self._geo.scrollable_origin_y()
        if p.x() > vp.right() - 16:
            dx = max(4, min(48, (p.x() - (vp.right() - 16)) // 2))
        elif p.x() < left_edge + 12 and self._drag_mode != "row_select":
            dx = -max(4, min(48, (left_edge + 12 - p.x()) // 2))
        if p.y() > vp.bottom() - 16:
            dy = max(4, min(40, (p.y() - (vp.bottom() - 16)) // 2))
        elif p.y() < top_edge + 12 and self._drag_mode != "col_select":
            dy = -max(4, min(40, (top_edge + 12 - p.y()) // 2))
        if dx:
            hbar = self.horizontalScrollBar()
            hbar.setValue(max(hbar.minimum(), min(hbar.maximum(), hbar.value() + dx)))
        if dy:
            vbar = self.verticalScrollBar()
            vbar.setValue(max(vbar.minimum(), min(vbar.maximum(), vbar.value() + dy)))
        if dx or dy:
            self._update_drag_at(p)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        pos = event.position().toPoint()
        self._last_mouse_pos = pos
        mods = event.modifiers()
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        zone, r, c = self._geo.hit_test(float(pos.x()), float(pos.y()), self._sx(), self._sy())

        if event.button() == Qt.MouseButton.RightButton:
            if zone == "col_hdr" and c >= 0:
                self._show_col_header_menu(pos, c)
                event.accept()
                return
            if zone == "row_hdr" and r >= 0:
                self._show_row_header_menu(pos, r)
                event.accept()
                return
            if zone == "cell" and r >= 0 and c >= 0:
                if not any(rng.normalized().contains(r, c) for rng in self.selected_ranges()):
                    self._anchor = (r, c)
                    self._set_active_and_range(r, c, Rect(r, c, r, c))
                build_cell_context_menu(self, self._t).exec(self.viewport().mapToGlobal(pos))
                event.accept()
                return
            return

        if event.button() != Qt.MouseButton.LeftButton:
            return

        self._mouse_down = True

        # 1. Formula point-click mode (either inline editor OR FormulaBar)
        if zone == "cell" and r >= 0 and c >= 0:
            if self._is_inline_point_ready():
                self._drag_mode = "point"
                self._point_anchor = (r, c)
                self._insert_inline_point_ref(format_range_a1(Rect(r, c, r, c)), False)
                self._edge_scroll_timer.start()
                event.accept()
                return
            if self._point_mode_check is not None and self._point_handler is not None and self._point_mode_check():
                self._drag_mode = "point"
                self._point_anchor = (r, c)
                self._point_handler(format_range_a1(Rect(r, c, r, c)), False)
                self._edge_scroll_timer.start()
                event.accept()
                return

        # Commit active inline editor before navigating
        if self._editor is not None:
            self.commit_inline_edit()

        # 2. Corner select-all
        if zone == "corner":
            self.selectAll()
            event.accept()
            return

        # 3. Column / Row resize handles
        if zone == "col_resize" and c >= 0:
            self._drag_mode = "resize_col"
            self._resize_index = c
            self._resize_start_px = float(pos.x())
            self._resize_orig_size = self._geo.col_w(c)
            self.viewport().setCursor(Qt.CursorShape.SplitHCursor)
            event.accept()
            return
        if zone == "row_resize" and r >= 0:
            self._drag_mode = "resize_row"
            self._resize_index = r
            self._resize_start_px = float(pos.y())
            self._resize_orig_size = self._geo.row_h(r)
            self.viewport().setCursor(Qt.CursorShape.SplitVCursor)
            event.accept()
            return

        # 4. Header clicks / drags (plus active filter badge click)
        if zone == "col_hdr" and c >= 0:
            filter_col = getattr(self.proxy_model, "_filter_col", None) if self.proxy_model.filter_active else None
            if filter_col == c:
                col_box = self._geo.cell_rect(0, c, self._sx(), self._sy())
                if col_box is not None and float(pos.x()) >= col_box.right() - 18.0:
                    self.filterRequested.emit(c)
                    event.accept()
                    return
            self._drag_mode = "col_select"
            if ctrl:
                self._extra_ranges.append(self._primary_range.normalized())
            else:
                self._extra_ranges.clear()
            ac = self._anchor[1] if shift else c
            self._anchor = (0, ac)
            sh = self.source_model.sheet
            self._set_active_and_range(0, ac, Rect(0, ac, max(0, sh.row_count - 1), c), clear_extra=False, ensure_visible=False)
            self._edge_scroll_timer.start()
            event.accept()
            return
        if zone == "row_hdr" and r >= 0:
            self._drag_mode = "row_select"
            if ctrl:
                self._extra_ranges.append(self._primary_range.normalized())
            else:
                self._extra_ranges.clear()
            ar = self._anchor[0] if shift else r
            self._anchor = (ar, 0)
            sh = self.source_model.sheet
            self._set_active_and_range(ar, 0, Rect(ar, 0, r, max(0, sh.col_count - 1)), clear_extra=False, ensure_visible=False)
            self._edge_scroll_timer.start()
            event.accept()
            return

        # 5. Fill Handle or Selection Border drag hit-test
        sel_box = self._geo.range_rect(self._primary_range, self._sx(), self._sy())
        hit = hit_test_selection(float(pos.x()), float(pos.y()), sel_box)
        if hit == "fill":
            self._drag_mode = "fill"
            self._drag_origin_rect = self._primary_range.normalized()
            self._drag_target_rect = self._primary_range.normalized()
            self._drag_ctrl = ctrl
            self.viewport().setCursor(Qt.CursorShape.CrossCursor)
            self._edge_scroll_timer.start()
            event.accept()
            return
        if hit == "move":
            self._drag_mode = "move"
            self._drag_origin_rect = self._primary_range.normalized()
            self._drag_target_rect = self._primary_range.normalized()
            self._drag_grab_cell = (max(0, r), max(0, c))
            self.viewport().setCursor(Qt.CursorShape.SizeAllCursor)
            self._edge_scroll_timer.start()
            event.accept()
            return

        # 6. Cell click / Shift-extend / Ctrl+Click multi-range / Drag-select
        if zone == "cell" and r >= 0 and c >= 0:
            self._drag_mode = "select"
            if shift:
                ar, ac = self._anchor
                self._set_active_and_range(ar, ac, Rect(ar, ac, r, c), clear_extra=False, ensure_visible=True)
            elif ctrl:
                self._extra_ranges.append(self._primary_range.normalized())
                self._anchor = (r, c)
                self._set_active_and_range(r, c, Rect(r, c, r, c), clear_extra=False, ensure_visible=True)
            else:
                self._anchor = (r, c)
                self._set_active_and_range(r, c, Rect(r, c, r, c), clear_extra=True, ensure_visible=True)
            self._edge_scroll_timer.start()
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        pos = event.position().toPoint()
        self._last_mouse_pos = pos

        if self._drag_mode == "resize_col" and self._resize_index >= 0:
            delta = float(pos.x()) - self._resize_start_px
            new_w = max(24, int(round((self._resize_orig_size + delta) / max(0.1, self._geo.zoom))))
            self.source_model.sheet.col_widths[self._resize_index] = new_w
            self._geo.invalidate()
            self._sync_scrollbars()
            self.viewport().update()
            event.accept()
            return
        if self._drag_mode == "resize_row" and self._resize_index >= 0:
            delta = float(pos.y()) - self._resize_start_px
            new_h = max(14, int(round((self._resize_orig_size + delta) / max(0.1, self._geo.zoom))))
            self.source_model.sheet.row_heights[self._resize_index] = new_h
            self._geo.invalidate()
            self._sync_scrollbars()
            self.viewport().update()
            event.accept()
            return

        if self._mouse_down and self._drag_mode != "none":
            self._update_drag_at(pos)
            event.accept()
            return

        # Hover cursor feedback
        zone, _r, _c = self._geo.hit_test(float(pos.x()), float(pos.y()), self._sx(), self._sy())
        if zone == "col_resize":
            self.viewport().setCursor(Qt.CursorShape.SplitHCursor)
        elif zone == "row_resize":
            self.viewport().setCursor(Qt.CursorShape.SplitVCursor)
        elif zone == "cell" and self._editor is None:
            sel_box = self._geo.range_rect(self._primary_range, self._sx(), self._sy())
            hit = hit_test_selection(float(pos.x()), float(pos.y()), sel_box)
            if hit == "fill":
                self.viewport().setCursor(Qt.CursorShape.CrossCursor)
            elif hit == "move":
                self.viewport().setCursor(Qt.CursorShape.SizeAllCursor)
            else:
                self.viewport().unsetCursor()
        else:
            self.viewport().unsetCursor()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._mouse_down = False
        self._edge_scroll_timer.stop()
        mode = self._drag_mode
        self._drag_mode = "none"
        self.viewport().unsetCursor()

        if mode == "point":
            self._point_anchor = None
            event.accept()
            return
        if mode == "fill":
            src, tgt, ctrl = self._drag_origin_rect, self._drag_target_rect, self._drag_ctrl
            self._drag_origin_rect = None
            self._drag_target_rect = None
            if src is not None and tgt is not None and src != tgt:
                self.apply_smart_autofill(src, tgt, force_increment=ctrl)
            self.viewport().update()
            event.accept()
            return
        if mode == "move":
            src, tgt = self._drag_origin_rect, self._drag_target_rect
            self._drag_origin_rect = None
            self._drag_target_rect = None
            if src is not None and tgt is not None and src != tgt:
                self.move_selection_range(src, tgt.top, tgt.left)
            self.viewport().update()
            event.accept()
            return
        if mode in ("resize_col", "resize_row"):
            self._resize_index = -1
            event.accept()
            return
        self.viewport().update()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pos = event.position().toPoint()
        zone, r, c = self._geo.hit_test(float(pos.x()), float(pos.y()), self._sx(), self._sy())
        if zone == "col_resize" and c >= 0:
            self.autofit_column(c)
            event.accept()
            return
        if zone == "row_resize" and r >= 0:
            self.autofit_row(r)
            event.accept()
            return
        if zone == "cell" and r >= 0 and c >= 0:
            sel_box = self._geo.range_rect(self._primary_range, self._sx(), self._sy())
            if hit_test_selection(float(pos.x()), float(pos.y()), sel_box) == "fill":
                if self.autofill_handle_double_click():
                    event.accept()
                    return
            self.begin_inline_edit(r, c)
            event.accept()

    # -------------------------------------------------------- smooth wheel scroll
    def _tick_smooth_scroll(self) -> None:
        now = monotonic()
        dt_ms = 8.0 if self._scroll_last_ts <= 0.0 else max(1.0, min(48.0, (now - self._scroll_last_ts) * 1000.0))
        self._scroll_last_ts = now
        alpha = 1.0 - exp(-dt_ms / 55.0)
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
            step = diff * alpha
            if abs(step) < 1.0:
                step = 1.0 if diff > 0 else -1.0
            bar.setValue(int(round(cur + step)))
            active = True
        if not active:
            self._scroll_last_ts = 0.0
            self._scroll_timer.stop()

    def _animate_scroll(self, axis: str, bar, delta: int, base_px: int) -> None:
        step = -delta / 120.0 * base_px
        if not self._smooth_scroll_enabled:
            bar.setValue(max(bar.minimum(), min(bar.maximum(), int(round(bar.value() + step)))))
            return
        cur_target = self._scroll_targets[axis]
        base = float(bar.value()) if (cur_target is None or ((step > 0) != (cur_target > bar.value()))) else cur_target
        self._scroll_targets[axis] = float(max(bar.minimum(), min(bar.maximum(), int(round(base + step)))))
        if not self._scroll_timer.isActive():
            self._scroll_last_ts = monotonic()
            self._scroll_timer.start()

    def wheelEvent(self, event) -> None:  # noqa: N802
        mods = event.modifiers()
        if mods & Qt.KeyboardModifier.ControlModifier:
            if (delta := event.angleDelta().y()) != 0:
                self.zoomRequested.emit(1.08 if delta > 0 else 1 / 1.08)
                event.accept()
                return
        pixel = event.pixelDelta()
        if not pixel.isNull():
            vsb, hsb = self.verticalScrollBar(), self.horizontalScrollBar()
            if pixel.y():
                self._scroll_targets["v"] = None
                vsb.setValue(max(vsb.minimum(), min(vsb.maximum(), vsb.value() - pixel.y())))
            if pixel.x():
                self._scroll_targets["h"] = None
                hsb.setValue(max(hsb.minimum(), min(hsb.maximum(), hsb.value() - pixel.x())))
            event.accept()
            return
        dy, dx = event.angleDelta().y(), event.angleDelta().x()
        if (mods & Qt.KeyboardModifier.ShiftModifier) and dy and not dx:
            dx, dy = dy, 0
        if dy:
            self._animate_scroll("v", self.verticalScrollBar(), dy, max(84, self._geo.default_row_h * 4))
        if dx:
            self._animate_scroll("h", self.horizontalScrollBar(), dx, 120)
        if dx or dy:
            event.accept()
            return
        super().wheelEvent(event)

    # -------------------------------------------------------- hide / unhide & sizing
    def hide_row(self, row: int) -> None:
        sheet = self.source_model.sheet
        sheet.hidden_rows.add(row)
        self._geo.invalidate()
        self._sync_scrollbars()
        self.viewport().update()

    def unhide_rows(self) -> None:
        sheet = self.source_model.sheet
        sheet.hidden_rows.clear()
        self._geo.invalidate()
        self._sync_scrollbars()
        self.viewport().update()

    def hide_column(self, col: int) -> None:
        sheet = self.source_model.sheet
        sheet.hidden_cols.add(col)
        self._geo.invalidate()
        self._sync_scrollbars()
        self.viewport().update()

    def unhide_columns(self) -> None:
        sheet = self.source_model.sheet
        sheet.hidden_cols.clear()
        self._geo.invalidate()
        self._sync_scrollbars()
        self.viewport().update()

    def prompt_row_height(self, row: int) -> None:
        from PySide6.QtWidgets import QInputDialog

        cur = int(self.source_model.sheet.row_heights.get(row, self._geo.default_row_h))
        val, ok = QInputDialog.getInt(self, "Row Height", "Height (px):", cur, 14, 600)
        if ok:
            self.source_model.sheet.row_heights[row] = val
            self._geo.invalidate()
            self._sync_scrollbars()
            self.viewport().update()

    def prompt_column_width(self, col: int) -> None:
        from PySide6.QtWidgets import QInputDialog

        cur = int(self.source_model.sheet.col_widths.get(col, self._geo.default_col_w))
        val, ok = QInputDialog.getInt(self, "Column Width", "Width (px):", cur, 24, 1000)
        if ok:
            self.source_model.sheet.col_widths[col] = val
            self._geo.invalidate()
            self._sync_scrollbars()
            self.viewport().update()

    # -------------------------------------------------------- header menus
    def _show_row_header_menu(self, pos: QPoint, row: int) -> None:
        sh = self.source_model.sheet
        show_row_header_menu(
            self.viewport().mapToGlobal(pos),
            row,
            self._t,
            self.insert_row_above,
            self.insert_row_below,
            self.delete_current_row,
            self.autofit_row,
            self,
            on_hide_row=self.hide_row,
            on_unhide_rows=self.unhide_rows,
            on_set_row_height=self.prompt_row_height,
            on_clear_row=lambda r: (self.selectRow(r), self.clear_selection(True, False)),
            has_hidden_rows=bool(sh.hidden_rows),
        )

    def _show_col_header_menu(self, pos: QPoint, col: int) -> None:
        sh = self.source_model.sheet
        show_column_header_menu(
            self.viewport().mapToGlobal(pos),
            col,
            self._t,
            self.insert_column_left,
            self.insert_column_right,
            self.delete_current_column,
            lambda c: self.sort_column(c, True),
            lambda c: self.sort_column(c, False),
            lambda c: self.filterRequested.emit(c),
            self.proxy_model.clear_filter,
            self.autofit_column,
            filter_active=self.proxy_model.filter_active,
            parent=self,
            on_hide_col=self.hide_column,
            on_unhide_cols=self.unhide_columns,
            on_set_col_width=self.prompt_column_width,
            on_clear_col=lambda c: (self.selectColumn(c), self.clear_selection(True, False)),
            has_hidden_cols=bool(sh.hidden_cols),
        )

    def _cell_in_selection(self, row: int, col: int) -> bool:
        for rect in self.selected_ranges():
            norm = rect.normalized()
            if norm.top <= row <= norm.bottom and norm.left <= col <= norm.right:
                return True
        return False

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        pos = event.pos()
        zone, r, c = self._geo.hit_test(float(pos.x()), float(pos.y()), self._sx(), self._sy())
        if zone in ("col_hdr", "col_resize") and c >= 0:
            if not self._cell_in_selection(0, c):
                self.selectColumn(c)
            self._show_col_header_menu(pos, c)
            return
        if zone in ("row_hdr", "row_resize") and r >= 0:
            if not self._cell_in_selection(r, 0):
                self.selectRow(r)
            self._show_row_header_menu(pos, r)
            return
        if zone == "cell" and r >= 0 and c >= 0 and not self._cell_in_selection(r, c):
            self._anchor = (r, c)
            self._set_active_and_range(r, c, Rect(r, c, r, c), clear_extra=True, ensure_visible=False)
        build_cell_context_menu(self, self._t).exec(event.globalPos())

    # -------------------------------------------------------- keyboard navigation
    def keyPressEvent(self, event) -> None:  # noqa: N802
        mods, key = event.modifiers(), event.key()
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        alt = bool(mods & Qt.KeyboardModifier.AltModifier)

        if key == Qt.Key.Key_Escape:
            if self._drag_mode != "none":
                self._drag_mode = "none"
                self._mouse_down = False
                self._edge_scroll_timer.stop()
                self._drag_origin_rect = None
                self._drag_target_rect = None
                self.viewport().unsetCursor()
                self.viewport().update()
                event.accept()
                return
            if self._copy_ants_rect is not None:
                self.clear_copy_ants()
                event.accept()
                return

        if key == Qt.Key.Key_F2 and not mods:
            self.begin_inline_edit(*self._active)
            event.accept()
            return

        if ctrl and key == Qt.Key.Key_Space:
            self.selectColumn(self._active[1])
            event.accept()
            return
        if shift and key == Qt.Key.Key_Space and not ctrl:
            self.selectRow(self._active[0])
            event.accept()
            return

        arrow_deltas = {
            Qt.Key.Key_Up: (-1, 0),
            Qt.Key.Key_Down: (1, 0),
            Qt.Key.Key_Left: (0, -1),
            Qt.Key.Key_Right: (0, 1),
        }
        if key in arrow_deltas:
            dr, dc = arrow_deltas[key]
            cur_r, cur_c = self._active
            if ctrl:
                if shift:
                    sel = self._primary_range.normalized()
                    ext_r = sel.bottom if cur_r == sel.top and dr >= 0 else (sel.top if cur_r == sel.bottom and dr <= 0 else cur_r)
                    ext_c = sel.right if cur_c == sel.left and dc >= 0 else (sel.left if cur_c == sel.right and dc <= 0 else cur_c)
                    tr, tc = find_data_edge(self.source_model.sheet, ext_r, ext_c, dr, dc)
                    self.select_range(Rect(cur_r, cur_c, tr, tc), anchor=(cur_r, cur_c))
                else:
                    tr, tc = find_data_edge(self.source_model.sheet, cur_r, cur_c, dr, dc)
                    self.go_to_cell(tr, tc)
            elif shift:
                sel = self._primary_range.normalized()
                ar, ac = self._anchor
                ext_r = sel.bottom if ar == sel.top and sel.bottom != ar else (sel.top if ar == sel.bottom and sel.top != ar else ar)
                ext_c = sel.right if ac == sel.left and sel.right != ac else (sel.left if ac == sel.right and sel.left != ac else ac)
                nr = max(0, min(self.source_model.sheet.row_count - 1, ext_r + dr))
                nc = max(0, min(self.source_model.sheet.col_count - 1, ext_c + dc))
                self._set_active_and_range(ar, ac, Rect(ar, ac, nr, nc), ensure_visible=False)
                self._ensure_visible(nr, nc)
            else:
                self.go_to_cell(cur_r + dr, cur_c + dc)
            event.accept()
            return

        if key in (Qt.Key.Key_PageUp, Qt.Key.Key_PageDown) and not ctrl:
            step = max(5, (self.viewport().height() - self._geo.col_hdr_h) // max(14, self._geo.default_row_h) - 1)
            nr = self._active[0] + (step if key == Qt.Key.Key_PageDown else -step)
            self.go_to_cell(nr, self._active[1])
            event.accept()
            return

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
        elif key == Qt.Key.Key_Home and not ctrl:
            self.go_to_cell(self._active[0], 0)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            r, c = self._active
            if self._enter_direction == "right":
                self.go_to_cell(r, c + (-1 if shift else 1))
            elif self._enter_direction == "down":
                self.go_to_cell(r + (-1 if shift else 1), c)
        elif key == Qt.Key.Key_Tab:
            r, c = self._active
            self.go_to_cell(r, c + (-1 if shift else 1))
        elif key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and not mods:
            if key == Qt.Key.Key_Backspace:
                self.begin_inline_edit(*self._active, initial_text="")
            else:
                self.clear_selection(True, False)
        elif not ctrl and not alt and event.text() and event.text().isprintable():
            self.begin_inline_edit(*self._active, initial_text=event.text())
        else:
            super().keyPressEvent(event)
            return
        event.accept()
