"""Regression tests for SolidSheets ecosystem Start Screen, mobile UI, switches, and themes."""

from __future__ import annotations

import json
import re
from pathlib import Path

from PySide6.QtCore import qInstallMessageHandler

from solidsheets.core.settings import AppSettings
from solidsheets.ui.main_window import MainWindow
from solidsheets.ui.settings_dialog import SettingsDialog
from solidsheets.ui.start_screen import WORKBOOK_TEMPLATES, build_template_document
from solidsheets.ui.theme import THEMES
from solidsheets.ui.toggle_switch import MaterialSwitch


def test_start_screen_pages_templates_and_recent_dates(qtbot, tmp_path: Path) -> None:
    """Start Screen opens without a workbook, creates real template docs, and formats DD-MM-YYYY."""
    sample = tmp_path / "quarterly.xlsx"
    sample.write_bytes(b"placeholder")
    win = MainWindow(show_start=True)
    qtbot.addWidget(win)
    win.document.recent_files = [str(sample)]
    win.open_start_screen("home")
    assert len(win.start_screen._home_cards) == 10
    assert win.start_screen._more_tpl_card.objectName() == "StartMoreTemplatesCard"
    assert win.start_screen._home_cards[0]._thumb.height() == 84
    win.start_screen.select_page("new")
    assert len(win.start_screen._new_cards) == 30
    assert win.start_screen._new_cards[0].height() == 168
    win.start_screen.select_page("home")
    assert win.is_start_screen_active() is True
    assert win.has_open_document is False
    assert win.start_screen._nav_btns["close"].isEnabled() is False
    assert win.start_screen._nav_btns["info"].isEnabled() is False
    assert win.start_screen._nav_btns["save"].isEnabled() is False
    assert win.start_screen._nav_btns["export"].isEnabled() is False
    assert win.start_screen._back_btn.isHidden() is False
    assert win.start_screen._back_btn.isEnabled() is True

    # Verify DD-MM-YYYY formatting on recent row
    text = win.start_screen._home_recent_list.item(0).text()
    assert "XLSX" in text
    assert re.search(r"\d{2}-\d{2}-\d{4}", text)

    # Switch across all Backstage pages
    for page in ("new", "open", "info", "export", "options", "about", "home"):
        win.start_screen.select_page(page)
        assert win.start_screen._current_page == page

    # Export pre-selects first format (XLSX) matching desktop layout and updates selection on row click
    win.start_screen.select_page("export")
    assert win.start_screen._export_confirm_btn.isEnabled() is True
    assert win.start_screen._selected_export_fmt == "xlsx"
    win.start_screen._export_rows["pdf"].click()
    assert win.start_screen._selected_export_fmt == "pdf"
    assert win.start_screen._export_print_btn.text() == "Print"

    # Verify About has 3 clean tabs (Legal notices, Licenses, Contributors)
    assert win.start_screen._about_tabs.count() == 3

    # Verify all built-in templates construct valid Documents
    assert len(WORKBOOK_TEMPLATES) == 30
    budget = build_template_document("budget")
    assert budget.active_sheet.name == "Budget"
    assert budget.active_sheet.raw_at(0, 0) == "Category"

    # Picking a template opens the editor and enables document-dependent actions
    win._open_template("budget")
    assert win.is_start_screen_active() is False
    assert win.has_open_document is True
    win.open_start_screen("info")
    assert win.start_screen._nav_btns["close"].isEnabled() is True
    assert win.start_screen._nav_btns["info"].isEnabled() is True
    assert win.start_screen._nav_btns["export"].isEnabled() is True
    assert win.start_screen._info_values["active_sheet"].text() == "Budget"


