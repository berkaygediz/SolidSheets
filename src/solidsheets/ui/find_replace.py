"""Modeless Find and Replace dialog with live highlighting across sheets."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from solidsheets.core.cell import cell_from_raw
from solidsheets.core.commands import SetCells
from solidsheets.core.document import Document
from solidsheets.ui.window_utils import position_dialog_in_parent

MatchCoord = tuple[int, int, int]  # (sheet_index, row, col)


class FindReplaceDialog(QDialog):
    """Modeless stay-on-top Find & Replace dialog."""

    navigateToMatch = Signal(int, int, int)
    matchesChanged = Signal(int, object, object)
    documentEdited = Signal(object)

    def __init__(
        self,
        get_document: Callable[[], Document],
        translator: Callable[[str], str],
        parent=None,
    ) -> None:
        super().__init__(parent, Qt.WindowType.Dialog)
        self._get_doc = get_document
        self._t = translator
        self._matches: list[MatchCoord] = []
        self._cursor: int = -1

        self.setMinimumWidth(340)
        self.resize(430, 175)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        form = QGridLayout()
        self._lbl_find = QLabel(self)
        self.find_input = QLineEdit(self)
        self._lbl_replace = QLabel(self)
        self.replace_input = QLineEdit(self)

        form.addWidget(self._lbl_find, 0, 0)
        form.addWidget(self.find_input, 0, 1)
        form.addWidget(self._lbl_replace, 1, 0)
        form.addWidget(self.replace_input, 1, 1)
        layout.addLayout(form)

        opts = QHBoxLayout()
        self.chk_case = QCheckBox(self)
        self.chk_whole = QCheckBox(self)
        self.chk_all_sheets = QCheckBox(self)
        opts.addWidget(self.chk_case)
        opts.addWidget(self.chk_whole)
        opts.addWidget(self.chk_all_sheets)
        layout.addLayout(opts)

        btns = QHBoxLayout()
        self.btn_prev = QPushButton(self)
        self.btn_next = QPushButton(self)
        self.btn_replace = QPushButton(self)
        self.btn_replace_all = QPushButton(self)
        for btn in (self.btn_prev, self.btn_next, self.btn_replace, self.btn_replace_all):
            btns.addWidget(btn)
        layout.addLayout(btns)

        self.footer_label = QLabel(self)
        layout.addWidget(self.footer_label)

        self.find_input.textChanged.connect(self.refresh_matches)
        self.chk_case.toggled.connect(self.refresh_matches)
        self.chk_whole.toggled.connect(self.refresh_matches)
        self.chk_all_sheets.toggled.connect(self.refresh_matches)

        self.btn_prev.clicked.connect(self.find_prev)
        self.btn_next.clicked.connect(self.find_next)
        self.btn_replace.clicked.connect(self.replace_current)
        self.btn_replace_all.clicked.connect(self.replace_all)

        self.retranslate(translator)

    def open_mode(self, replace: bool = False) -> None:
        self.replace_input.setVisible(replace)
        self._lbl_replace.setVisible(replace)
        self.btn_replace.setVisible(replace)
        self.btn_replace_all.setVisible(replace)
        if not self.isVisible():
            position_dialog_in_parent(self, top_spotlight=True)
        self.show()
        self.raise_()
        self.find_input.setFocus()
        self.find_input.selectAll()
        self.refresh_matches()

    def _collect_matches(self) -> list[MatchCoord]:
        query = self.find_input.text()
        if not query:
            return []
        doc = self._get_doc()
        case = self.chk_case.isChecked()
        whole = self.chk_whole.isChecked()
        needle = query if case else query.casefold()

        sheet_indices = (
            range(len(doc.sheets))
            if self.chk_all_sheets.isChecked()
            else (doc.active_index,)
        )
        found: list[MatchCoord] = []
        for s_idx in sheet_indices:
            sheet = doc.sheets[s_idx]
            for r, c, cell in sheet.iter_populated():
                hay = cell.raw
                cmp_hay = hay if case else hay.casefold()
                ok = (cmp_hay == needle) if whole else (needle in cmp_hay)
                if ok:
                    found.append((s_idx, r, c))
        return found

    def refresh_matches(self) -> None:
        self._matches = self._collect_matches()
        self._cursor = 0 if self._matches else -1
        self._emit_highlight()
        self._update_footer()

    def _emit_highlight(self) -> None:
        doc = self._get_doc()
        active_set = {(r, c) for s, r, c in self._matches if s == doc.active_index}
        current = (
            (self._matches[self._cursor][1], self._matches[self._cursor][2])
            if 0 <= self._cursor < len(self._matches)
            and self._matches[self._cursor][0] == doc.active_index
            else None
        )
        self.matchesChanged.emit(doc.active_index, active_set, current)

    def _update_footer(self) -> None:
        total = len(self._matches)
        if not self.find_input.text():
            self.footer_label.setText("")
        elif total == 0:
            self.footer_label.setText(self._t("find_no_matches"))
        else:
            self.footer_label.setText(
                self._t("find_match_count").format(current=self._cursor + 1, total=total)
            )

    def find_next(self) -> MatchCoord | None:
        if not self._matches:
            self.refresh_matches()
            if not self._matches:
                return None
        else:
            self._cursor = (self._cursor + 1) % len(self._matches)
        coord = self._matches[self._cursor]
        self.navigateToMatch.emit(*coord)
        self._emit_highlight()
        self._update_footer()
        return coord

    def find_prev(self) -> MatchCoord | None:
        if not self._matches:
            self.refresh_matches()
            if not self._matches:
                return None
        else:
            self._cursor = (self._cursor - 1) % len(self._matches)
        coord = self._matches[self._cursor]
        self.navigateToMatch.emit(*coord)
        self._emit_highlight()
        self._update_footer()
        return coord

    def _replace_text(self, raw: str, query: str, rep: str) -> str:
        if self.chk_whole.isChecked():
            return rep
        if self.chk_case.isChecked():
            return raw.replace(query, rep)
        low_raw = raw.casefold()
        low_q = query.casefold()
        out: list[str] = []
        i = 0
        qlen = len(query)
        while i < len(raw):
            pos = low_raw.find(low_q, i)
            if pos < 0:
                out.append(raw[i:])
                break
            out.append(raw[i:pos])
            out.append(rep)
            i = pos + qlen
        return "".join(out)

    def replace_current(self) -> bool:
        if not self._matches:
            self.refresh_matches()
        if not self._matches or self._cursor < 0:
            return False
        s_idx, r, c = self._matches[self._cursor]
        doc = self._get_doc()
        sheet = doc.sheets[s_idx]
        new_raw = self._replace_text(
            sheet.raw_at(r, c), self.find_input.text(), self.replace_input.text()
        )
        res = doc.apply(SetCells(s_idx, [(r, c, cell_from_raw(new_raw, fmt=sheet.format_at(r, c)))]))
        self.documentEdited.emit(res)
        self.refresh_matches()
        return True

    def replace_all(self) -> int:
        matches = self._collect_matches()
        if not matches:
            return 0
        doc = self._get_doc()
        query = self.find_input.text()
        rep = self.replace_input.text()
        by_sheet: dict[int, list[tuple[int, int, object]]] = {}
        for s_idx, r, c in matches:
            sheet = doc.sheets[s_idx]
            new_raw = self._replace_text(sheet.raw_at(r, c), query, rep)
            by_sheet.setdefault(s_idx, []).append(
                (r, c, cell_from_raw(new_raw, fmt=sheet.format_at(r, c)))
            )
        for s_idx, edits in by_sheet.items():
            res = doc.apply(SetCells(s_idx, edits))  # type: ignore[arg-type]
            self.documentEdited.emit(res)
        self.refresh_matches()
        return len(matches)

    def closeEvent(self, event) -> None:  # noqa: N802
        self.matchesChanged.emit(self._get_doc().active_index, set(), None)
        super().closeEvent(event)

    def retranslate(self, translator: Callable[[str], str]) -> None:
        self._t = translator
        self.setWindowTitle(translator("find_replace_title"))
        self._lbl_find.setText(translator("find_label"))
        self._lbl_replace.setText(translator("replace_label"))
        self.chk_case.setText(translator("match_case"))
        self.chk_whole.setText(translator("whole_cell"))
        self.chk_all_sheets.setText(translator("all_sheets"))
        self.btn_prev.setText(translator("find_prev"))
        self.btn_next.setText(translator("find_next"))
        self.btn_replace.setText(translator("replace_one"))
        self.btn_replace_all.setText(translator("replace_all"))
        self._update_footer()
