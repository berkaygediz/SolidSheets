"""Interactive Descriptive Statistics, Frequencies, and Correlation Matrix dialog."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from solidsheets.core.selection import Rect, col_to_letters
from solidsheets.core.sheet import Sheet
from solidsheets.core.stats import correlation_matrix, describe_selection, frequency_table


class StatsDialog(QDialog):
    """Tabbed statistical summary dialog for the selected range or used grid."""

    def __init__(
        self,
        sheet: Sheet,
        rect: Rect,
        decimal_mode: str,
        translator: Callable[[str], str],
        on_insert_sheet: Callable[[str, list[list[str]]], None],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._sheet = sheet
        self._rect = rect.normalized()
        self._decimal_mode = decimal_mode
        self._t = translator
        self._on_insert = on_insert_sheet

        self.setWindowTitle(translator("stats_dialog_title"))
        self.setMinimumSize(340, 380)
        self.resize(740, 480)

        root = QVBoxLayout(self)
        self.tabs = QTabWidget(self)
        root.addWidget(self.tabs, 1)

        self._summary_rows: list[list[str]] = []
        self._build_descriptive_tab()
        self._build_frequency_tab()
        self._build_correlation_tab()

        btn_row = QHBoxLayout()
        self.copy_btn = QPushButton(translator("stats_copy_tsv"), self)
        self.copy_btn.clicked.connect(self._copy_tsv)
        self.insert_btn = QPushButton(translator("stats_insert_sheet"), self)
        self.insert_btn.clicked.connect(self._insert_to_sheet)
        close_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        close_box.rejected.connect(self.reject)
        close_box.accepted.connect(self.accept)
        btn_row.addWidget(self.copy_btn)
        btn_row.addWidget(self.insert_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(close_box)
        root.addLayout(btn_row)

    def _fill_table(self, table: QTableWidget, headers: list[str], rows: list[list[str]]) -> None:
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setRowCount(len(rows))
        for r_idx, row in enumerate(rows):
            for c_idx, val in enumerate(row):
                table.setItem(r_idx, c_idx, QTableWidgetItem(val))
        table.resizeColumnsToContents()

    def _build_descriptive_tab(self) -> None:
        t = self._t
        page = QWidget(self)
        lay = QVBoxLayout(page)
        stats = describe_selection(self._sheet, self._rect, self._decimal_mode)
        headers = [
            t("stats_col_name"),
            t("stats_count"),
            t("stats_missing"),
            t("stats_mean"),
            t("stats_median"),
            t("stats_std"),
            t("stats_min"),
            t("stats_q1"),
            t("stats_q3"),
            t("stats_max"),
            t("stats_iqr"),
            t("stats_skew"),
        ]
        rows: list[list[str]] = []
        for s in stats:
            rows.append([
                s.name,
                str(s.count),
                str(s.missing),
                f"{s.mean:.4g}",
                f"{s.median:.4g}",
                f"{s.std:.4g}",
                f"{s.minimum:g}",
                f"{s.q1:.4g}",
                f"{s.q3:.4g}",
                f"{s.maximum:g}",
                f"{s.iqr:.4g}",
                "" if s.skewness is None else f"{s.skewness:.3f}",
            ])
        self._summary_rows = [headers, *rows]
        self.desc_table = QTableWidget(page)
        self._fill_table(self.desc_table, headers, rows)
        if not rows:
            lay.addWidget(QLabel(t("stats_no_numeric"), page))
        lay.addWidget(self.desc_table, 1)
        self.tabs.addTab(page, t("stats_tab_descriptive"))

    def _build_frequency_tab(self) -> None:
        t = self._t
        page = QWidget(self)
        lay = QVBoxLayout(page)
        top = QHBoxLayout()
        top.addWidget(QLabel(t("stats_col_name") + ":", page))
        self.freq_col_combo = QComboBox(page)
        for c in range(self._rect.left, self._rect.right + 1):
            hdr = self._sheet.display_at(self._rect.top, c).strip() or f"Col {col_to_letters(c)}"
            self.freq_col_combo.addItem(hdr, c)
        top.addWidget(self.freq_col_combo, 1)
        lay.addLayout(top)
        self.freq_table = QTableWidget(page)
        lay.addWidget(self.freq_table, 1)
        self.freq_col_combo.currentIndexChanged.connect(self._refresh_freq)
        self._refresh_freq()
        self.tabs.addTab(page, t("stats_tab_frequency"))

    def _refresh_freq(self) -> None:
        t = self._t
        col_data = self.freq_col_combo.currentData()
        if col_data is None:
            return
        rows_data = frequency_table(self._sheet, self._rect, int(col_data))
        rows = [[val, str(cnt), f"{pct:.1f}%", f"{cum:.1f}%"] for val, cnt, pct, cum in rows_data]
        self._fill_table(
            self.freq_table,
            [t("stats_value"), t("stats_count"), t("stats_pct"), t("stats_cum_pct")],
            rows,
        )

    def _build_correlation_tab(self) -> None:
        t = self._t
        page = QWidget(self)
        lay = QVBoxLayout(page)
        names, matrix = correlation_matrix(self._sheet, self._rect, self._decimal_mode)
        self.corr_table = QTableWidget(page)
        headers = [t("stats_col_name"), *names]
        rows: list[list[str]] = []
        for idx, name in enumerate(names):
            cells = ["" if v is None else f"{v:.3f}" for v in matrix[idx]]
            rows.append([name, *cells])
        self._fill_table(self.corr_table, headers, rows)
        lay.addWidget(self.corr_table, 1)
        self.tabs.addTab(page, t("stats_tab_correlation"))

    def _copy_tsv(self) -> None:
        if not self._summary_rows:
            return
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText("\n".join("\t".join(r) for r in self._summary_rows))

    def _insert_to_sheet(self) -> None:
        if len(self._summary_rows) <= 1:
            return
        self._on_insert(self._t("stats_sheet_name"), self._summary_rows)
        self.accept()
