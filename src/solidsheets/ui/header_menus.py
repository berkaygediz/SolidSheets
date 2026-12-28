"""Row and column header context menus (localized)."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPoint
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu


def show_row_header_menu(
    pos: QPoint,
    row: int,
    t: Callable[[str], str],
    on_insert_above: Callable[[int], None],
    on_insert_below: Callable[[int], None],
    on_delete_row: Callable[[int], None],
    on_autofit_row: Callable[[int], None],
    parent=None,
    *,
    on_hide_row: Callable[[int], None] | None = None,
    on_unhide_rows: Callable[[], None] | None = None,
    on_set_row_height: Callable[[int], None] | None = None,
    on_clear_row: Callable[[int], None] | None = None,
    has_hidden_rows: bool = False,
) -> None:
    """Display context menu for a vertical row header section."""
    menu = QMenu(parent)
    act_above = QAction(t("add_row_above"), menu)
    act_above.triggered.connect(lambda: on_insert_above(row))
    menu.addAction(act_above)

    act_below = QAction(t("add_row"), menu)
    act_below.triggered.connect(lambda: on_insert_below(row))
    menu.addAction(act_below)

    act_del = QAction(t("delete_row"), menu)
    act_del.triggered.connect(lambda: on_delete_row(row))
    menu.addAction(act_del)

    if on_clear_row is not None:
        act_clr = QAction(t("clear_contents"), menu)
        act_clr.triggered.connect(lambda: on_clear_row(row))
        menu.addAction(act_clr)

    menu.addSeparator()
    if on_set_row_height is not None:
        act_h = QAction("Row Height…", menu)
        act_h.triggered.connect(lambda: on_set_row_height(row))
        menu.addAction(act_h)

    act_fit = QAction(t("autofit_row"), menu)
    act_fit.triggered.connect(lambda: on_autofit_row(row))
    menu.addAction(act_fit)

    if on_hide_row is not None:
        menu.addSeparator()
        act_hide = QAction("Hide Row", menu)
        act_hide.triggered.connect(lambda: on_hide_row(row))
        menu.addAction(act_hide)
    if on_unhide_rows is not None and has_hidden_rows:
        act_unhide = QAction("Unhide Rows", menu)
        act_unhide.triggered.connect(on_unhide_rows)
        menu.addAction(act_unhide)

    menu.exec(pos)


def show_column_header_menu(
    pos: QPoint,
    col: int,
    t: Callable[[str], str],
    on_insert_left: Callable[[int], None],
    on_insert_right: Callable[[int], None],
    on_delete_col: Callable[[int], None],
    on_sort_asc: Callable[[int], None],
    on_sort_desc: Callable[[int], None],
    on_filter_col: Callable[[int], None],
    on_clear_filter: Callable[[], None],
    on_autofit_col: Callable[[int], None],
    filter_active: bool = False,
    parent=None,
    *,
    on_hide_col: Callable[[int], None] | None = None,
    on_unhide_cols: Callable[[], None] | None = None,
    on_set_col_width: Callable[[int], None] | None = None,
    on_clear_col: Callable[[int], None] | None = None,
    has_hidden_cols: bool = False,
) -> None:
    """Display context menu for a horizontal column header section."""
    menu = QMenu(parent)
    act_left = QAction(t("add_column_left"), menu)
    act_left.triggered.connect(lambda: on_insert_left(col))
    menu.addAction(act_left)

    act_right = QAction(t("add_column"), menu)
    act_right.triggered.connect(lambda: on_insert_right(col))
    menu.addAction(act_right)

    act_del = QAction(t("delete_column"), menu)
    act_del.triggered.connect(lambda: on_delete_col(col))
    menu.addAction(act_del)

    if on_clear_col is not None:
        act_clr = QAction(t("clear_contents"), menu)
        act_clr.triggered.connect(lambda: on_clear_col(col))
        menu.addAction(act_clr)

    menu.addSeparator()
    act_asc = QAction(t("sort_asc"), menu)
    act_asc.triggered.connect(lambda: on_sort_asc(col))
    menu.addAction(act_asc)

    act_desc = QAction(t("sort_desc"), menu)
    act_desc.triggered.connect(lambda: on_sort_desc(col))
    menu.addAction(act_desc)

    act_filter = QAction(t("filter_column"), menu)
    act_filter.triggered.connect(lambda: on_filter_col(col))
    menu.addAction(act_filter)

    if filter_active:
        act_clear_f = QAction(t("clear_filter"), menu)
        act_clear_f.triggered.connect(on_clear_filter)
        menu.addAction(act_clear_f)

    menu.addSeparator()
    if on_set_col_width is not None:
        act_w = QAction("Column Width…", menu)
        act_w.triggered.connect(lambda: on_set_col_width(col))
        menu.addAction(act_w)

    act_fit = QAction(t("autofit_column"), menu)
    act_fit.triggered.connect(lambda: on_autofit_col(col))
    menu.addAction(act_fit)

    if on_hide_col is not None:
        menu.addSeparator()
        act_hide = QAction("Hide Column", menu)
        act_hide.triggered.connect(lambda: on_hide_col(col))
        menu.addAction(act_hide)
    if on_unhide_cols is not None and has_hidden_cols:
        act_unhide = QAction("Unhide Columns", menu)
        act_unhide.triggered.connect(on_unhide_cols)
        menu.addAction(act_unhide)

    menu.exec(pos)
