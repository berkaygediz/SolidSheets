"""Clipboard, fill, and context menu operations for SheetView."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtGui import QAction, QGuiApplication, QKeySequence
from PySide6.QtWidgets import QApplication, QMenu

from solidsheets.core.cell import Cell, cell_from_raw
from solidsheets.core.commands import ClearRange, SetCells
from solidsheets.core.selection import Rect
from solidsheets.model.sheet_model import SheetModel


def copy_rect_as_tsv(model: SheetModel, rect: Rect | None) -> str:
    """Copy a rectangular selection as TSV text to the system clipboard."""
    if rect is None:
        return ""
    norm = rect.normalized()
    sheet = model.sheet
    lines = [
        "\t".join(sheet.raw_at(r, c) for c in range(norm.left, norm.right + 1))
        for r in range(norm.top, norm.bottom + 1)
    ]
    text = "\n".join(lines)
    cb = QGuiApplication.clipboard()
    if cb is not None:
        cb.setText(text)
    return text


def paste_tsv_at(
    model: SheetModel,
    start_row: int,
    start_col: int,
    text: str | None = None,
    values_only: bool = False,
) -> bool:
    """Paste TSV text at `(start_row, start_col)` as a single undoable SetCells command."""
    if text is None:
        cb = QGuiApplication.clipboard()
        text = cb.text() if cb is not None else ""
    if not text:
        return False
    rows = [line.split("\t") for line in text.replace("\r\n", "\n").split("\n")]
    if rows and rows[-1] == [""]:
        rows.pop()
    if not rows:
        return False

    sheet = model.sheet
    edits: list[tuple[int, int, Cell]] = []
    for r_off, row_cells in enumerate(rows):
        r = start_row + r_off
        for c_off, raw in enumerate(row_cells):
            c = start_col + c_off
            fmt = sheet.format_at(r, c)
            if values_only and raw.startswith("="):
                raw = ""
            edits.append((r, c, cell_from_raw(raw, fmt=fmt)))

    res = model.document.apply(SetCells(model.sheet_index, edits))
    model.apply_command_result(res)
    return True


def fill_rect(model: SheetModel, rect: Rect | None, axis: str) -> None:
    """Fill top row down (`axis='down'`) or left column right (`axis='right'`)."""
    if rect is None:
        return
    norm = rect.normalized()
    sheet = model.sheet
    edits: list[tuple[int, int, Cell]] = []
    if axis == "down":
        if norm.row_count < 2:
            return
        for c in range(norm.left, norm.right + 1):
            src = sheet.get(norm.top, c)
            for r in range(norm.top + 1, norm.bottom + 1):
                edits.append((r, c, src))
    else:
        if norm.col_count < 2:
            return
        for r in range(norm.top, norm.bottom + 1):
            src = sheet.get(r, norm.left)
            for c in range(norm.left + 1, norm.right + 1):
                edits.append((r, c, src))
    res = model.document.apply(SetCells(model.sheet_index, edits))
    model.apply_command_result(res)


def clear_rect(
    model: SheetModel,
    rect: Rect | None,
    clear_values: bool = True,
    clear_formats: bool = False,
) -> None:
    """Clear values and/or formatting inside `rect` as one undo step."""
    if rect is None:
        return
    res = model.document.apply(
        ClearRange(
            model.sheet_index,
            rect,
            clear_values=clear_values,
            clear_formats=clear_formats,
        )
    )
    model.apply_command_result(res)


def build_cell_context_menu(view, t: Callable[[str], str]) -> QMenu:
    """Construct the localized cell right-click menu."""
    menu = QMenu(view)

    cut = QAction(t("cut"), menu)
    cut.setShortcut(QKeySequence.StandardKey.Cut)
    cut.triggered.connect(view.cut_selection)
    menu.addAction(cut)

    copy = QAction(t("copy"), menu)
    copy.setShortcut(QKeySequence.StandardKey.Copy)
    copy.triggered.connect(view.copy_selection)
    menu.addAction(copy)

    cb = QApplication.clipboard()
    has_clip = bool(cb and cb.text())

    paste = QAction(t("paste"), menu)
    paste.setShortcut(QKeySequence.StandardKey.Paste)
    paste.triggered.connect(lambda: view.paste_text())
    paste.setEnabled(has_clip)
    menu.addAction(paste)

    paste_val = QAction(t("paste_values"), menu)
    paste_val.triggered.connect(lambda: view.paste_text(values_only=True))
    paste_val.setEnabled(has_clip)
    menu.addAction(paste_val)

    menu.addSeparator()
    menu.addAction("Merge / Unmerge Cells", view.toggle_merge_selection)
    border_menu = menu.addMenu("Borders")
    for blabel, bpreset in (
        ("All Borders", "all"),
        ("Outside Borders", "outer"),
        ("Thick Outside Border", "thick_outer"),
        ("Bottom Border", "bottom"),
        ("Top Border", "top"),
        ("No Border", "none"),
    ):
        border_menu.addAction(blabel, lambda _c=False, p=bpreset: view.apply_borders_preset(p))

    menu.addSeparator()
    clear = QAction(t("clear_contents"), menu)
    clear.setShortcut(QKeySequence.StandardKey.Delete)
    clear.triggered.connect(lambda: view.clear_selection(True, False))
    menu.addAction(clear)

    clear_fmt = QAction(t("clear_formatting"), menu)
    clear_fmt.triggered.connect(lambda: view.clear_selection(False, True))
    menu.addAction(clear_fmt)

    menu.addSeparator()
    chart_menu = menu.addMenu(t("charts_menu"))
    for kind in ("line", "bar", "pie", "point", "histogram", "regression"):
        chart_menu.addAction(t(f"chart_{kind}"), lambda k=kind: view.chartRequested.emit(k))

    menu.addAction(t("stats_action"), view.statsRequested.emit)

    menu.addSeparator()
    row_menu = menu.addMenu(t("rows"))
    row_menu.addAction(t("add_row_above"), lambda: view.insert_row_above())
    row_menu.addAction(t("add_row"), lambda: view.insert_row_below())
    row_menu.addAction(t("delete_row"), lambda: view.delete_current_row())

    col_menu = menu.addMenu(t("columns"))
    col_menu.addAction(t("add_column_left"), lambda: view.insert_column_left())
    col_menu.addAction(t("add_column"), lambda: view.insert_column_right())
    col_menu.addAction(t("delete_column"), lambda: view.delete_current_column())
    return menu
