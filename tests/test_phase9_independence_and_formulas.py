"""Regression tests for standalone SolidSheets (zero 3rd-party IO/chart deps) and formulas."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from solidsheets.core.document import Document
from solidsheets.core.formula.evaluator import FormulaEngine
from solidsheets.core.sheet import Sheet
from solidsheets.io.dispatch import read_document, write_document


def test_zero_legacy_third_party_modules_loaded() -> None:
    """SolidSheets runs standalone on unified-libs + PySide6-Essentials only."""
    for banned in ("openpyxl", "et_xmlfile", "xlrd", "pyqtgraph", "numpy"):
        assert banned not in sys.modules, f"{banned} should not be imported"


def test_ods_and_xlsx_dispatch_roundtrip(tmp_path: Path) -> None:
    sheet = Sheet("Report")
    sheet.load_rows(
        [
            ["Region", "Units", "Price", "Revenue"],
            ["North", "10", "25.5", "=B2*C2"],
            ["South", "20", "15", "=B3*C3"],
            ["Total", "=SUM(B2:B3)", "", "=SUM(D2:D3)"],
        ],
        clear=True,
    )
    doc = Document([sheet])
    FormulaEngine.for_document(doc).recalculate_document()

    for ext in (".xlsx", ".ods"):
        out = tmp_path / f"roundtrip{ext}"
        write_document(str(out), doc)
        loaded = read_document(str(out))
        FormulaEngine.for_document(loaded).recalculate_document()
        s = loaded.active_sheet
        assert s.name == "Report"
        assert s.value_at(1, 3) == pytest.approx(255.0)
        assert s.value_at(2, 3) == pytest.approx(300.0)
        assert s.value_at(3, 3) == pytest.approx(555.0)


def test_extended_formula_library() -> None:
    sheet = Sheet("Calc")
    sheet.load_rows(
        [
            ["Item", "Cat", "Qty", "Price"],
            ["A", "Fruit", "10", "2.5"],
            ["B", "Veg", "5", "4.0"],
            ["C", "Fruit", "8", "3.0"],
        ],
        clear=True,
    )
    doc = Document([sheet])
    eng = FormulaEngine.for_document(doc)

    assert eng.evaluate_expression('=SUMIF(B2:B4,"Fruit",C2:C4)') == pytest.approx(18.0)
    assert eng.evaluate_expression('=COUNTIF(B2:B4,"Fruit")') == 2
    assert eng.evaluate_expression('=AVERAGEIF(B2:B4,"Fruit",C2:C4)') == pytest.approx(9.0)
    assert eng.evaluate_expression('=INDEX(D2:D4,MATCH("B",A2:A4,0))') == pytest.approx(4.0)
    assert eng.evaluate_expression('=XLOOKUP("C",A2:A4,D2:D4,"None")') == pytest.approx(3.0)
    assert eng.evaluate_expression('=XLOOKUP("Z",A2:A4,D2:D4,"Missing")') == "Missing"
    assert eng.evaluate_expression("=SUMPRODUCT(C2:C4,D2:D4)") == pytest.approx(69.0)
    assert eng.evaluate_expression('=TEXT(1234.5,"$#,##0.00")') == "$1,234.50"
    assert eng.evaluate_expression('=TEXTJOIN("-",TRUE,"Q1","","2026")') == "Q1-2026"
    assert eng.evaluate_expression('=MID("SolidSheets",6,6)') == "Sheets"
    assert eng.evaluate_expression('=SUBSTITUTE("a-b-c","-","/")') == "a/b/c"
    assert eng.evaluate_expression("=YEAR(DATE(2026,12,28))") == 2026
    assert eng.evaluate_expression("=MONTH(EDATE(DATE(2026,1,15),3))") == 4
    assert eng.evaluate_expression("=DAY(EOMONTH(DATE(2026,2,1),0))") == 28
    assert eng.evaluate_expression("=ROUNDUP(3.141,2)") == pytest.approx(3.15)
    assert eng.evaluate_expression("=ROUNDDOWN(3.149,2)") == pytest.approx(3.14)
    assert eng.evaluate_expression("=PMT(0.05/12,12,1200)") == pytest.approx(-102.7289779, rel=1e-5)
    assert eng.evaluate_expression('=IFS(1>2,"no",2>1,"yes")') == "yes"
    assert eng.evaluate_expression('=SWITCH("B","A",1,"B",2,99)') == 2
    assert eng.evaluate_expression('=IFNA(XLOOKUP("Z",A2:A4,D2:D4),"Fallback")') == "Fallback"

    # Multi-criteria aggregates, order stats, bivariate, financial, and date functions
    assert eng.evaluate_expression('=SUMIFS(C2:C4,B2:B4,"Fruit",D2:D4,">2.6")') == pytest.approx(8.0)
    assert eng.evaluate_expression('=COUNTIFS(B2:B4,"Fruit",C2:C4,">=8")') == 2
    assert eng.evaluate_expression('=AVERAGEIFS(D2:D4,B2:B4,"Fruit")') == pytest.approx(2.75)
    assert eng.evaluate_expression('=MAXIFS(C2:C4,B2:B4,"Fruit")') == pytest.approx(10.0)
    assert eng.evaluate_expression('=MINIFS(C2:C4,B2:B4,"Fruit")') == pytest.approx(8.0)
    assert eng.evaluate_expression("=PERCENTILE(C2:C4,0.5)") == pytest.approx(8.0)
    assert eng.evaluate_expression("=QUARTILE(C2:C4,3)") == pytest.approx(9.0)
    assert eng.evaluate_expression("=LARGE(C2:C4,2)") == pytest.approx(8.0)
    assert eng.evaluate_expression("=SMALL(C2:C4,1)") == pytest.approx(5.0)
    assert eng.evaluate_expression("=RANK(8,C2:C4)") == 2
    assert eng.evaluate_expression("=CORREL(C2:C4,D2:D4)") == pytest.approx(-0.997176465, rel=1e-5)
    assert eng.evaluate_expression("=FORECAST(10,D2:D4,C2:C4)") == pytest.approx(2.460526316, rel=1e-5)
    assert eng.evaluate_expression('=HLOOKUP("Qty",A1:D4,2,FALSE)') == pytest.approx(10.0)
    assert eng.evaluate_expression("=IRR(-1000,300,420,680)") == pytest.approx(0.1634056, rel=1e-4)
    assert eng.evaluate_expression("=NPER(0.05/12,-102.7289779,1200)") == pytest.approx(12.0, rel=1e-4)
    assert eng.evaluate_expression("=EFFECT(0.12,12)") == pytest.approx(0.12682503, rel=1e-5)
    assert eng.evaluate_expression('=DATEDIF(DATE(2024,1,1),DATE(2026,1,1),"Y")') == 2
    assert eng.evaluate_expression("=NETWORKDAYS(DATE(2026,12,21),DATE(2026,12,25))") == 5
    assert eng.evaluate_expression("=NORM.S.DIST(0,TRUE)") == pytest.approx(0.5)
    assert eng.evaluate_expression("=MROUND(10,3)") == pytest.approx(9.0)
    assert eng.evaluate_expression("=COMBIN(5,2)") == 10
    assert eng.evaluate_expression('=CHOOSE(2,"Alpha","Beta","Gamma")') == "Beta"


def test_pivot_table_grouping_and_sheet_materialization() -> None:
    from solidsheets.core.pivot import PivotSpec, build_pivot_table, pivot_to_sheet
    from solidsheets.core.selection import Rect

    sh = Sheet("Sales")
    sh.load_rows(
        [
            ["Region", "Quarter", "Revenue"],
            ["North", "Q1", "100"],
            ["North", "Q2", "150"],
            ["South", "Q1", "200"],
            ["South", "Q2", "50"],
        ],
        clear=True,
    )
    res = build_pivot_table(
        sh,
        Rect(0, 0, 4, 2),
        PivotSpec(row_fields=("Region",), col_fields=("Quarter",), value_field="Revenue", agg="sum"),
    )
    assert res.headers == ("Region", "Q1", "Q2", "Grand Total")
    assert res.rows[0] == ("North", 100.0, 150.0, 250.0)
    assert res.rows[1] == ("South", 200.0, 50.0, 250.0)
    assert res.rows[2] == ("Grand Total", 300.0, 200.0, 500.0)

    out_sh = pivot_to_sheet(res, name="SummaryPivot")
    assert out_sh.name == "SummaryPivot"
    assert out_sh.frozen_rows == 1
    assert out_sh.raw_at(3, 3) == "500"


def test_extended_qpainter_charts_and_cell_visuals(qapp, tmp_path: Path) -> None:
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QImage, QPainter

    from solidsheets.charts import build_chart, export_chart_png, export_chart_svg
    from solidsheets.ui.cell_visuals import (
        ColorScaleRule,
        DataBarRule,
        IconSetRule,
        SparklineSpec,
        paint_color_scale,
        paint_data_bar,
        paint_icon_set,
        paint_sparkline,
    )

    del qapp
    for kind in ("area", "doughnut", "stacked_bar", "radar"):
        res = build_chart(
            kind,  # type: ignore[arg-type]
            [10.0, 25.0, 18.0, 32.0],
            labels=["Q1", "Q2", "Q3", "Q4"],
            series_list=[("S1", [10.0, 25.0, 18.0, 32.0]), ("S2", [8.0, 12.0, 22.0, 16.0])],
        )
        png = tmp_path / f"{kind}.png"
        svg = tmp_path / f"{kind}.svg"
        export_chart_png(res, str(png), width=400)
        export_chart_svg(res, str(svg))
        assert png.stat().st_size > 500
        assert svg.stat().st_size > 300

    img = QImage(200, 120, QImage.Format.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    try:
        paint_data_bar(p, QRectF(0, 0, 100, 24), 75.0, DataBarRule(0.0, 100.0))
        paint_color_scale(p, QRectF(0, 24, 100, 24), 50.0, ColorScaleRule(0.0, 100.0))
        paint_icon_set(p, QRectF(0, 48, 100, 24), 90.0, IconSetRule(33.0, 66.0, style="arrows"))
        paint_icon_set(p, QRectF(100, 48, 100, 24), 10.0, IconSetRule(33.0, 66.0, style="traffic"))
        paint_sparkline(p, QRectF(0, 72, 100, 24), SparklineSpec((1.0, 4.0, 2.0, 6.0), "line"))
        paint_sparkline(p, QRectF(100, 72, 100, 24), SparklineSpec((1.0, -2.0, 3.0), "column"))
        paint_sparkline(p, QRectF(0, 96, 100, 24), SparklineSpec((1.0, -1.0, 2.0), "winloss"))
    finally:
        p.end()
    assert not img.isNull()


def test_embedded_chart_roundtrip_backsync_payload(qapp) -> None:
    import base64

    from unified_libs.ooxml.chart_writer import (
        build_embedded_chart_xlsx,
        parse_embedded_chart_xlsx,
    )
    from unified_libs.ooxml.charts import ChartSeries, ChartSpec

    from solidsheets.core.cell import cell_from_raw
    from solidsheets.core.commands import SetCells
    from solidsheets.ui.main_window import MainWindow

    del qapp
    win = MainWindow()
    try:
        spec = ChartSpec(
            kind="col",
            title="LiveRev",
            categories=("Q1", "Q2"),
            series=(ChartSeries(name="Sales", values=(10.0, 20.0)),),
        )
        win.session.on_embedded_chart_requested(
            {
                "block_id": "chart_99",
                "title": "LiveRev",
                "xlsx_bytes": build_embedded_chart_xlsx(spec),
            }
        )
        # Edit cell B2 from 10 -> 42 and serialize back to SolidWriting payload.
        win.document.apply(SetCells(win.document.active_index, [(1, 1, cell_from_raw("42"))]))
        msg = win.session.build_embedded_chart_update_payload()
        assert msg is not None
        assert msg["action"] == "apply_embedded_chart_update"
        assert msg["payload"]["block_id"] == "chart_99"
        parsed = parse_embedded_chart_xlsx(base64.b64decode(msg["payload"]["xlsx_base64"]))
        assert parsed is not None
        assert parsed[0] == ("Q1", "Q2")
        assert parsed[1][0][1] == (42.0, 20.0)
    finally:
        win.document.dirty = False
        win.close()


def test_dynamic_arrays_filter_sort_unique_sequence_and_spill() -> None:
    from solidsheets.core.formula.arrays import spill_array_into_sheet

    sh = Sheet("Dyn")
    sh.load_rows(
        [
            ["Dept", "Score"],
            ["Eng", "30"],
            ["Sales", "10"],
            ["Eng", "20"],
            ["Ops", "40"],
        ],
        clear=True,
    )
    doc = Document([sh])
    eng = FormulaEngine.for_document(doc)

    uniq = eng.evaluate_dynamic_array("=UNIQUE(A2:A5)")
    assert uniq.rows == (("Eng",), ("Sales",), ("Ops",))

    srtd = eng.evaluate_dynamic_array("=SORT(A2:B5,2,-1)")
    assert srtd.rows[0] == ("Ops", 40)
    assert srtd.rows[-1] == ("Sales", 10)

    flt = eng.evaluate_dynamic_array('=FILTER(A2:B5,A2:A5="Eng")')
    assert flt.rows == (("Eng", 30), ("Eng", 20))

    seq = eng.evaluate_dynamic_array("=SEQUENCE(2,3,10,5)")
    assert seq.rows == ((10, 15, 20), (25, 30, 35))

    # Spill into empty area succeeds; collision returns #SPILL!
    assert spill_array_into_sheet(sh, 0, 4, seq) is None
    assert sh.value_at(0, 4) == 10
    assert sh.value_at(1, 6) == 35
    assert spill_array_into_sheet(sh, 0, 3, seq) == "#SPILL!"


def test_cell_delegate_renders_visual_rules_and_sparkline(qapp) -> None:
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtWidgets import QStyleOptionViewItem

    from solidsheets.model.sheet_model import VISUAL_ROLE, SheetModel
    from solidsheets.ui.cell_delegate import CellDelegate
    from solidsheets.ui.cell_visuals import SparklineSpec

    sh = Sheet("Vis")
    sh.load_rows([["Val"], ["10"], ["50"], ["90"]], clear=True)
    model = SheetModel(Document([sh]))
    assert model.apply_visual_rule_to_range(1, 0, 3, 0, "data_bar") == 3
    model.set_cell_visual(0, 1, SparklineSpec(values=(1.0, 4.0, 2.0, 5.0), kind="line"))
    assert model.data(model.index(2, 0), VISUAL_ROLE) is not None
    assert model.data(model.index(0, 1), VISUAL_ROLE) is not None

    delegate = CellDelegate()
    img = QImage(200, 60, QImage.Format.Format_ARGB32)
    img.fill(0xFFFFFFFF)
    painter = QPainter(img)
    try:
        opt = QStyleOptionViewItem()
        opt.rect = QRect(0, 0, 100, 30)
        delegate.paint(painter, opt, model.index(2, 0))
        opt.rect = QRect(100, 0, 100, 30)
        delegate.paint(painter, opt, model.index(0, 1))
    finally:
        painter.end()
    assert not img.isNull()


def test_session_insert_pivot_table_and_cf_visuals(qapp) -> None:
    from solidsheets.ui.main_window import MainWindow

    win = MainWindow()
    try:
        sh = win.document.active_sheet
        sh.load_rows(
            [
                ["Region", "Sales"],
                ["North", "100"],
                ["South", "250"],
                ["North", "150"],
            ],
            clear=True,
        )
        win.sheet_model.apply_visual_rule_to_range(1, 1, 3, 1, "color_scale")
        pivot_sh = win.session.insert_pivot_table_from_selection(row_field=0, value_field=1, agg="sum")
        assert pivot_sh is not None
        assert len(win.document.sheets) == 2
        assert win.document.active_sheet.name.startswith("Pivot")
    finally:
        win.document.dirty = False
        win.close()


def test_solidsheets_pro_dialogs_sort_validation_pivot_zoom_and_system_theme(qapp) -> None:
    from solidsheets.core.validation import ValidationRule, validate_cell_raw
    from solidsheets.ui.cond_format_dialog import ConditionalFormatDialog, SparklineDialog
    from solidsheets.ui.main_window import MainWindow
    from solidsheets.ui.pivot_pane import DataValidationDialog, PivotTableDialog
    from solidsheets.ui.sort_dialog import CustomSortDialog, SortLevel, apply_multi_sort
    from solidsheets.ui.theme import DARK, LIGHT, resolve_theme_tokens

    # Multi-level custom sort
    sh = Sheet("SortMe")
    sh.load_rows(
        [
            ["Dept", "Score"],
            ["Sales", "10"],
            ["Eng", "30"],
            ["Eng", "10"],
            ["Sales", "25"],
        ],
        clear=True,
    )
    assert apply_multi_sort(sh, [SortLevel(0, True), SortLevel(1, False)], has_header=True) == 4
    assert sh.value_at(1, 0) == "Eng" and sh.value_at(1, 1) == 30
    assert sh.value_at(2, 0) == "Eng" and sh.value_at(2, 1) == 10
    assert sh.value_at(3, 0) == "Sales" and sh.value_at(3, 1) == 25

    # Data validation evaluator
    whole_rule = ValidationRule(kind="whole", operator="between", value1="1", value2="100")
    assert validate_cell_raw(whole_rule, "42")[0] is True
    assert validate_cell_raw(whole_rule, "42.5")[0] is False
    assert validate_cell_raw(whole_rule, "150")[0] is False
    list_rule = ValidationRule(kind="list", list_items=("Low", "Med", "High"))
    assert validate_cell_raw(list_rule, "Med")[0] is True
    assert validate_cell_raw(list_rule, "Other")[0] is False

    # Dialog instantiation & outputs
    assert ConditionalFormatDialog().selected_kind() == "data_bar"
    assert SparklineDialog().spec_inputs()[0] == "line"
    assert CustomSortDialog(["Dept", "Score"]).has_header() is True
    assert DataValidationDialog().build_rule().kind == "any"
    assert PivotTableDialog(["Dept", "Score"]).build_spec().row_fields == ("Dept",)

    # System theme resolver & 10%..400% zoom range
    assert resolve_theme_tokens("system") in (LIGHT, DARK)
    win = MainWindow()
    try:
        win.session.set_zoom_percent(25)
        assert win.session._zoom_pct == 25
        win.session.set_zoom_percent(350)
        assert win.session._zoom_pct == 350
        for aid in ("insert.pivot_table", "insert.sparkline", "fmt.cond_format", "data.custom_sort", "data.validation"):
            assert win.registry.get(aid) is not None
    finally:
        win.document.dirty = False
        win.close()