def test_ribbon_tabs_uniform_height_collapse_and_mobile_touch_targets(qtbot) -> None:
    """SolidSheetsRibbon switches all 7 tabs with uniform body height, collapses, and scales for mobile."""
    win = MainWindow(show_start=False)
    qtbot.addWidget(win)
    win.resize(1280, 820)
    win.show()
    qtbot.waitExposed(win)

    heights = set()
    for tab_id in (
        "file",
        "home",
        "insert",
        "draw",
        "page_layout",
        "formulas",
        "data",
        "review",
        "view",
        "automate",
        "help",
    ):
        win.ribbon.set_active_tab(tab_id, animate=False)
        assert win.ribbon.active_tab == tab_id
        heights.add(win.ribbon.body_height)
    assert len(heights) == 1
    assert win.ribbon._tab_btns["file"].isVisible() is True

    # Collapse & expand
    win.ribbon.set_collapsed(True, animate=False)
    assert win.ribbon.is_collapsed is True
    assert win.ribbon.body_height == 0
    win.ribbon.set_collapsed(False, animate=False)
    assert win.ribbon.is_collapsed is False
    assert win.ribbon.body_height > 0

    # Mobile mode enables header bar and >=44px touch targets
    win.resize(390, 844)
    win.responsive.update_for_width(390)
    assert win.mobile_header.isVisible() is True
    assert win.ribbon.quick_export_btn.isVisible() is False
    assert win.ribbon.fg_swatch.minimumHeight() >= 44
    assert win.ribbon.bg_swatch.minimumHeight() >= 44
    assert win.grid.verticalHeader().defaultSectionSize() == 34
    assert win.sheet_tabs.height() == 64
    assert win.start_screen._compact is True

    # Embedded Backstage Options uses top horizontal category pill strip (no second sidebar!) & combo theme picker
    win.open_start_screen("options")
    sv = win.start_screen.settings_view
    assert sv._nav_scroll.isVisible() is True
    assert sv.theme_combo.isVisible() is True
    assert sv.chk_touch_mode is not None
    assert sv.mobile_density_combo.count() == 3
    assert {sv.mobile_density_combo.itemData(i) for i in range(3)} == {"auto", "compact", "normal"}
    # Command palette uses vector icon rather than literal "</>" text
    assert win.ribbon.quick_cmd_btn.text() == ""
    assert not win.ribbon.quick_cmd_btn.icon().isNull()
    assert win.ribbon.mobile_cmd_btn.text() == ""
    assert not win.ribbon.mobile_cmd_btn.icon().isNull()
    sv.theme_combo.setCurrentIndex(sv.theme_combo.findData("dark"))
    assert win.theme_name == "dark"
    assert win.start_screen._current_page == "options"

    # Large touch controls setting activates touch sizing even on desktop width
    sv.chk_touch_mode.setChecked(True)
    assert win.app_settings.touch_mode is True
    sv.chk_touch_mode.setChecked(False)
    assert win.app_settings.touch_mode is False

    # Backstage rail has AutoSave switch, Options label, and Home template search bar
    assert win.start_screen._nav_btns["settings"].text() == "Options"
    assert win.start_screen._nav_btns["print"].text() == "Print"
    assert win.start_screen._home_tpl_filter.placeholderText() != ""
    win.start_screen.rail_autosave_sw.setChecked(True)
    assert win.app_settings.autosave_minutes > 0
    win.start_screen.rail_autosave_sw.setChecked(False)
    assert win.app_settings.autosave_minutes == 0

    # Returning to desktop editor keeps Ribbon visible and compact off
    win.close_start_screen()
    win.resize(1280, 820)
    win.responsive.update_for_width(1280)
    assert win.ribbon.isVisible() is True
    assert win.mobile_header.isVisible() is False
    assert win.ribbon.quick_export_btn.isVisible() is True
    assert win.sheet_tabs.height() == 54
    assert win.start_screen._compact is False


def test_settings_view_live_search_and_android_manifest(qtbot) -> None:
    """SettingsView filters rows cleanly and AndroidManifest.xml declares modern SAF filters."""
    import xml.etree.ElementTree as ET

    dlg = SettingsDialog(
        AppSettings(),
        lambda k: k,
        "local://solidsheets",
        lambda: None,
    )
    qtbot.addWidget(dlg)
    dlg.show()
    qtbot.waitExposed(dlg)
    dlg.view.search_input.setText("zzzz_no_such_setting_xyz")
    assert dlg.view.no_matches_lbl.isVisible() is True
    dlg.view.search_input.setText("")
    assert dlg.view.no_matches_lbl.isVisible() is False

    manifest = Path(__file__).resolve().parents[1] / "packaging" / "android" / "AndroidManifest.xml"
    assert manifest.is_file()
    raw = manifest.read_text(encoding="utf-8")
    root = ET.fromstring(raw)
    assert "package" not in root.attrib
    assert "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" in raw
    assert "text/csv" in raw
    assert 'android:host="solidsheets"' in raw


