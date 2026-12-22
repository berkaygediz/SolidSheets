"""Shared window positioning helper clamping dialogs inside MainWindow and active screen."""

from __future__ import annotations

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget


def position_dialog_in_parent(dlg: QWidget, top_spotlight: bool = False) -> None:
    """Place `dlg` centered (or spotlight top-center) inside its parent window & screen."""
    par = dlg.parentWidget()
    if par is not None:
        pg = par.frameGeometry()
        x = pg.center().x() - dlg.width() // 2
        y = (
            pg.top() + max(56, pg.height() // 7)
            if top_spotlight
            else pg.center().y() - dlg.height() // 2
        )
    else:
        scr = QGuiApplication.primaryScreen()
        if scr is None:
            return
        ag = scr.availableGeometry()
        x = ag.center().x() - dlg.width() // 2
        y = ag.center().y() - dlg.height() // 2

    target_pt = dlg.mapToGlobal(dlg.rect().topLeft()) if par is None else par.frameGeometry().center()
    scr = QGuiApplication.screenAt(target_pt) or QGuiApplication.primaryScreen()
    if scr is not None:
        ag = scr.availableGeometry()
        x = max(ag.left() + 8, min(x, ag.right() - dlg.width() - 8))
        y = max(ag.top() + 8, min(y, ag.bottom() - dlg.height() - 8))
    dlg.move(x, y)
