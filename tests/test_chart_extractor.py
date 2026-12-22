"""Tests for smart multi-series chart extraction, category aggregation, and decimation."""

from __future__ import annotations

from solidsheets.charts.engine import build_chart
from solidsheets.charts.extractor import extract_chart_data, parse_chart_number
from solidsheets.core.cell import cell_from_raw
from solidsheets.core.selection import Rect
from solidsheets.core.sheet import Sheet


def test_extract_chart_data_skips_blank_col_and_detects_headers() -> None:
    sheet = Sheet("Sales")
    # Leave column A empty, put header row on row 4 (index 4), category labels in col B, series in C & D
    rows = [
        (4, ["", "Region", "Q1 Revenue", "Q2 Revenue"]),
        (5, ["", "North", "$1,200", "$1,500"]),
        (6, ["", "South", "$800", "$950"]),
        (7, ["", "North", "$300", "$500"]),
    ]
    for r, vals in rows:
        for c, raw in enumerate(vals):
            if raw:
                sheet.set(r, c, cell_from_raw(raw))

    extracted = extract_chart_data(sheet, Rect(4, 0, 7, 3))
    assert extracted.labels == ["North", "South", "North"]
    assert [name for name, _ in extracted.series] == ["Q1 Revenue", "Q2 Revenue"]
    assert extracted.series[0][1] == [1200.0, 800.0, 300.0]
    assert extracted.series[1][1] == [1500.0, 950.0, 500.0]
    # Repeated category "North" is summed for bar/pie aggregation
    assert extracted.aggregated == [("North", 1500.0), ("South", 800.0)]

    chart = build_chart(
        "bar",
        extracted.series[0][1],
        x_label=extracted.x_label,
        y_label=extracted.y_label,
        labels=extracted.labels,
        series_list=extracted.series,
    )
    assert "2 series" in chart.summary


def test_extract_chart_data_aligned_xy_pairs_without_row_shift() -> None:
    sheet = Sheet("XY")
    # Missing B2 should drop row 2 from both X and Y rather than shifting Y values up
    data = [
        ["X", "Y"],
        ["1", "10"],
        ["2", "bad"],
        ["3", "30"],
        ["4", "40"],
    ]
    sheet.load_rows(data, clear=True)
    extracted = extract_chart_data(sheet, Rect(0, 0, 4, 1))
    assert extracted.pairs == [(1.0, 10.0), (3.0, 30.0), (4.0, 40.0)]

    reg = build_chart("regression", [10.0, 30.0, 40.0], pairs=extracted.pairs)
    assert "R2" in reg.summary
    assert "slope" in reg.extra


def test_extract_chart_data_single_column_regression_pairs_index() -> None:
    sheet = Sheet("Single")
    sheet.load_rows([["Metric"], ["10"], ["20"], ["30"]], clear=True)
    extracted = extract_chart_data(sheet, Rect(0, 0, 3, 0))
    assert extracted.series == [("Metric", [10.0, 20.0, 30.0])]
    assert extracted.pairs == [(1.0, 10.0), (2.0, 20.0), (3.0, 30.0)]


def test_parse_chart_number_comma_decimal_and_decimation() -> None:
    sheet = Sheet("LocaleNum")
    sheet.set(0, 0, cell_from_raw("1.234,50"))
    sheet.set(0, 1, cell_from_raw("12,5%"))
    assert parse_chart_number(sheet, 0, 0, "comma") == 1234.5
    assert parse_chart_number(sheet, 0, 1, "comma") == 0.125

    large = [float(i % 100) for i in range(6500)]
    chart = build_chart("line", large)
    assert "6500 points" in chart.summary
