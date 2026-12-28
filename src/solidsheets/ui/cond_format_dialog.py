"""Conditional Formatting and Sparkline creation dialogs for SolidSheets."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

__all__ = ["ConditionalFormatDialog", "SparklineDialog"]


class ConditionalFormatDialog(QDialog):
    """Create or clear Data Bar, Color Scale, or Icon Set rules on the active selection."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Conditional Formatting")
        self.setMinimumWidth(340)
        self._clear_requested = False

        lay = QVBoxLayout(self)
        form = QFormLayout()
        self._kind_combo = QComboBox(self)
        self._kind_combo.addItem("Data Bar (Horizontal Fill)", "data_bar")
        self._kind_combo.addItem("Color Scale (3-Color Heatmap)", "color_scale")
        self._kind_combo.addItem("Icon Set (3-Tier Arrows)", "icon_set")
        form.addRow("Rule Type:", self._kind_combo)
        lay.addLayout(form)

        clear_btn = QPushButton("Clear All Visual Rules on Sheet", self)
        clear_btn.clicked.connect(self._request_clear)
        lay.addWidget(clear_btn)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def _request_clear(self) -> None:
        self._clear_requested = True
        self.accept()

    @property
    def clear_requested(self) -> bool:
        return self._clear_requested

    def selected_kind(self) -> str:
        return str(self._kind_combo.currentData() or "data_bar")


class SparklineDialog(QDialog):
    """Create a Line, Column, or Win/Loss in-cell Sparkline from a data range."""

    def __init__(
        self,
        default_data_range: str = "A1:D1",
        default_location: str = "E1",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Insert Sparkline")
        self.setMinimumWidth(340)

        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Choose the data range and destination cell for the sparkline:", self))
        form = QFormLayout()
        self._kind_combo = QComboBox(self)
        self._kind_combo.addItem("Line", "line")
        self._kind_combo.addItem("Column", "column")
        self._kind_combo.addItem("Win / Loss", "winloss")
        form.addRow("Type:", self._kind_combo)

        self._data_edit = QLineEdit(default_data_range, self)
        form.addRow("Data Range:", self._data_edit)

        self._loc_edit = QLineEdit(default_location, self)
        form.addRow("Location Cell:", self._loc_edit)
        lay.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def spec_inputs(self) -> tuple[str, str, str]:
        """Return `(kind, data_range_a1, location_a1)`."""
        return (
            str(self._kind_combo.currentData() or "line"),
            self._data_edit.text().strip(),
            self._loc_edit.text().strip(),
        )