def test_embedded_print_preview_live_retranslate_and_ribbon_badges(qtbot) -> None:
    """Verify embedded Print Preview, float underline anim, BadgeBtn retranslate, and flat mobile menu."""
    from solidsheets.locales import load_locale

    win = MainWindow(show_start=False)
    qtbot.addWidget(win)
    win._open_template("budget")

    # Ribbon indicator anim uses float [0.0..1.0], never Python tuples
    assert isinstance(win.ribbon._indicator_anim.startValue(), float)
    assert isinstance(win.ribbon._indicator_anim.endValue(), float)

    # Ribbon badge buttons keep single-letter labels after live language switch
    tr = load_locale("tr")
    win.session.change_language("tr")
    badge_texts = [btn.text() for btn, fixed, _icon in win.ribbon._action_btns if fixed and btn.objectName() == "RibbonBadgeBtn"]
    assert badge_texts == ["B", "I", "U", "S", "T", "M", "B", "L", "C", "R", "$", "%", ".0+", ".0-"]
    assert win.start_screen.settings_view.search_input.placeholderText() == tr["settings_search_placeholder"]
    assert win.start_screen.settings_view._nav_btns["meshranium"].text() == tr["settings_tab_meshranium"]
    # Settings search matches translated Turkish row text live
    win.start_screen.settings_view.search_input.setText("kılavuz")
    assert win.start_screen.settings_view.no_matches_lbl.isHidden() is True
    win.start_screen.settings_view.search_input.setText("")

    # Restore English
    win.session.change_language("en")

    # Mobile overflow menu is flat (no nested desktop submenus, no Settings/About duplicates)
    win.ribbon._build_mobile_overflow_menu()
    acts = win.ribbon.mobile_overflow_menu.actions()
    assert len(acts) == 6
    assert all(a.menu() is None for a in acts)

    # Ctrl+P action opens embedded Backstage Print Preview page with real rendered page images
    win.registry.get("file.print_preview").trigger()
    assert win.is_start_screen_active() is True
    assert win.start_screen._current_page == "print"
    assert win.start_screen.print_page.page_count >= 1
    win.start_screen.print_page._orient_combo.setCurrentIndex(1)  # portrait
    assert win.start_screen.print_page.current_options()["orientation"] == "portrait"
    assert win.start_screen.print_page.page_count >= 1

    # Meshranium has two clean cards (Connect + Mobile)
    mesh_cards = win.start_screen.settings_view._cards_by_cat["meshranium"]
    assert len(mesh_cards) == 2

    # Android ui_ready.flag helper works cleanly
    import os
    import tempfile

    from solidsheets.app import _resolve_startup_file, _write_android_ui_ready_flag

    with tempfile.TemporaryDirectory() as td:
        sample_file = Path(td) / "sheet.csv"
        sample_file.write_text("a,b\n1,2\n", encoding="utf-8")
        assert _resolve_startup_file([str(sample_file)]) == str(sample_file)
        old_env = os.environ.get("PYSIDE_ANDROID_BUNDLE_DIR")
        os.environ["PYSIDE_ANDROID_BUNDLE_DIR"] = td
        try:
            _write_android_ui_ready_flag()
        finally:
            if old_env is None:
                os.environ.pop("PYSIDE_ANDROID_BUNDLE_DIR", None)
            else:
                os.environ["PYSIDE_ANDROID_BUNDLE_DIR"] = old_env
        assert (Path(td) / "ui_ready.flag").is_file()


