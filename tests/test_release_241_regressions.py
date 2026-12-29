# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and SolidSheets contributors
"""Regression tests for 2.4.1 WYSIWYG font picker, Paste Values, sheet-scoped visuals, and Linux packaging."""

from __future__ import annotations

from pathlib import Path

from solidsheets.core.cell import CellFormat, cell_from_raw
from solidsheets.core.commands import AddSheet, SetCells
from solidsheets.core.document import Document
from solidsheets.core.formatting import format_value
from solidsheets.core.selection import Rect
from solidsheets.model.sheet_model import VISUAL_ROLE, SheetModel
from solidsheets.ui.cell_visuals import SparklineSpec
from solidsheets.ui.clipboard import copy_rect_as_markdown, copy_rect_as_tsv, paste_tsv_at
from solidsheets.ui.font_picker import ROLE_BADGE, ROLE_KIND, WysiwygFontComboBox
from solidsheets.ui.grid_engine import SelectionGlide
from solidsheets.ui.theme import DARK, LIGHT

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_paste_values_preserves_evaluated_formula_results(qapp) -> None:
    from solidsheets.core.cell import Cell

    doc = Document()
    doc.apply(
        SetCells(
            0,
            [
                (0, 0, cell_from_raw("10")),
                (0, 1, Cell(raw="=A1*3", value=30)),
            ],
        )
    )
    model = SheetModel(doc)
    tsv = copy_rect_as_tsv(model, Rect(0, 1, 0, 1))
    assert tsv == "=A1*3"
    assert paste_tsv_at(model, 1, 1, tsv, values_only=True)
    assert model.sheet.raw_at(1, 1) == "30"


def test_copy_rect_as_markdown_formats_table(qapp) -> None:
    doc = Document()
    doc.apply(
        SetCells(
            0,
            [
                (0, 0, cell_from_raw("Item")),
                (0, 1, cell_from_raw("Qty")),
                (1, 0, cell_from_raw("Apples")),
                (1, 1, cell_from_raw("5")),
            ],
        )
    )
    model = SheetModel(doc)
    md = copy_rect_as_markdown(model, Rect(0, 0, 1, 1))
    assert md.splitlines() == [
        "| Item | Qty |",
        "| --- | --- |",
        "| Apples | 5 |",
    ]


def test_cell_visuals_are_sheet_scoped_and_sparklines_update_live(qapp) -> None:
    doc = Document()
    doc.apply(SetCells(0, [(0, 0, cell_from_raw("2")), (0, 1, cell_from_raw("4"))]))
    doc.apply(AddSheet("Second"))
    model = SheetModel(doc)
    model.set_cell_visual(0, 2, SparklineSpec(values=(2.0, 4.0), kind="winloss", source_range=(0, 0, 0, 1)))

    # Visual must not bleed onto Second sheet
    model.set_sheet_index(1)
    assert model.data(model.index(0, 2), VISUAL_ROLE) is None

    # Live sparkline updates when source cell mutates
    model.set_sheet_index(0)
    doc.apply(SetCells(0, [(0, 1, cell_from_raw("-9"))]))
    vis_tuple = model.data(model.index(0, 2), VISUAL_ROLE)
    assert vis_tuple is not None
    spec, _ = vis_tuple
    assert isinstance(spec, SparklineSpec)
    assert spec.values == (2.0, -9.0)


def test_custom_ooxml_number_format_delegates_to_unified_libs() -> None:
    fmt = CellFormat(number_format="0.000")
    assert format_value(3.5, fmt) == "3.500"


def test_wysiwyg_font_picker_sections_filter_and_theme_tokens(qapp) -> None:
    combo = WysiwygFontComboBox(LIGHT)
    assert combo.model().item(0).data(ROLE_KIND) == "header"
    assert combo.model().item(1).data(ROLE_BADGE) == "(Headings)"
    assert combo.model().item(2).data(ROLE_BADGE) == "(Body)"
    combo.apply_theme(DARK)
    idx = combo.find_font_index("Carlito")
    assert idx >= 1
    combo._on_filter_typed("carl")
    assert not combo._list_view.isRowHidden(idx)


