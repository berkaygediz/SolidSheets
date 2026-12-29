"""Formula bar with A1 Name Box, live fx popup trigger, F4 toggle, and zero-reflow overlay expand."""

from __future__ import annotations

import re
from collections.abc import Callable

from PySide6.QtCore import QEasingCurve, QPoint, QRect, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPlainTextEdit, QPushButton, QWidget

from solidsheets.core.selection import cell_to_a1, parse_a1
from solidsheets.ui.fx_popup import FxPopup
from solidsheets.ui.icons import chevron_icon, line_icon
from solidsheets.ui.theme import LIGHT

_REF_TOKEN_RE = re.compile(r"(\$?)([A-Za-z]{1,3})(\$?)([1-9][0-9]*)")


def toggle_absolute_ref_at_cursor(text: str, cursor_pos: int) -> tuple[str, int]:
    """Cycle `$` anchors (`A1 -> $A$1 -> A$1 -> $A1 -> A1`) near `cursor_pos`."""
    for m in _REF_TOKEN_RE.finditer(text):
        if m.start() <= cursor_pos <= m.end():
            c_abs, col, r_abs, row = m.groups()
            if not c_abs and not r_abs:
                rep = f"${col}${row}"
            elif c_abs and r_abs:
                rep = f"{col}${row}"
            elif not c_abs and r_abs:
                rep = f"${col}{row}"
            else:
                rep = f"{col}{row}"
            new_text = text[: m.start()] + rep + text[m.end() :]
            return new_text, m.start() + len(rep)
    return text, cursor_pos


