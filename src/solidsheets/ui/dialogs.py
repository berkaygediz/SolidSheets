"""Core data-entry dialogs: CSV import options, Go To, Filter, Sheet Name, and Meshranium history."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from solidsheets.bridge.history import BridgeTransfer
from solidsheets.io.csv_io import CsvOptions, detect_csv_options, preview_csv
from solidsheets.ui.about_help import AboutDialog, HelpDialog, ShortcutsDialog, show_about_dialog
from solidsheets.ui.window_utils import position_dialog_in_parent

__all__ = [
    "AboutDialog",
    "CsvImportDialog",
    "FilterDialog",
    "GoToDialog",
    "HelpDialog",
    "SheetNameDialog",
    "ShortcutsDialog",
    "show_about_dialog",
    "show_bridge_history_dialog",
]


class CsvImportDialog(QDialog):
    """Interactive CSV import dialog with encoding, delimiter, header toggle, and 10-row preview."""

    def __init__(self, path: str, translator: Callable[[str], str], parent=None) -> None:
        super().__init__(parent)
        self._path = path
        self._t = translator
        self.setWindowTitle(translator("csv_import_title"))
        self.setMinimumSize(340, 360)
        self.resize(580, 420)

        detected = detect_csv_options(path)
        layout = QVBoxLayout(self)

        form = QFormLayout()
        self.delim_combo = QComboBox(self)
        for label_key, delim in (
            ("delim_comma", ","),
            ("delim_semicolon", ";"),
            ("delim_tab", "\t"),
            ("delim_pipe", "|"),
        ):
            self.delim_combo.addItem(translator(label_key), delim)
        self.delim_combo.setCurrentIndex(max(0, self.delim_combo.findData(detected.delimiter)))

        self.enc_combo = QComboBox(self)
        for enc in ("utf-8-sig", "utf-8", "cp1254", "latin-1"):
            self.enc_combo.addItem(enc, enc)
        self.enc_combo.setCurrentIndex(max(0, self.enc_combo.findData(detected.encoding)))

        self.header_chk = QCheckBox(translator("csv_header_row"), self)
        self.header_chk.setChecked(True)

        form.addRow(translator("csv_delimiter"), self.delim_combo)
        form.addRow(translator("csv_encoding"), self.enc_combo)
        form.addRow("", self.header_chk)
        layout.addLayout(form)

        self.preview_table = QTableWidget(self)
        self.preview_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.preview_table, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.delim_combo.currentIndexChanged.connect(self._refresh_preview)
        self.enc_combo.currentIndexChanged.connect(self._refresh_preview)
        self._refresh_preview()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        position_dialog_in_parent(self)

    def selected_options(self) -> CsvOptions:
        return CsvOptions(
            delimiter=str(self.delim_combo.currentData()),
            encoding=str(self.enc_combo.currentData()),
            has_header=self.header_chk.isChecked(),
        )

    def _refresh_preview(self) -> None:
        try:
            rows = preview_csv(self._path, self.selected_options(), limit=10)
        except Exception:  # noqa: BLE001
            rows = []
        cols = max((len(r) for r in rows), default=0)
        self.preview_table.setRowCount(len(rows))
        self.preview_table.setColumnCount(cols)
        for r_idx, row in enumerate(rows):
            for c_idx, val in enumerate(row):
                self.preview_table.setItem(r_idx, c_idx, QTableWidgetItem(val))


class GoToDialog(QDialog):
    """Prompt for a target A1 or Sheet!A1 coordinate."""

    def __init__(self, translator: Callable[[str], str], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(translator("goto_cell"))
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(translator("goto_prompt"), self))
        self.input = QLineEdit(self)
        self.input.setPlaceholderText("B12")
        layout.addWidget(self.input)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        position_dialog_in_parent(self)

    def target_text(self) -> str:
        return self.input.text().strip()


class FilterDialog(QDialog):
    """Column filter input dialog."""

    def __init__(self, translator: Callable[[str], str], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(translator("filter_column"))
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(translator("filter_prompt"), self))
        self.input = QLineEdit(self)
        layout.addWidget(self.input)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        position_dialog_in_parent(self)

    def query(self) -> str:
        return self.input.text()


def show_bridge_history_dialog(
    history: list[BridgeTransfer],
    translator: Callable[[str], str],
    parent=None,
) -> None:
    """Display bounded Meshranium transfer history."""
    if not history:
        QMessageBox.information(parent, translator("bridge_name"), translator("bridge_no_transfers"))
        return
    lines = [
        f"{idx + 1}. {item.title} ({item.rows} x {item.columns}) - {item.received_at}"
        for idx, item in enumerate(history)
    ]
    QMessageBox.information(parent, translator("bridge_history_title"), "\n".join(lines))


class SheetNameDialog(QDialog):
    """Prompt for adding or renaming a sheet tab."""

    def __init__(self, title: str, initial: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        layout = QVBoxLayout(self)
        self.input = QLineEdit(initial, self)
        self.input.selectAll()
        layout.addWidget(self.input)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.setWindowModality(Qt.WindowModality.WindowModal)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        position_dialog_in_parent(self)

    def sheet_name(self) -> str:
        return self.input.text().strip()
