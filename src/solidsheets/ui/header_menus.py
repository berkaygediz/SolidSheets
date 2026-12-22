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

    menu.addSeparator()
    act_fit = QAction(t("autofit_row"), menu)
    act_fit.triggered.connect(lambda: on_autofit_row(row))
    menu.addAction(act_fit)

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
    act_fit = QAction(t("autofit_column"), menu)
    act_fit.triggered.connect(lambda: on_autofit_col(col))
    menu.addAction(act_fit)

    menu.exec(pos)
