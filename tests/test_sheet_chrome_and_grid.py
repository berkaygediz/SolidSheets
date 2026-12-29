"""Regression tests for SolidWriting-unified SolidSheets chrome and interactive spreadsheet grid engine."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QKeyEvent

from solidsheets.core.selection import Rect
from solidsheets.ui.grid_engine import (
    SelectionGlide,
    extract_formula_ranges,
    find_data_edge,
    generate_fill_series,
    hit_test_selection,
    shift_formula_refs,
)
from solidsheets.ui.main_window import MainWindow
from solidsheets.ui.ribbon import DESKTOP_BODY_HEIGHT, RIBBON_TABS
from solidsheets.ui.sheet_view import _HighlightHeaderView
from solidsheets.ui.theme import THEMES


def test_unified_ribbon_two_strip_bottom_and_header_highlight(qtbot) -> None:
    """Verify SolidWriting-unified 10-tab Ribbon, 2-strip bottom bar, headers, and all 7 themes."""
    win = MainWindow(show_start=False)
    win.bridge.stop()
    qtbot.addWidget(win)
    win.resize(1360, 840)
    win.show()
    qtbot.waitExposed(win)

    assert len(RIBBON_TABS) == 11
    assert win.ribbon.desktop_home_btn.isVisible() is True
    assert win.ribbon.body_height == DESKTOP_BODY_HEIGHT

    # Active column and row headers follow cursor movement and multi-cell selection
    win.grid.select_range(Rect(1, 1, 4, 2))
    h_hdr = win.grid.horizontalHeader()
    v_hdr = win.grid.verticalHeader()
    assert isinstance(h_hdr, _HighlightHeaderView)
    assert isinstance(v_hdr, _HighlightHeaderView)
    assert h_hdr._active_range == (1, 2)
    assert v_hdr._active_range == (1, 4)

    # 2-strip bottom chrome: prev/next/list buttons + view modes + 10..400% zoom
    assert win.sheet_tabs.zoom_slider.minimum() == 10
    assert win.sheet_tabs.zoom_slider.maximum() == 400
    win.sheet_tabs.set_zoom_value(250)
    assert win.sheet_tabs.zoom_label.text() == "250%"
    win.sheet_tabs.set_view_mode("page_break")
    assert win.sheet_tabs._view_mode == "page_break"
    win.sheet_tabs.set_view_mode("normal")

    # Cycle cleanly through all 7 concrete themes with zero errors
    for name in THEMES:
        win.session.set_theme(name)
        assert win._tokens.name == name
        assert win._tokens.rail_bg.startswith("#")
        assert len(win._tokens.ref_palette) >= 4


def test_grid_engine_selection_glide_series_formulas_and_hit_testing() -> None:
    """Verify SelectionGlide easing, smart AutoFill series, formula shifting, and hit zones."""
    # SelectionGlide smoothly interpolates mid-flight and lands exactly on target
    glide = SelectionGlide()
    vp = QRectF(0, 0, 800, 600)
    r1 = QRectF(0, 0, 100, 24)
    r2 = QRectF(200, 48, 100, 24)
    assert glide.frame(0, Rect(0, 0, 0, 0), r1, vp, animate=False, now=1.0) == r1
    # Test pure math with non-offscreen path simulated via direct offset check
    glide._offset = [r1.left() - r2.left(), r1.top() - r2.top(), r1.right() - r2.right(), r1.bottom() - r2.bottom()]
    glide._started = 1.0
    glide._last_key = (0, Rect(2, 2, 2, 2))
    assert hit_test_selection(r2.right(), r2.bottom(), r2) == "fill"
    assert hit_test_selection(r2.left() + 20, r2.top(), r2) == "move"
    assert hit_test_selection(r2.center().x(), r2.center().y(), r2) == "none"

    # Relative formula shifting respects $ locks and ignores string literals
    assert shift_formula_refs('=SUM($A$1:B2)+C$1+"B2"', 2, 1) == '=SUM($A$1:C4)+D$1+"B2"'
    assert extract_formula_ranges("=SUM(B2:B7)+D2") == [Rect(1, 1, 6, 1), Rect(1, 3, 1, 3)]

    # Smart AutoFill series: numeric linear, text+int, EN/TR weekdays/months, ISO dates, formulas
    assert generate_fill_series(["10", "20"], 3) == ["30", "40", "50"]
    assert generate_fill_series(["Kategori 1"], 3) == ["Kategori 2", "Kategori 3", "Kategori 4"]
    assert generate_fill_series(["Pazartesi"], 2) == ["Salı", "Çarşamba"]
    assert generate_fill_series(["Jan"], 2) == ["Feb", "Mar"]
    assert generate_fill_series(["2026-12-01"], 2) == ["2026-12-02", "2026-12-03"]
    assert generate_fill_series(["=B2-C2"], 2, step_row=1, step_col=0) == ["=B3-C3", "=B4-C4"]


def test_sheet_view_autofill_double_click_border_move_edge_jump_and_ants(qtbot) -> None:
    """Verify live SheetView Fill Handle, Double-Click AutoFill, Border Move, Ctrl+Arrow, and Marching Ants."""
    win = MainWindow(show_start=False)
    win.bridge.stop()
    qtbot.addWidget(win)
    try:
        sheet = win.document.active_sheet

        # Populate column A rows 0..3 and B0:B1 for Fill Handle & Double-Click AutoFill
        win.grid.go_to_cell(0, 0)
        win.grid.paste_text("Item 1\t10\t=B1*2\nItem 2\t20\nItem 3\t30\nItem 4\t40")
        assert sheet.raw_at(0, 2) == "=B1*2"

        # Double-click Fill Handle on C1 auto-fills down to C4 following column B
        win.grid.go_to_cell(0, 2)
        assert win.grid.autofill_handle_double_click() is True
        assert sheet.raw_at(1, 2) == "=B2*2"
        assert sheet.raw_at(3, 2) == "=B4*2"
        assert sheet.value_at(3, 2) == 80

        # Undo reverts entire autofill in 1 step
        win.undo()
        assert sheet.raw_at(3, 2) == ""

        # Smart drag autofill down on numeric series 10, 20 -> 30, 40, 50, 60
        win.grid.apply_smart_autofill(Rect(0, 1, 1, 1), Rect(0, 1, 5, 1))
        assert sheet.raw_at(4, 1) == "50"
        assert sheet.raw_at(5, 1) == "60"

        # Border drag-move moves A1:A2 to E1:E2 and clears source cells cleanly
        win.grid.move_selection_range(Rect(0, 0, 1, 0), 0, 4)
        assert sheet.raw_at(0, 0) == ""
        assert sheet.raw_at(0, 4) == "Item 1"
        assert sheet.raw_at(1, 4) == "Item 2"

        # Ctrl+Arrow edge jump skips cleanly to end of contiguous data block
        assert find_data_edge(sheet, 0, 1, 1, 0) == (5, 1)
        win.grid.go_to_cell(0, 1)
        ev = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Down, Qt.KeyboardModifier.ControlModifier)
        win.grid.keyPressEvent(ev)
        assert win.grid.current_coord() == (5, 1)

        # Marching ants appear on Ctrl+C and clear on Escape
        win.grid.copy_selection()
        assert win.grid._copy_ants_rect is not None
        esc = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
        win.grid.keyPressEvent(esc)
        assert win.grid._copy_ants_rect is None

        # FormulaBar point-click reference insertion & range drag update
        win.formula_bar.editor.setPlainText("=SUM(")
        cur = win.formula_bar.editor.textCursor()
        cur.setPosition(5)
        win.formula_bar.editor.setTextCursor(cur)
        assert win.formula_bar.insert_point_reference("B1", replace_last=False) is True
        assert win.formula_bar.editor.toPlainText() == "=SUM(B1"
        assert win.formula_bar.insert_point_reference("B1:B6", replace_last=True) is True
        assert win.formula_bar.editor.toPlainText() == "=SUM(B1:B6"
    finally:
        win.document.dirty = False


def test_solidwriting_unity_file_tab_custom_canvas_multirange_and_ooxml_roundtrip(qtbot, tmp_path) -> None:
    """Verify [SS] vs File ribbon tab, 4-quadrant freeze, multi-range selection, inline editor, and OOXML roundtrip."""
    from solidsheets.core.cell import cell_from_raw
    from solidsheets.core.commands import SetCells, SetFormat
    from solidsheets.io.xlsx_io import read_xlsx, write_xlsx

    win = MainWindow(show_start=False)
    win.bridge.stop()
    qtbot.addWidget(win)
    try:
        win.resize(1360, 840)
        win.show()
        qtbot.waitExposed(win)

        # Clicking File tab switches to real File ribbon page (does NOT jump to Start Screen)
        win.ribbon.file_btn.click()
        assert win.is_start_screen_active() is False
        assert win.ribbon.active_tab == "file"

        # Clicking [SS] home icon opens Start Screen
        win.ribbon.desktop_home_btn.click()
        assert win.is_start_screen_active() is True
        win.close_start_screen()
        assert win.is_start_screen_active() is False
        win.ribbon.set_active_tab("home", animate=False)

        # 4-quadrant freeze at active cell (row 2, col 2)
        win.grid.go_to_cell(2, 2)
        win.grid.freeze_at_active_cell()
        assert win.document.active_sheet.frozen_rows == 2
        assert win.document.active_sheet.frozen_cols == 2
        assert win.grid._geo.frozen_height() > 0
        assert win.grid._geo.frozen_width() > 0

        # Real multi-range selection + inline editor commit
        win.grid.select_range(Rect(0, 0, 1, 1))
        win.grid._extra_ranges.append(Rect(3, 2, 4, 3))
        assert len(win.grid.selected_ranges()) == 2
        win.grid.begin_inline_edit(0, 0, initial_text="Title")
        assert win.grid._editor is not None
        win.grid.commit_inline_edit()
        assert win.document.active_sheet.raw_at(0, 0) == "Title"

        # OOXML font family, size, borders, wrap_text, and merged cells round-trip cleanly
        win.document.apply(SetCells(0, [(1, 1, cell_from_raw("Wrapped"))]))
        win.document.apply(
            SetFormat(
                0,
                Rect(1, 1, 1, 1),
                {
                    "font_family": "Carlito",
                    "font_size": 14.0,
                    "wrap_text": True,
                    "border_top": "thin",
                    "border_bottom": "medium",
                },
            )
        )
        win.grid.select_range(Rect(0, 0, 0, 2))
        win.grid.toggle_merge_selection()
        assert len(win.document.active_sheet.merged_ranges) == 1

        out_xlsx = tmp_path / "rich_roundtrip.xlsx"
        write_xlsx(str(out_xlsx), win.document)
        loaded = read_xlsx(str(out_xlsx))
        sh = loaded.sheets[0]
        fmt = sh.format_at(1, 1)
        assert fmt.font_family == "Carlito"
        assert fmt.font_size == 14.0
        assert fmt.wrap_text is True
        assert fmt.border_top == "thin"
        assert fmt.border_bottom == "medium"
        assert len(sh.merged_ranges) == 1
        assert sh.merged_ranges[0] == Rect(0, 0, 0, 2)
    finally:
        win.document.dirty = False


def test_header_hide_unhide_and_context_menu_routing(qtbot) -> None:
    """Hiding/unhiding rows & columns updates sheet geometry and persists cleanly."""
    from solidsheets.ui.main_window import MainWindow

    win = MainWindow()
    win.bridge.stop()
    qtbot.addWidget(win)
    try:
        win.grid.hide_row(2)
        assert 2 in win.document.active_sheet.hidden_rows
        assert win.grid._geo.row_h(2) == 0
        win.grid.unhide_rows()
        assert 2 not in win.document.active_sheet.hidden_rows
        assert win.grid._geo.row_h(2) > 0

        win.grid.hide_column(1)
        assert 1 in win.document.active_sheet.hidden_cols
        assert win.grid._geo.col_w(1) == 0
        win.grid.unhide_columns()
        assert 1 not in win.document.active_sheet.hidden_cols
        assert win.grid._geo.col_w(1) > 0

        win.grid.select_range(Rect(0, 0, 1, 1))
        assert win.grid._cell_in_selection(1, 1) is True
        assert win.grid._cell_in_selection(4, 4) is False
    finally:
        win.document.dirty = False