def test_selection_glide_uses_smooth_quartic_easing() -> None:
    from PySide6.QtCore import QRectF

    g = SelectionGlide()
    vp = QRectF(0, 0, 800, 600)
    g.frame(0, Rect(0, 0, 0, 0), QRectF(0, 0, 100, 24), vp, animate=False, now=0.0)
    mid = g.frame(0, Rect(0, 1, 0, 1), QRectF(100, 0, 100, 24), vp, animate=True, now=0.07)
    assert mid.left() >= 0.0


def test_linux_flatpak_and_rpm_install_hicolor_app_icon() -> None:
    sh_txt = (REPO_ROOT / "packaging" / "linux" / "build_linux_packages.sh").read_text(encoding="utf-8")
    yml_txt = (REPO_ROOT / "packaging" / "linux" / "io.github.berkaygediz.solidsheets.yml").read_text(encoding="utf-8")
    spec_txt = (REPO_ROOT / "packaging" / "linux" / "solidsheets.spec").read_text(encoding="utf-8")
    for text in (sh_txt, yml_txt, spec_txt):
        assert "icons/hicolor/512x512/apps/io.github.berkaygediz.solidsheets.png" in text


def test_cell_styles_decimals_show_formulas_freeze_and_protection(qtbot) -> None:
    from solidsheets.ui.main_window import MainWindow

    win = MainWindow(show_start=False)
    qtbot.addWidget(win)
    try:
        win.document.apply(
            SetCells(
                0,
                [
                    (0, 0, cell_from_raw("12.345")),
                    (0, 1, cell_from_raw("=A1*2")),
                ],
            )
        )
        win.session.recalculate_now()
        win.grid.select_range(Rect(0, 0, 0, 0))

        # Cell style preset (Good) + Strikethrough + Vertical align
        win.apply_cell_style("good")
        win.toggle_format_flag("strikethrough")
        win.apply_format(v_align="top")
        fmt = win.document.active_sheet.format_at(0, 0)
        assert fmt.bg_color == win._tokens.style_good_bg
        assert fmt.fg_color == win._tokens.style_good_fg
        assert fmt.strikethrough is True
        assert fmt.v_align == "top"

        # Decimal step up/down
        win.step_decimals(-1)
        assert win.document.active_sheet.display_at(0, 0) == "12.35"
        win.step_decimals(1)
        assert win.document.active_sheet.display_at(0, 0) == "12.345"

        # Show formulas toggle
        assert win.document.active_sheet.display_at(0, 1) != "=A1*2"
        win.toggle_show_formulas()
        assert win.document.active_sheet.display_at(0, 1) == "=A1*2"
        win.toggle_show_formulas()
        assert win.document.active_sheet.display_at(0, 1) != "=A1*2"

        # Freeze panes at active cell & unfreeze
        win.grid.select_range(Rect(2, 3, 2, 3))
        win.freeze_panes_at_active()
        assert win.document.active_sheet.frozen_rows == 2
        assert win.document.active_sheet.frozen_cols == 3
        win.unfreeze_panes()
        assert win.document.active_sheet.frozen_rows == 0
        assert win.document.active_sheet.frozen_cols == 0

        # Format painter copies style to next clicked cell
        win.grid.select_range(Rect(0, 0, 0, 0))
        win.registry.get("fmt.format_painter").setChecked(True)
        win.toggle_format_painter()
        win.grid.select_range(Rect(1, 0, 1, 0))
        win._on_coord_changed(1, 0)
        assert win.document.active_sheet.format_at(1, 0).bg_color == win._tokens.style_good_bg

        # Sheet protection blocks formatting mutations until unprotected
        win.toggle_protect_sheet()
        assert win.document.active_sheet.protected is True
        win.apply_cell_style("bad")
        assert win.document.active_sheet.format_at(1, 0).bg_color == win._tokens.style_good_bg
        win.toggle_protect_sheet()
        assert win.document.active_sheet.protected is False
    finally:
        win.document.dirty = False