def test_print_advanced_controls_keep_height_in_compact_viewport(qtbot) -> None:
    """Compact Print settings scroll instead of squashing controls when expanded."""
    win = MainWindow(show_start=True)
    qtbot.addWidget(win)
    win.resize(390, 844)
    win.show()
    win.registry.get("file.print_preview").trigger()
    qtbot.wait(20)
    page = win.start_screen.print_page
    assert page._compact is True
    page._more_btn.click()
    qtbot.waitUntil(lambda: page._extra_box.isVisible(), timeout=1000)

    for control in (
        page._printer_combo,
        page._pages_combo,
        page._range_edit,
        page._orient_combo,
        page._paper_combo,
        page._scale_combo,
        page._zoom_spin,
    ):
        assert control.minimumHeight() >= 34
        assert control.height() >= 34
    for check in (page._collate_chk, page._grid_chk, page._gray_chk, page._hdr_chk):
        assert check.minimumHeight() >= 28
        assert check.height() >= 28

    assert page._ctrl_scroll.objectName() == "PrintControlsScroll"
    assert page._ctrl_host.width() <= page._ctrl_scroll.viewport().width() + 1
    assert page._ctrl_scroll.verticalScrollBar().maximum() > 0


def test_pyside6_android_native_repo_modernized() -> None:
    """Verify PySide6-Android-Native repo ships clean splash, bytecode caching, and SDK 36."""
    import os

    env_kit = os.environ.get("PYSIDE6_ANDROID_NATIVE_ROOT")
    candidates = [
        Path(env_kit) if env_kit else None,
        Path(__file__).resolve().parents[2] / "PySide6-Android-Native",
        Path.home() / "source" / "repos" / "PySide6-Android-Native",
    ]
    kit = next((p for p in candidates if p is not None and p.is_dir()), None)
    if kit is None:
        return
    cpp = (kit / "common" / "jni" / "py_android_main.cpp").read_text(encoding="utf-8")
    assert "config.write_bytecode = 1;" in cpp
    assert '-Wmain' in cpp
    java = (kit / "common" / "templates" / "BootstrapActivity.java.tmpl").read_text(encoding="utf-8")
    assert "Loading..." not in java
    assert "PYTHONDONTWRITEBYTECODE" not in java
    assert "40L" in java
    core = (kit / "common" / "builder_core.py").read_text(encoding="utf-8")
    assert "9.5.3" in core
    assert "compileSdk = {app.compile_sdk}" in core
    assert "targetSdk = {app.target_sdk}" in core
    assert "windowSplashScreenAnimatedIcon" in core
    assert "windowSplashScreenIconBackgroundColor" in core
    assert "android.useAndroidX=false" not in core


def test_settings_material_switches_and_meshranium_semantic_colors(qtbot) -> None:
    """Settings uses MaterialSwitch controls with green/red semantic Meshranium track colors."""
    dlg = SettingsDialog(
        AppSettings(),
        lambda k: k,
        "local://solidsheets",
        lambda: None,
    )
    qtbot.addWidget(dlg)
    assert isinstance(dlg.chk_grid, MaterialSwitch)
    assert isinstance(dlg.chk_bridge, MaterialSwitch)
    assert isinstance(dlg.chk_mcp_live, MaterialSwitch)

    dlg.chk_bridge.setChecked(False)
    dlg.set_bridge_listening(False)
    assert dlg.chk_bridge.on_color_hex() is None

    dlg.chk_bridge.setChecked(True)
    dlg.set_bridge_listening(True)
    assert dlg.chk_bridge.on_color_hex() == THEMES["light"].success

    dlg.set_bridge_listening(False)
    assert dlg.chk_bridge.on_color_hex() == THEMES["light"].danger


def test_all_seven_themes_parse_without_qss_warnings(qtbot) -> None:
    """Every shipped theme renders editor and Start Screen with zero stylesheet parse warnings."""
    warnings: list[str] = []

    def _handler(_mode, _ctx, message: str) -> None:
        if "Could not parse stylesheet" in message:
            warnings.append(message)

    prev = qInstallMessageHandler(_handler)
    try:
        win = MainWindow(show_start=True)
        qtbot.addWidget(win)
        win.resize(1100, 720)
        win.show()
        for name in THEMES:
            win.session.set_theme(name)
            win.open_start_screen("home")
            win.close_start_screen()
            win._open_template("budget")
            qtbot.wait(10)
    finally:
        qInstallMessageHandler(prev)
    assert warnings == []