class _FormulaEditor(QPlainTextEdit):
    commitRequested = Signal()
    escapeRequested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.document().setDocumentMargin(2)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        key, mods = event.key(), event.modifiers()
        if key == Qt.Key.Key_Escape:
            self.escapeRequested.emit()
            event.accept()
            return
        if key == Qt.Key.Key_F4:
            cursor = self.textCursor()
            new_text, new_pos = toggle_absolute_ref_at_cursor(self.toPlainText(), cursor.position())
            if new_text != self.toPlainText():
                self.setPlainText(new_text)
                cursor.setPosition(new_pos)
                self.setTextCursor(cursor)
            event.accept()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if mods & Qt.KeyboardModifier.AltModifier:
                self.insertPlainText("\n")
                event.accept()
                return
            self.commitRequested.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class FormulaBar(QWidget):
    """Top formula bar using an overlay editor expansion so MainWindow never reflows mid-animation."""

    formulaCommitted = Signal(str)
    formulaTextChanged = Signal(str)
    jumpRequested = Signal(int, int)
    fxClicked = Signal()
    allFormulasRequested = Signal()

    def __init__(self, translator: Callable[[str], str], parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("FormulaBarHost")
        self._t = translator
        self._mobile_mode = False
        self._expanded = False
        self._animations_enabled = True
        self._syncing_overlay = False
        self._last_point_span: tuple[int, int] | None = None
        self._context_provider: Callable[[], tuple] | None = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 3, 8, 3)
        layout.setSpacing(4)

        self.name_box = QLineEdit("A1", self)
        self.name_box.setFixedWidth(84)
        self.name_box.setFixedHeight(26)
        self.name_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.name_box.returnPressed.connect(self._on_name_return)

        self.fx_btn = QPushButton("fx", self)
        self.fx_btn.setObjectName("FormulaIconBtn")
        self.fx_btn.setFixedSize(28, 26)
        self.fx_btn.clicked.connect(self._on_fx)

        self.editor = _FormulaEditor(self)
        self.editor.setTabChangesFocus(True)
        self.editor.setFixedHeight(26)
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.editor.commitRequested.connect(self._commit_from_active)
        self.editor.textChanged.connect(self._sync_to_overlay)

        self._overlay_editor: _FormulaEditor | None = None
        self._overlay_anim = QVariantAnimation(self)
        self._overlay_anim.setDuration(165)
        self._overlay_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._overlay_anim.valueChanged.connect(self._on_overlay_anim_step)
        self._overlay_anim.finished.connect(self._on_overlay_anim_done)

        self.expand_btn = QPushButton(self)
        self.expand_btn.setObjectName("FormulaIconBtn")
        self._icon_color = LIGHT.text
        self.expand_btn.setIcon(chevron_icon(self._icon_color, up=False))
        self.expand_btn.setFixedSize(26, 26)
        self.expand_btn.setCheckable(True)
        self.expand_btn.toggled.connect(self._set_expanded)

        self.cancel_btn = QPushButton("", self)
        self.cancel_btn.setObjectName("FormulaIconBtn")
        self.cancel_btn.setIcon(line_icon("close_x", self._icon_color, 13))
        self.cancel_btn.setFixedSize(24, 26)
        self.cancel_btn.setToolTip("Cancel edit (Esc)")
        self.cancel_btn.clicked.connect(lambda: self.editor.escapeRequested.emit())

        self.commit_btn = QPushButton("", self)
        self.commit_btn.setObjectName("FormulaIconBtn")
        self.commit_btn.setIcon(line_icon("check_ok", self._icon_color, 13))
        self.commit_btn.setFixedSize(24, 26)
        self.commit_btn.setToolTip("Commit edit (Enter)")
        self.commit_btn.clicked.connect(self._commit_from_active)

        self._fx_popup: FxPopup | None = None

        layout.addWidget(self.name_box)
        layout.addWidget(self.cancel_btn)
        layout.addWidget(self.commit_btn)
        layout.addWidget(self.fx_btn)
        layout.addWidget(self.editor, 1)
        layout.addWidget(self.expand_btn)
        self.retranslate(translator)

    def set_animations_enabled(self, enabled: bool) -> None:
        self._animations_enabled = bool(enabled)

    def set_mobile_mode(self, enabled: bool) -> None:
        """Scale formula bar controls for touch tapping on mobile viewports."""
        self._mobile_mode = bool(enabled)
        h = 36 if enabled else 28
        self.name_box.setMinimumHeight(h)
        self.fx_btn.setMinimumHeight(h)
        self.editor.setFixedHeight(h)
        self.expand_btn.setMinimumHeight(h)
        self.editor.setPlaceholderText(
            self._t("formula") if self._mobile_mode else self._t("formula_placeholder")
        )

    def set_context_provider(self, provider: Callable[[], tuple]) -> None:
        """Supply `(doc, sheet_index, selected_rect, cur_r, cur_c, lang_tag)` for live fx popup."""
        self._context_provider = provider

    def set_cell(self, row: int, col: int, raw: str) -> None:
        self.name_box.setText(cell_to_a1(row, col))
        self.editor.blockSignals(True)
        self.editor.setPlainText(raw)
        self.editor.blockSignals(False)
        if self._overlay_editor is not None and self._overlay_editor.isVisible():
            self._syncing_overlay = True
            self._overlay_editor.setPlainText(raw)
            self._syncing_overlay = False

    def _on_name_return(self) -> None:
        if (parsed := parse_a1(self.name_box.text())) is not None:
            self.jumpRequested.emit(parsed[0], parsed[1])

    def _commit_from_active(self) -> None:
        text = (
            self._overlay_editor.toPlainText()
            if self._overlay_editor is not None and self._overlay_editor.isVisible()
            else self.editor.toPlainText()
        )
        if self._expanded:
            self.expand_btn.setChecked(False)
        self.formulaCommitted.emit(text)

    def _ensure_overlay(self) -> _FormulaEditor:
        if self._overlay_editor is None:
            host = self.window() if self.window() is not self else self
            ov = _FormulaEditor(host)
            ov.setObjectName("FormulaExpandOverlay")
            ov.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            ov.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
            ov.commitRequested.connect(self._commit_from_active)
            ov.escapeRequested.connect(lambda: self.expand_btn.setChecked(False))
            ov.textChanged.connect(self._sync_from_overlay)
            ov.hide()
            self._overlay_editor = ov
        return self._overlay_editor

    def _active_editor(self) -> _FormulaEditor:
        if self._overlay_editor is not None and self._overlay_editor.isVisible():
            return self._overlay_editor
        return self.editor

    def is_point_mode_active(self) -> bool:
        """True when the user is typing a formula and clicking a grid cell should insert a reference."""
        ed = self._active_editor()
        if not ed.hasFocus():
            return False
        text = ed.toPlainText()
        if not text.startswith("="):
            return False
        pos = ed.textCursor().position()
        prefix = text[:pos].rstrip()
        return bool(prefix) and prefix[-1] in "=+-*/^&(,;:<>"

    def insert_point_reference(self, ref_text: str, replace_last: bool = False) -> bool:
        """Insert or update an A1/A1:B2 range reference at the FormulaBar cursor."""
        ed = self._active_editor()
        text = ed.toPlainText()
        if not text.startswith("="):
            return False
        cursor = ed.textCursor()
        if replace_last and self._last_point_span is not None:
            start, end = self._last_point_span
            if 0 <= start <= end <= len(text):
                new_text = text[:start] + ref_text + text[end:]
                ed.setPlainText(new_text)
                new_end = start + len(ref_text)
                self._last_point_span = (start, new_end)
                cursor.setPosition(new_end)
                ed.setTextCursor(cursor)
                ed.setFocus()
                return True
        pos = cursor.position()
        new_text = text[:pos] + ref_text + text[pos:]
        ed.setPlainText(new_text)
        new_end = pos + len(ref_text)
        self._last_point_span = (pos, new_end)
        cursor.setPosition(new_end)
        ed.setTextCursor(cursor)
        ed.setFocus()
        return True

    def _sync_to_overlay(self) -> None:
        self.formulaTextChanged.emit(self.editor.toPlainText())
        if not self._syncing_overlay and self._overlay_editor is not None and self._overlay_editor.isVisible():
            self._syncing_overlay = True
            self._overlay_editor.setPlainText(self.editor.toPlainText())
            self._syncing_overlay = False

    def _sync_from_overlay(self) -> None:
        if not self._syncing_overlay and self._overlay_editor is not None:
            self.formulaTextChanged.emit(self._overlay_editor.toPlainText())
            self._syncing_overlay = True
            self.editor.setPlainText(self._overlay_editor.toPlainText())
            self._syncing_overlay = False

    def _on_overlay_anim_step(self, value: object) -> None:
        if self._overlay_editor is not None:
            r = self._overlay_editor.geometry()
            self._overlay_editor.setGeometry(QRect(r.x(), r.y(), r.width(), int(value)))

    def _on_overlay_anim_done(self) -> None:
        if not self._expanded and self._overlay_editor is not None:
            self._overlay_editor.hide()

    def set_icon_color(self, color_hex: str) -> None:
        self._icon_color = color_hex
        self.expand_btn.setIcon(chevron_icon(color_hex, up=self._expanded))
        self.cancel_btn.setIcon(line_icon("close_x", color_hex, 13))
        self.commit_btn.setIcon(line_icon("check_ok", color_hex, 13))

    def _set_expanded(self, expanded: bool) -> None:
        self._expanded = expanded
        self.expand_btn.setIcon(chevron_icon(self._icon_color, up=expanded))
        ov = self._ensure_overlay()
        host = ov.parentWidget() or self
        origin = self.editor.mapTo(host, QPoint(0, 0))
        w = max(120, self.editor.width())
        self._overlay_anim.stop()
        if expanded:
            self._syncing_overlay = True
            ov.setPlainText(self.editor.toPlainText())
            self._syncing_overlay = False
            ov.setGeometry(origin.x(), origin.y(), w, 28)
            ov.show()
            ov.raise_()
            ov.setFocus()
            if not self._animations_enabled:
                ov.setGeometry(origin.x(), origin.y(), w, 112)
            else:
                self._overlay_anim.setStartValue(28)
                self._overlay_anim.setEndValue(112)
                self._overlay_anim.start()
        elif not self._animations_enabled:
            ov.hide()
        else:
            self._overlay_anim.setStartValue(max(28, ov.height()))
            self._overlay_anim.setEndValue(28)
            self._overlay_anim.start()

    def _on_fx(self) -> None:
        self.fxClicked.emit()
        if self._context_provider is None:
            text = self.editor.toPlainText()
            if not text.startswith("="):
                self.editor.setPlainText("=" + text)
            self.editor.setFocus()
            return
        if self._fx_popup is None:
            self._fx_popup = FxPopup(self._t, self)
            self._fx_popup.formulaPicked.connect(self._apply_fx_pick)
            self._fx_popup.allFormulasRequested.connect(self.allFormulasRequested.emit)
        doc, sheet_idx, rect, cur_r, cur_c, lang_tag = self._context_provider()
        self._fx_popup.open_for_context(
            self.fx_btn.mapToGlobal(self.fx_btn.rect().bottomLeft()),
            doc, sheet_idx, rect, cur_r, cur_c, lang_tag,
        )

    def _apply_fx_pick(self, formula: str, target_row: object, target_col: object) -> None:
        if isinstance(target_row, int) and isinstance(target_col, int):
            self.jumpRequested.emit(target_row, target_col)
        self.editor.setPlainText(formula)
        self.editor.setFocus()
        cursor = self.editor.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.editor.setTextCursor(cursor)
        if isinstance(target_row, int) and isinstance(target_col, int):
            self.formulaCommitted.emit(formula)

    def retranslate(self, translator: Callable[[str], str]) -> None:
        self._t = translator
        self.name_box.setAccessibleName(translator("name_box_label"))
        self.name_box.setToolTip(translator("name_box_tooltip"))
        self.fx_btn.setToolTip(translator("fx_tooltip"))
        self.fx_btn.setAccessibleName(translator("fx_tooltip"))
        self.editor.setPlaceholderText(
            translator("formula") if self._mobile_mode else translator("formula_placeholder")
        )
        self.editor.setAccessibleName(translator("formula"))
        self.expand_btn.setToolTip(translator("expand_formula_tooltip"))
        self._fx_popup = None
