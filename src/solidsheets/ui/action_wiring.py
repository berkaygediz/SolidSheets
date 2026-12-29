"""Action wiring for MainWindow using ActionRegistry."""

from __future__ import annotations

from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QColorDialog

from solidsheets.core.formatting import VALID_NUMBER_FORMATS
from solidsheets.ui.dialogs import HelpDialog, ShortcutsDialog


def register_window_actions(win) -> None:
    """Register every menu, toolbar, and palette action for `win`."""
    r = win.registry.register
    g = win.grid
    r("file.new", "new", win.new_document, category_key="menu_file", shortcut=QKeySequence.StandardKey.New)
    r("file.open", "open", win.open_dialog, category_key="menu_file", shortcut=QKeySequence.StandardKey.Open)
    r("file.save", "save", win.save_document, category_key="menu_file", shortcut=QKeySequence.StandardKey.Save)
    r("file.save_as", "save_as", lambda: win.save_document(True), category_key="menu_file", shortcut="Ctrl+Shift+S")
    r("file.export_csv", "export_csv", lambda: win.io.export_table(win.document, "csv"), category_key="menu_file")
    r("file.export_xlsx", "export_xlsx", lambda: win.io.export_table(win.document, "xlsx"), category_key="menu_file")
    r("file.export_json", "export_json", lambda: win.io.export_table(win.document, "json"), category_key="menu_file")
    r("file.export_markdown", "export_markdown", lambda: win.io.export_table(win.document, "md"), category_key="menu_file")
    r("file.export_pdf", "export_pdf", lambda: win.io.export_pdf_dialog(win.document, win._tokens), category_key="menu_file")
    r("file.print_preview", "print_preview", lambda: win.open_start_screen("print"), category_key="menu_file", shortcut=QKeySequence.StandardKey.Print)
    r("file.exit", "exit", win.close, category_key="menu_file", shortcut=QKeySequence.StandardKey.Quit)

    r("edit.undo", "undo", win.undo, category_key="menu_edit", shortcut=QKeySequence.StandardKey.Undo)
    r("edit.redo", "redo", win.redo, category_key="menu_edit", shortcut=QKeySequence.StandardKey.Redo)
    r("edit.cut", "cut", g.cut_selection, category_key="menu_edit", shortcut=QKeySequence.StandardKey.Cut)
    r("edit.copy", "copy", g.copy_selection, category_key="menu_edit", shortcut=QKeySequence.StandardKey.Copy)
    r("edit.paste", "paste", lambda: g.paste_text(values_only=False), category_key="menu_edit", shortcut=QKeySequence.StandardKey.Paste)
    r("edit.paste_values", "paste_values", lambda: g.paste_text(values_only=True), category_key="menu_edit", shortcut="Ctrl+Shift+V")
    r("edit.fill_down", "fill_down", g.fill_down, category_key="menu_edit", shortcut="Ctrl+D")
    r("edit.fill_right", "fill_right", g.fill_right, category_key="menu_edit", shortcut="Ctrl+R")
    r("edit.clear_contents", "clear_contents", lambda: g.clear_selection(True, False), category_key="menu_edit", shortcut=QKeySequence.StandardKey.Delete)
    r("edit.clear_format", "clear_formatting", lambda: g.clear_selection(False, True), category_key="menu_format")
    r("edit.select_all", "select_all", g.selectAll, category_key="menu_edit", shortcut=QKeySequence.StandardKey.SelectAll)
    r("edit.select_row", "select_row", g.select_current_row, category_key="menu_edit")
    r("edit.select_col", "select_column", g.select_current_column, category_key="menu_edit")
    r("edit.select_used", "select_used", g.select_used_range, category_key="menu_edit")
    r("edit.find", "find", lambda: win.session.show_find_replace(False), category_key="menu_edit", shortcut=QKeySequence.StandardKey.Find)
    r("edit.replace", "replace", lambda: win.session.show_find_replace(True), category_key="menu_edit", shortcut="Ctrl+H")
    r("edit.goto", "goto_cell", win.session.show_goto, category_key="menu_edit", shortcut="Ctrl+G")

    r("view.toggle_dock", "graph_log", win.graph_dock.toggle_drawer, category_key="menu_view")
    r("view.freeze_row", "freeze_row", win.toggle_freeze, category_key="menu_view", checkable=True)
    r("view.freeze_col", "freeze_col", win.toggle_freeze, category_key="menu_view", checkable=True)
    r("view.freeze_panes", "freeze_panes", win.freeze_panes_at_active, category_key="menu_view")
    r("view.unfreeze_panes", "unfreeze_panes", win.unfreeze_panes, category_key="menu_view")
    r("view.show_formulas", "show_formulas", win.toggle_show_formulas, category_key="menu_view", shortcut="Ctrl+`", checkable=True)
    r("view.cycle_theme", "darklight", win.session.cycle_theme, category_key="menu_view", shortcut="Ctrl+Alt+D")
    r("view.zoom_in", "zoom_in", lambda: win.session.zoom(1.1), category_key="menu_view", shortcut="Ctrl+=")
    r("view.zoom_out", "zoom_out", lambda: win.session.zoom(1 / 1.1), category_key="menu_view", shortcut="Ctrl+-")

    r("insert.row_above", "add_row_above", g.insert_row_above, category_key="menu_insert")
    r("insert.row_below", "add_row", g.insert_row_below, category_key="menu_insert", shortcut="Ctrl+Shift+I")
    r("insert.delete_row", "delete_row", g.delete_current_row, category_key="menu_insert", shortcut="Ctrl+Shift+Backspace")
    r("insert.col_left", "add_column_left", g.insert_column_left, category_key="menu_insert")
    r("insert.col_right", "add_column", g.insert_column_right, category_key="menu_insert")
    r("insert.delete_col", "delete_column", g.delete_current_column, category_key="menu_insert")
    r("insert.sheet_add", "sheet_add", win.session.add_sheet, category_key="menu_insert")
    r("insert.sheet_duplicate", "sheet_duplicate", lambda: win.session.duplicate_sheet(win.document.active_index), category_key="menu_insert")
    r("insert.pivot_table", "insert_pivot_table", win.session.open_pivot_table_dialog, category_key="menu_insert")
    r("insert.sparkline", "insert_sparkline", win.session.open_sparkline_dialog, category_key="menu_insert")
    r("fmt.cond_format", "conditional_formatting", win.session.open_conditional_format_dialog, category_key="menu_format")
    r("data.custom_sort", "custom_sort", win.session.open_custom_sort_dialog, category_key="menu_tools")
    r("data.validation", "data_validation", win.session.open_data_validation_dialog, category_key="menu_tools")

    r("fmt.format_painter", "format_painter", win.toggle_format_painter, category_key="menu_format", checkable=True)
    r("fmt.bold", "fmt_bold", lambda: win.toggle_format_flag("bold"), category_key="menu_format", shortcut=QKeySequence.StandardKey.Bold, checkable=True)
    r("fmt.italic", "fmt_italic", lambda: win.toggle_format_flag("italic"), category_key="menu_format", shortcut=QKeySequence.StandardKey.Italic, checkable=True)
    r("fmt.underline", "fmt_underline", lambda: win.toggle_format_flag("underline"), category_key="menu_format", shortcut=QKeySequence.StandardKey.Underline, checkable=True)
    r("fmt.strikethrough", "fmt_strikethrough", lambda: win.toggle_format_flag("strikethrough"), category_key="menu_format", checkable=True)
    r("fmt.align_left", "fmt_align_left", lambda: win.apply_format(align="left"), category_key="menu_format", checkable=True)
    r("fmt.align_center", "fmt_align_center", lambda: win.apply_format(align="center"), category_key="menu_format", checkable=True)
    r("fmt.align_right", "fmt_align_right", lambda: win.apply_format(align="right"), category_key="menu_format", checkable=True)
    r("fmt.valign_top", "fmt_valign_top", lambda: win.apply_format(v_align="top"), category_key="menu_format", checkable=True)
    r("fmt.valign_center", "fmt_valign_center", lambda: win.apply_format(v_align="center"), category_key="menu_format", checkable=True)
    r("fmt.valign_bottom", "fmt_valign_bottom", lambda: win.apply_format(v_align="bottom"), category_key="menu_format", checkable=True)
    r("fmt.inc_decimals", "fmt_inc_decimals", lambda: win.step_decimals(1), category_key="menu_format")
    r("fmt.dec_decimals", "fmt_dec_decimals", lambda: win.step_decimals(-1), category_key="menu_format")
    r("fmt.style_normal", "style_normal", lambda: win.apply_cell_style("normal"), category_key="menu_format")
    r("fmt.style_good", "style_good", lambda: win.apply_cell_style("good"), category_key="menu_format")
    r("fmt.style_bad", "style_bad", lambda: win.apply_cell_style("bad"), category_key="menu_format")
    r("fmt.style_neutral", "style_neutral", lambda: win.apply_cell_style("neutral"), category_key="menu_format")
    r("review.cell_note", "cell_note", win.edit_cell_note, category_key="menu_tools")
    r("review.protect_sheet", "protect_sheet", win.toggle_protect_sheet, category_key="menu_tools", checkable=True)
    r(
        "fmt.text_color",
        "fmt_text_color",
        lambda: win.apply_format(fg_color=c.name()) if (c := QColorDialog.getColor(parent=win)).isValid() else None,
        category_key="menu_format",
    )
    r(
        "fmt.fill_color",
        "fmt_fill_color",
        lambda: win.apply_format(bg_color=c.name()) if (c := QColorDialog.getColor(parent=win)).isValid() else None,
        category_key="menu_format",
    )
    for nf in VALID_NUMBER_FORMATS:
        r(
            f"fmt.nf_{nf}",
            f"nf_{nf}",
            lambda val=nf: win.apply_format(number_format=val, custom_num_fmt=None),
            category_key="menu_format",
            checkable=(nf in ("currency", "percent")),
        )
    r("fmt.autofit_col", "autofit_column", lambda: g.autofit_column(g.current_coord()[1]), category_key="menu_format")
    r("fmt.autofit_row", "autofit_row", lambda: g.autofit_row(g.current_coord()[0]), category_key="menu_format")
    r("fmt.clear_format", "clear_formatting", lambda: g.clear_selection(False, True), category_key="menu_format")

    r("tools.command_palette", "command_palette", win.show_command_palette, category_key="menu_tools", shortcut="Ctrl+Shift+P")
    r("tools.stats", "stats_action", win.session.open_stats_dialog, category_key="menu_tools", shortcut="Ctrl+Alt+S")
    r("tools.recalculate", "recalculate_now", win.session.recalculate_now, category_key="menu_tools", shortcut="F9")
    r("tools.settings", "settings_title", win.session.open_settings_dialog, category_key="menu_tools", shortcut="Ctrl+,")
    for kind, aid in (
        ("line", "chart.line"),
        ("point", "chart.point"),
        ("bar", "chart.bar"),
        ("pie", "chart.pie"),
        ("histogram", "chart.histogram"),
        ("regression", "chart.regression"),
    ):
        r(aid, f"chart_{kind}", lambda k=kind: win.run_chart(k), category_key="charts_menu")
    r("chart.area", "chart_area", lambda: win.run_chart("area"), category_key="charts_menu")
    r("chart.doughnut", "chart_doughnut", lambda: win.run_chart("doughnut"), category_key="charts_menu")
    r("chart.stacked_bar", "chart_stacked_bar", lambda: win.run_chart("stacked_bar"), category_key="charts_menu")
    r("chart.radar", "chart_radar", lambda: win.run_chart("radar"), category_key="charts_menu")
    r("chart.clear", "clear_charts", win.graph_dock.clear_charts, category_key="charts_menu")

    r("help.shortcuts", "shortcut_reference", lambda: ShortcutsDialog(win.t, win).exec(), category_key="menu_help", shortcut="F1")
    r("help.guide", "help", lambda: HelpDialog(win.t, win, lang_tag=win.language_tag).exec(), category_key="menu_help", shortcut="Shift+F1")
    r("help.about", "about", lambda: win.open_start_screen("about"), category_key="menu_help")