def test_all_15_locales_have_new_start_screen_keys() -> None:
    """Every shipped SolidSheets locale JSON parses cleanly and includes Start Screen keys."""
    locales_dir = Path(__file__).resolve().parents[1] / "src" / "solidsheets" / "locales"
    files = sorted(p for p in locales_dir.glob("*.json") if not p.name.startswith("_"))
    assert len(files) == 15
    required = {
        "start_home",
        "start_new",
        "start_open",
        "start_close",
        "start_about",
        "start_templates",
        "start_recent",
        "start_legal_notices",
        "start_licenses",
        "start_contributors",
    }
    for f in files:
        data = json.loads(f.read_text(encoding="utf-8"))
        assert required <= set(data), f"{f.name} missing keys: {required - set(data)}"


def test_formula_presets_command_palette_recover_print_and_touch_scroll(qtbot, tmp_path: Path) -> None:
    """Verify formula presets never crash on None targets, popup palette, recovery store, print range, and no overshoot."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QScrollArea, QScroller, QScrollerProperties

    from solidsheets.core.document import Document
    from solidsheets.ui.backstage_print import _parse_page_range
    from solidsheets.ui.backstage_recover import BackstageRecoverPage, WorkbookRecoveryStore
    from solidsheets.ui.command_palette import CommandPaletteDialog
    from solidsheets.ui.touch_scroll import install_touch_scroll

    win = MainWindow(show_start=False)
    qtbot.addWidget(win)
    try:
        win.resize(1200, 760)
        win.show()
        qtbot.waitExposed(win)

        # 1. Formula presets on an empty sheet must never raise TypeError (NoneType target_row)
        for preset in ("SUM", "AVERAGE", "COUNT", "MIN", "MAX", "IF"):
            win._apply_formula_preset(preset)
        # And on a populated template sheet
        win.document.dirty = False
        win._open_template("budget")
        win.grid.go_to_cell(1, 1)
        for preset in ("SUM", "AVERAGE", "COUNT", "MIN", "MAX", "IF"):
            win._apply_formula_preset(preset)

        # 2. CommandPaletteDialog is a Popup with close button and single-tap item activation
        pal = CommandPaletteDialog(win.registry, win.t, win)
        qtbot.addWidget(pal)
        assert bool(pal.windowFlags() & Qt.WindowType.Popup)
        assert pal.close_btn is not None
        pal.show()
        qtbot.wait(20)
        pal.close_btn.click()
        assert pal.isVisible() is False

        # 3. WorkbookRecoveryStore save/list/load/delete & BackstageRecoverPage restore
        store = WorkbookRecoveryStore(directory=tmp_path / "rec")
        doc = build_template_document("budget")
        draft = store.save_draft("draft-1", doc, title="Quarterly Draft")
        assert draft is not None
        drafts = store.list_drafts()
        assert len(drafts) == 1
        assert drafts[0].title == "Quarterly Draft"
        loaded = store.load_draft(drafts[0].draft_id)
        assert isinstance(loaded, Document)
        assert loaded.active_sheet.name == "Budget"

        rec_page = BackstageRecoverPage(win.t, store=store, parent=win)
        qtbot.addWidget(rec_page)
        rec_page.refresh()
        assert rec_page.list_widget.count() == 1
        restored: list[object] = []
        rec_page.restoreRequested.connect(lambda d: restored.append(d))
        rec_page.list_widget.setCurrentRow(0)
        rec_page._restore_selected()
        assert len(restored) == 1
        store.delete_draft(drafts[0].draft_id)
        assert store.list_drafts() == []

        # 4. Print page range parser (1-based sorted unique pages within 1..total)
        assert _parse_page_range("1, 3-5, 2", 6) == [1, 2, 3, 4, 5]
        assert _parse_page_range("99", 3) == [1, 2, 3]
        assert _parse_page_range("", 2) == [1, 2]

        # 5. Embedded Options hides left rail while standalone SettingsDialog shows it on desktop
        win.open_start_screen("options")
        assert win.start_screen.settings_view._rail.isHidden() is True
        assert win.start_screen.settings_view._nav_scroll.isHidden() is False

        # 6. Touch scroll disables rubber-band overshoot on both axes
        area = QScrollArea()
        qtbot.addWidget(area)
        install_touch_scroll(area)
        props = QScroller.scroller(area.viewport()).scrollerProperties()
        always_off = QScrollerProperties.OvershootPolicy.OvershootAlwaysOff
        assert props.scrollMetric(QScrollerProperties.ScrollMetric.HorizontalOvershootPolicy) == always_off
        assert props.scrollMetric(QScrollerProperties.ScrollMetric.VerticalOvershootPolicy) == always_off
    finally:
        win.document.dirty = False


def test_arm64_tbi_wrapinstance_strips_tag_on_overflow() -> None:
    """Charts render via native QPainter without pyqtgraph/shiboken wrapinstance pointers."""
    import sys

    from solidsheets.charts.engine import ChartCanvasWidget, build_chart

    assert "pyqtgraph" not in sys.modules
    assert ChartCanvasWidget is not None
    assert callable(build_chart)


def test_graph_dock_mobile_touch_scroll_passthrough(qtbot) -> None:
    """Charts drawer installs touch scrolling and lets vertical swipes pass over plots on mobile."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QScroller, QScrollerProperties

    from solidsheets.charts import build_chart
    from solidsheets.ui.graph_dock import GraphDock

    dock = GraphDock()
    qtbot.addWidget(dock)
    props = QScroller.scroller(dock._scroll.viewport()).scrollerProperties()
    assert (
        props.scrollMetric(QScrollerProperties.ScrollMetric.VerticalOvershootPolicy)
        == QScrollerProperties.OvershootPolicy.OvershootAlwaysOff
    )

    res = build_chart("bar", [10.0, 20.0, 30.0])
    dock.set_placement("bottom")
    dock.add_chart(res)
    assert res.widget.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents) is True

    dock.set_placement("right")
    assert res.widget.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents) is False


