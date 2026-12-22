"""Tests for core descriptive statistics, frequency tables, correlations, and StatsDialog."""

from __future__ import annotations

import pytest

from solidsheets.core.selection import Rect
from solidsheets.core.sheet import Sheet
from solidsheets.core.stats import correlation_matrix, describe_selection, frequency_table
from solidsheets.locales import load_locale
from solidsheets.ui.stats_dialog import StatsDialog


def test_describe_frequency_and_correlation() -> None:
    sheet = Sheet("Metrics")
    sheet.load_rows(
        [
            ["Group", "Score", "Inverse"],
            ["A", "10", "100"],
            ["B", "20", "80"],
            ["A", "30", "60"],
            ["B", "40", "40"],
        ],
        clear=True,
    )
    rect = Rect(0, 0, 4, 2)
    stats = describe_selection(sheet, rect)
    assert [s.name for s in stats] == ["Score", "Inverse"]
    score = stats[0]
    assert score.count == 4
    assert score.mean == pytest.approx(25.0)
    assert score.median == pytest.approx(25.0)
    assert score.minimum == 10.0
    assert score.maximum == 40.0
    assert score.iqr > 0

    freq = frequency_table(sheet, rect, 0)
    assert len(freq) == 2
    assert freq[0][1] == 2 and freq[0][2] == pytest.approx(50.0)
    assert freq[-1][3] == pytest.approx(100.0)

    names, mat = correlation_matrix(sheet, rect)
    assert names == ["Score", "Inverse"]
    assert mat[0][0] == pytest.approx(1.0)
    assert mat[0][1] == pytest.approx(-1.0)


def test_stats_dialog_insert_to_sheet(qtbot) -> None:
    sheet = Sheet("Data")
    sheet.load_rows([["X", "Y"], ["1", "2"], ["2", "4"], ["3", "6"]], clear=True)
    inserted: list[tuple[str, list[list[str]]]] = []
    t = load_locale("en").get
    dlg = StatsDialog(
        sheet,
        Rect(0, 0, 3, 1),
        "auto",
        lambda k: t(k, k),
        lambda name, rows: inserted.append((name, rows)),
    )
    qtbot.addWidget(dlg)
    assert dlg.desc_table.rowCount() == 2
    assert dlg.corr_table.rowCount() == 2
    dlg._insert_to_sheet()
    assert len(inserted) == 1
    assert len(inserted[0][1]) == 3  # header + 2 stat rows
