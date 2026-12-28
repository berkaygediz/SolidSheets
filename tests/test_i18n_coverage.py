"""Verify that every locale key used in code exists in all 15 locales and no dead keys remain."""

from __future__ import annotations

import ast
from pathlib import Path

from solidsheets.core.formatting import VALID_NUMBER_FORMATS
from solidsheets.locales import available_tags, load_locale
from solidsheets.ui.shortcuts import SHORTCUT_REFERENCE_GROUPS
from solidsheets.ui.theme import THEMES

SRC_ROOT = Path(__file__).resolve().parents[1] / "src" / "solidsheets"

DYNAMIC_KEYS = (
    {f"theme_{name}" for name in THEMES}
    | {f"nf_{nf}" for nf in VALID_NUMBER_FORMATS}
    | {f"chart_{k}" for k in ("line", "point", "bar", "pie", "histogram", "regression")}
    | {f"chart_short_{k}" for k in ("line", "point", "bar", "pie", "histogram", "regression", "clear")}
    | {"chart_sort_none", "chart_sort_asc", "chart_sort_desc"}
    | {"delim_comma", "delim_semicolon", "delim_tab", "delim_pipe"}
    | {
        "settings_tab_appearance",
        "settings_tab_region",
        "settings_tab_performance",
        "settings_tab_charts",
        "settings_tab_meshranium",
        "settings_tab_mcp_cli",
        "decimal_auto",
        "decimal_dot",
        "decimal_comma",
        "density_compact",
        "density_comfortable",
        "density_spacious",
        "enter_down",
        "enter_right",
        "enter_stay",
        "fx_cat_all",
        "fx_cat_quick",
        "fx_cat_stats",
        "fx_cat_math",
        "fx_cat_logic",
        "fx_cat_text",
        "start_no_recent",
        "tpl_blank_title",
        "tpl_blank_desc",
        "tpl_budget_title",
        "tpl_budget_desc",
        "tpl_expenses_title",
        "tpl_expenses_desc",
        "tpl_schedule_title",
        "tpl_schedule_desc",
        "tpl_stats_title",
        "tpl_stats_desc",
        "start_new",
        "start_close",
        "start_info",
        "start_export",
        "ribbon_tab_home",
        "ribbon_tab_insert",
        "ribbon_tab_draw",
        "ribbon_tab_page_layout",
        "ribbon_tab_formulas",
        "ribbon_tab_data",
        "ribbon_tab_review",
        "ribbon_tab_view",
        "ribbon_tab_automate",
        "ribbon_tab_help",
        "ribbon_grp_clipboard",
        "ribbon_grp_style",
        "ribbon_grp_align",
        "ribbon_grp_number",
        "ribbon_grp_editing",
        "ribbon_grp_sheets",
        "ribbon_grp_functions",
        "ribbon_grp_calculation",
        "ribbon_grp_analysis",
        "ribbon_grp_panel",
        "ribbon_grp_freeze",
        "ribbon_grp_support",
        "ribbon_collapse",
        "ribbon_expand",
        "info_workbook_name",
        "info_location",
        "info_format",
        "info_sheets_count",
        "info_active_sheet",
        "info_used_cells",
        "info_formula_cells",
        "info_modified",
        "export_desc_xlsx",
        "export_desc_csv",
        "export_desc_ssfs",
        "export_desc_json",
        "export_desc_md",
        "export_desc_pdf",
        "mesh_connect_card",
        "mesh_mobile_card",
        "mesh_mobile_toggle",
        "mesh_mobile_hint",
        "mesh_status_off",
        "mesh_status_on",
        "mesh_status_error",
        "info_stats_heading",
        "info_details_heading",
        "settings_show_gridlines",
        "settings_alternating_rows",
        "settings_hide_zero_values",
        "settings_smooth_scroll",
        "settings_ui_animations",
        "settings_apply_theme_to_grid",
        "settings_density",
        "settings_font_size",
        "settings_default_col_width",
        "settings_decimal_sep",
        "settings_decimal_places",
        "settings_enter_direction",
        "settings_autosave_minutes",
        "settings_auto_recalc",
        "settings_formula_cache",
        "settings_stream_chunk",
        "settings_undo_limit",
        "settings_chart_sort",
        "settings_chart_history",
        "settings_chart_height",
        "settings_chart_line_width",
        "settings_chart_points",
        "settings_chart_autorange",
        "settings_meshranium_desc",
        "settings_mcp_live_toggle",
        "settings_mcp_desc",
        "settings_mcp_config",
        "settings_copy_mcp",
        "settings_cli_commands",
        "theme_label",
        "language_label",
        "bridge_toggle",
        "bridge_history_title",
        "ribbon_grp_document",
        "start_options",
        "start_autosave",
        "print_action",
        "export_fmt_xlsx",
        "export_fmt_csv",
        "export_fmt_ssfs",
        "export_fmt_json",
        "export_fmt_md",
        "export_fmt_pdf",
        "mobile_density_auto",
        "mobile_density_compact",
        "mobile_density_normal",
        "settings_mobile_density",
        "settings_mobile_density_hint",
        "settings_touch_mode_hint",
        "settings_language_hint",
        "settings_theme_hint",
        "settings_density_hint",
        "settings_font_size_hint",
        "settings_default_col_width_hint",
        "settings_show_gridlines_hint",
        "settings_alternating_rows_hint",
        "settings_hide_zero_values_hint",
        "settings_smooth_scroll_hint",
        "settings_ui_animations_hint",
        "settings_apply_theme_to_grid_hint",
        "settings_decimal_sep_hint",
        "settings_decimal_places_hint",
        "settings_enter_direction_hint",
        "settings_autosave_minutes_hint",
        "settings_auto_recalc_hint",
        "settings_formula_cache_hint",
        "settings_stream_chunk_hint",
        "settings_undo_limit_hint",
        "settings_chart_sort_hint",
        "settings_chart_history_hint",
        "settings_chart_height_hint",
        "settings_chart_line_width_hint",
        "settings_chart_points_hint",
        "settings_chart_autorange_hint",
        "start_pin",
        "start_recover",
        "start_licenses",
        "start_contributors",
        "about_third_party_heading",
        "about_runtime_heading",
    }
    | {action_key for _, items in SHORTCUT_REFERENCE_GROUPS for _, action_key in items}
    | {group_key for group_key, _ in SHORTCUT_REFERENCE_GROUPS}
)