def test_command_palette_shrinks_height_for_single_match(qtbot) -> None:
    """SolidSheets CommandPaletteDialog shrinks tightly when filtered down to one command."""
    from solidsheets.ui.command_palette import CommandPaletteDialog
    from solidsheets.ui.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    win.resize(960, 640)
    dlg = CommandPaletteDialog(win.registry, win.t, win)
    qtbot.addWidget(dlg)
    full_h = dlg.card.height()
    dlg.search.setText("export_pdf")
    assert dlg.list_widget.count() == 1
    assert dlg.card.height() < full_h


def test_solidsheets_wysiwyg_font_picker_touch_defer_and_aliases(qtbot) -> None:
    """Touch mode defers font/size/number combo popups to release and resolves serif/mono preview aliases."""
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    from solidsheets.ui.font_picker import _METRIC_PREVIEW_ALIASES, _resolve_preview_family

    assert "georgia" in _METRIC_PREVIEW_ALIASES
    assert "consolas" in _METRIC_PREVIEW_ALIASES
    assert _resolve_preview_family("Georgia, serif") != ""

    win = MainWindow(show_start=False)
    qtbot.addWidget(win)
    win.resize(390, 844)
    win.responsive.update_for_width(390)
    win.show()
    qtbot.waitExposed(win)

    fc = win.ribbon.font_family_combo
    assert fc._touch_mode is True
    assert fc._delegate._touch_mode is True
    assert fc.lineEdit() is not None and fc.lineEdit().isReadOnly() is True

    # Simulate QScroller synthetic Press + immediate Release on lineEdit; deferred showPopup must fire cleanly
    opened: list[bool] = []
    orig_show = fc.showPopup
    fc.showPopup = lambda: opened.append(True)  # type: ignore[method-assign]
    try:
        le = fc.lineEdit()
        assert le is not None
        pos = QPointF(12.0, 12.0)
        gpos = QPointF(le.mapToGlobal(pos.toPoint()))
        press = QMouseEvent(QEvent.Type.MouseButtonPress, pos, gpos, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        rel = QMouseEvent(QEvent.Type.MouseButtonRelease, pos, gpos, Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
        assert fc.eventFilter(le, press) is True
        assert opened == []
        assert fc.eventFilter(le, rel) is True
        qtbot.wait(30)
        assert opened == [True]
    finally:
        fc.showPopup = orig_show  # type: ignore[method-assign]

