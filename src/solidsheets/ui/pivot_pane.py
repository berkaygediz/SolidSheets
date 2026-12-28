"""Data Validation dialog and PivotTable builder dialog for SolidSheets."""

from __future__ import annotations

from typing import Literal, cast

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from solidsheets.core.pivot import PivotSpec
from solidsheets.core.validation import (
    ErrorStyle,
    ValidationKind,
    ValidationOperator,
    ValidationRule,
)

__all__ = ["DataValidationDialog", "PivotTableDialog"]


class DataValidationDialog(QDialog):
    """Configure cell Data Validation settings (Whole, Decimal, List, Text Length)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Data Validation")
        self.setMinimumWidth(380)

        lay = QVBoxLayout(self)
        form = QFormLayout()

        self._kind_combo = QComboBox(self)
        for key, label in (
            ("any", "Any value"),
            ("whole", "Whole number"),
            ("decimal", "Decimal"),
            ("list", "List (comma-separated)"),
            ("text_length", "Text length"),
        ):
            self._kind_combo.addItem(label, key)
        form.addRow("Allow:", self._kind_combo)

        self._op_combo = QComboBox(self)
        for key, label in (
            ("between", "between"),
            ("not_between", "not between"),
            ("equal", "equal to"),
            ("not_equal", "not equal to"),
            ("greater", "greater than"),
            ("less", "less than"),
            ("greater_or_equal", "greater than or equal to"),
            ("less_or_equal", "less than or equal to"),
        ):
            self._op_combo.addItem(label, key)
        form.addRow("Data:", self._op_combo)

        self._val1 = QLineEdit(self)
        self._val1.setPlaceholderText("Minimum / Value / A, B, C")
        form.addRow("Minimum / Source:", self._val1)

        self._val2 = QLineEdit(self)
        self._val2.setPlaceholderText("Maximum (for between)")
        form.addRow("Maximum:", self._val2)

        self._ignore_blank = QCheckBox("Ignore blank", self)
        self._ignore_blank.setChecked(True)
        form.addRow("", self._ignore_blank)

        self._err_style = QComboBox(self)
        self._err_style.addItem("Stop", "stop")
        self._err_style.addItem("Warning", "warning")
        self._err_style.addItem("Information", "information")
        form.addRow("Error Style:", self._err_style)

        self._err_msg = QLineEdit(self)
        self._err_msg.setPlaceholderText("Optional custom error message")
        form.addRow("Error Message:", self._err_msg)

        lay.addLayout(form)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def build_rule(self) -> ValidationRule:
        kind = cast(ValidationKind, self._kind_combo.currentData() or "any")
        items = (
            tuple(p.strip() for p in self._val1.text().split(",") if p.strip())
            if kind == "list"
            else ()
        )
        return ValidationRule(
            kind=kind,
            operator=cast(ValidationOperator, self._op_combo.currentData() or "between"),
            value1=self._val1.text().strip(),
            value2=self._val2.text().strip(),
            list_items=items,
            ignore_blank=self._ignore_blank.isChecked(),
            error_style=cast(ErrorStyle, self._err_style.currentData() or "stop"),
            error_message=self._err_msg.text().strip()
            or "The entered value violates this cell's validation rule.",
        )


class PivotTableDialog(QDialog):
    """Interactive PivotTable builder selecting Row, optional Column, Value, and Aggregation."""

    def __init__(self, headers: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Create PivotTable")
        self.setMinimumWidth(380)
        self._headers = headers or ["Column A", "Column B"]

        lay = QVBoxLayout(self)
        form = QFormLayout()

        self._row_combo = QComboBox(self)
        self._col_combo = QComboBox(self)
        self._col_combo.addItem("(None)", "")
        self._val_combo = QComboBox(self)
        for h in self._headers:
            self._row_combo.addItem(h, h)
            self._col_combo.addItem(h, h)
            self._val_combo.addItem(h, h)
        if len(self._headers) > 1:
            self._val_combo.setCurrentIndex(len(self._headers) - 1)

        self._agg_combo = QComboBox(self)
        for key, label in (
            ("sum", "Sum"),
            ("count", "Count"),
            ("average", "Average"),
            ("min", "Min"),
            ("max", "Max"),
            ("stdev", "StdDev"),
            ("product", "Product"),
        ):
            self._agg_combo.addItem(label, key)

        form.addRow("Rows:", self._row_combo)
        form.addRow("Columns:", self._col_combo)
        form.addRow("Values:", self._val_combo)
        form.addRow("Summarize By:", self._agg_combo)
        lay.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def build_spec(self) -> PivotSpec:
        row_f = str(self._row_combo.currentData() or self._headers[0])
        col_f = str(self._col_combo.currentData() or "")
        val_f = str(self._val_combo.currentData() or self._headers[-1])
        agg = cast(
            Literal["sum", "count", "average", "min", "max", "stdev", "product"],
            self._agg_combo.currentData() or "sum",
        )
        return PivotSpec(
            row_fields=(row_f,),
            col_fields=(col_f,) if col_f else (),
            value_field=val_f,
            agg=agg,
        )