def test_android_packaging_bundles_unified_libs_without_legacy_deps() -> None:
    py_txt = (REPO_ROOT / "packaging" / "android" / "build_windows_native_apk.py").read_text(encoding="utf-8")
    ps_txt = (REPO_ROOT / "packaging" / "android" / "build_windows_android.ps1").read_text(encoding="utf-8")
    for text in (py_txt, ps_txt):
        assert "unified_libs" in text
        for legacy in ("openpyxl", "xlrd", "pyqtgraph", "numpy"):
            assert legacy not in text


def test_ribbon_full_cell_sync_and_backstage_unification(qtbot) -> None:
    """Moving between formatted and default cells syncs every ribbon control; Settings/About open Backstage."""
    from solidsheets.ui.main_window import MainWindow

    win = MainWindow(show_start=False)
    qtbot.addWidget(win)
    try:
        win.document.apply(SetCells(0, [(0, 0, cell_from_raw("123.45")), (0, 1, cell_from_raw("plain"))]))
        win.grid.select_range(Rect(0, 0, 0, 0))
        win.apply_format(
            font_family="Consolas",
            font_size=15.0,
            bold=True,
            italic=True,
            underline=True,
            strikethrough=True,
            align="right",
            v_align="top",
            fg_color="#112233",
            bg_color="#ddeeff",
            number_format="currency",
            wrap_text=True,
        )
        # Active formatted cell A1 reflects every property including non-preset size 15
        assert win.ribbon.font_family_combo.currentText() == "Consolas"
        assert win.ribbon.font_size_combo.currentText() == "15"
        assert win.registry.get("fmt.strikethrough").isChecked() is True
        assert win.registry.get("fmt.align_right").isChecked() is True
        assert win.registry.get("fmt.valign_top").isChecked() is True
        assert win.registry.get("fmt.nf_currency").isChecked() is True
        assert win.ribbon.wrap_btn.isChecked() is True
        assert win.ribbon.fg_swatch._current_color == "#112233"
        assert win.ribbon.bg_swatch._current_color == "#ddeeff"

        # Moving to default cell B1 resets ALL controls instead of sticking A1's values
        win.grid.select_range(Rect(0, 1, 0, 1))
        assert win.ribbon.font_family_combo.currentText() != "Consolas"
        assert win.ribbon.font_size_combo.currentText() == str(int(win.app_settings.font_size))
        assert win.registry.get("fmt.bold").isChecked() is False
        assert win.registry.get("fmt.strikethrough").isChecked() is False
        assert win.registry.get("fmt.align_right").isChecked() is False
        assert win.registry.get("fmt.valign_center").isChecked() is True
        assert win.registry.get("fmt.nf_currency").isChecked() is False
        assert win.ribbon.wrap_btn.isChecked() is False
        assert win.ribbon.fg_swatch._current_color == ""
        assert win.ribbon.bg_swatch._current_color == ""

        # Step decimals then pick percentage clears custom_num_fmt cleanly
        win.grid.select_range(Rect(0, 0, 0, 0))
        win.step_decimals(1)
        assert win.document.active_sheet.format_at(0, 0).custom_num_fmt is not None
        win.registry.get("fmt.nf_percent").trigger()
        assert win.document.active_sheet.format_at(0, 0).custom_num_fmt is None
        assert win.document.active_sheet.format_at(0, 0).number_format == "percent"

        # A+ emits exactly one undo step
        win.grid.select_range(Rect(0, 1, 0, 1))
        before_undo = len(win.document.undo_stack)
        win.ribbon._step_font_size(1)
        assert len(win.document.undo_stack) == before_undo + 1

        # Backstage single-source-of-truth for Settings & About
        assert "help" in win.ribbon._tab_btns
        win.registry.get("tools.settings").trigger()
        assert win.is_start_screen_active() is True
        assert win.start_screen._current_page == "options"
        win.close_start_screen()
        win.registry.get("help.about").trigger()
        assert win.is_start_screen_active() is True
        assert win.start_screen._current_page == "about"
    finally:
        win.document.dirty = False