def _collect_referenced_keys() -> set[str]:
    keys = set(DYNAMIC_KEYS)
    for py_file in SRC_ROOT.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func
            name = fn.attr if isinstance(fn, ast.Attribute) else (fn.id if isinstance(fn, ast.Name) else "")
            if name in ("t", "translator", "_t", "_add_menu", "tr") and node.args:
                idx = 1 if name == "tr" and len(node.args) > 1 else 0
                arg = node.args[idx]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    keys.add(arg.value)
            elif name in ("register", "r"):
                if len(node.args) >= 2 and isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str):
                    keys.add(node.args[1].value)
                for kw in node.keywords:
                    if kw.arg in ("tooltip_key", "category_key") and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                        keys.add(kw.value.value)
            elif name == "_populate_sort_combo" or name == "QAction":
                pass
    return keys


def test_every_used_key_present_in_every_locale() -> None:
    used = _collect_referenced_keys()
    missing_by_locale: dict[str, list[str]] = {}
    for tag in available_tags():
        table = load_locale(tag)
        missing = sorted(used - set(table))
        if missing:
            missing_by_locale[tag] = missing
    assert not missing_by_locale, f"Missing locale keys: {missing_by_locale}"


def test_no_dead_keys_in_locales() -> None:
    used = _collect_referenced_keys()
    en_keys = set(load_locale("en"))
    dead = sorted(en_keys - used)
    assert not dead, f"Dead unused keys in en.json: {dead}"


def test_all_locales_have_exact_key_parity_and_nonempty() -> None:
    en_keys = set(load_locale("en"))
    for tag in available_tags():
        table = load_locale(tag)
        assert set(table) == en_keys, f"{tag} differs from en.json"
        for k, v in table.items():
            assert v.strip(), f"{tag}.{k} is empty"
