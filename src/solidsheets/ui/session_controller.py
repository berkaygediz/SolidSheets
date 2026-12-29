"""Theme, language, settings, responsive preferences, and bridge session controller."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QSettings, Qt, QTimer, QVariantAnimation
from PySide6.QtWidgets import QApplication

from solidsheets.core.cell import cell_from_raw
from solidsheets.core.commands import (
    AddSheet,
    DeleteSheet,
    DuplicateSheet,
    RenameSheet,
    ReorderSheet,
    SetCells,
)
from solidsheets.core.selection import Rect, cell_to_a1, parse_a1
from solidsheets.core.settings import AppSettings
from solidsheets.locales import is_rtl, load_locale
from solidsheets.ui.about_help import HelpDialog
from solidsheets.ui.dialogs import (
    FilterDialog,
    GoToDialog,
    SheetNameDialog,
    show_bridge_history_dialog,
)
from solidsheets.ui.find_replace import FindReplaceDialog
from solidsheets.ui.settings_store import load_app_settings, save_app_settings
from solidsheets.ui.stats_dialog import StatsDialog
from solidsheets.ui.theme import (
    LIGHT,
    THEMES,
    chrome_stylesheet,
    palette_for,
    resolve_theme_tokens,
    table_stylesheet,
)


class SessionController:
    """Manages appearance, AppSettings persistence, sheet ops, find/goto, and bridge state."""

    def __init__(self, win) -> None:
        self._win = win
        self._zoom_pct = 100
        self._ui_animations = True
        self._zoom_anim = QVariantAnimation()
        self._zoom_anim.setDuration(130)
        self._zoom_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._zoom_anim.valueChanged.connect(lambda v: self.set_zoom_percent(int(v)))
        self._autosave_timer = QTimer(win)
        self._autosave_timer.timeout.connect(self._on_autosave_tick)

    @staticmethod
    def load_app_settings(qs: QSettings) -> AppSettings:
        return load_app_settings(qs)

    @staticmethod
    def save_app_settings(qs: QSettings, s: AppSettings) -> None:
        save_app_settings(qs, s)

    def apply_settings(self, new_settings: AppSettings) -> None:
        win = self._win
        s = new_settings.normalized()
        win.app_settings = s
        self.save_app_settings(win.settings, s)

        if s.language != win.language_tag:
            win.language_tag = s.language
            win.strings = load_locale(s.language)
            self.apply_layout_direction()
            win.retranslate()

        if s.theme != win.theme_name and (s.theme == "system" or s.theme in THEMES):
            win.theme_name = s.theme
            win._tokens = resolve_theme_tokens(s.theme)

        self.apply_theme()

        # Grid density, widths, font size, gridlines, scrolling & animations
        self._ui_animations = s.ui_animations
        win.grid.verticalHeader().setDefaultSectionSize(s.row_height)
        win.grid.horizontalHeader().setDefaultSectionSize(s.default_col_width)
        font = win.grid.font()
        font.setPointSize(s.font_size)
        win.grid.setFont(font)
        win.grid.setShowGrid(s.show_gridlines)
        win.grid.setAlternatingRowColors(s.alternating_rows)
        win.grid.set_behavior_options(s.smooth_scroll, s.enter_move_direction)
        win.grid.set_animations_enabled(s.ui_animations)
        win.formula_bar.set_animations_enabled(s.ui_animations)
        win.graph_dock.set_animations_enabled(s.ui_animations)
        if hasattr(win, "ribbon"):
            win.ribbon.set_animations_enabled(s.ui_animations)
        if hasattr(win, "start_screen") and hasattr(win.start_screen, "settings_view"):
            win.start_screen.settings_view.load_from(s)
        if hasattr(win, "start_screen") and hasattr(win.start_screen, "rail_autosave_sw"):
            sw = win.start_screen.rail_autosave_sw
            sw.blockSignals(True)
            sw.setChecked(s.autosave_minutes > 0)
            sw.blockSignals(False)

        # Model, document, IO, autosave & charts
        win.sheet_model.set_decimal_mode(s.decimal_separator)
        win.sheet_model.set_display_options(s.decimal_places, s.hide_zero_values)
        win.document.auto_recalculate = s.auto_recalculate
        win.document.max_undo_steps = s.max_undo_steps
        win.io.set_chunk_size(s.stream_chunk_size)
        win.graph_dock.set_max_history(s.max_chart_history)
        win.graph_dock.set_sort_order(s.default_chart_sort)

        if s.autosave_minutes > 0:
            self._autosave_timer.start(s.autosave_minutes * 60_000)
        else:
            self._autosave_timer.stop()

        if s.meshranium_enabled != win.bridge_enabled:
            win.bridge_enabled = s.meshranium_enabled
            win.bridge.start() if s.meshranium_enabled else win.bridge.stop()

        if hasattr(win, "live_mcp"):
            if s.mcp_live_enabled and not win.live_mcp.is_running():
                win.live_mcp.start()
            elif not s.mcp_live_enabled and win.live_mcp.is_running():
                win.live_mcp.stop()
        if hasattr(win, "responsive"):
            win.responsive.update_for_width(win.width())

    def open_settings_dialog(self, category: str | None = None) -> None:
        """Open the unified Backstage Options page (optionally focused on `category`)."""
        win = self._win
        win.open_start_screen("options")
        if category and hasattr(win.start_screen, "settings_view"):
            sv = win.start_screen.settings_view
            if hasattr(sv, "_select_category"):
                sv._select_category(category)

    def open_stats_dialog(self) -> None:
        win = self._win
        sheet = win.document.active_sheet
        rect = win.grid.selected_rect()
        if rect is None or rect.cell_count <= 1:
            ur, uc = sheet.used_bounds()
            rect = Rect(0, 0, max(0, ur - 1), max(0, uc - 1))

        def _insert(tab_name: str, table_rows: list[list[str]]) -> None:
            win.sheet_model.apply_command_result(win.document.apply(AddSheet(tab_name)))
            target_idx = win.document.active_index
            edits = [
                (r_i, c_i, cell_from_raw(val))
                for r_i, row in enumerate(table_rows)
                for c_i, val in enumerate(row)
                if val != ""
            ]
            if edits:
                win.sheet_model.apply_command_result(win.document.apply(SetCells(target_idx, edits)))
            win.grid.apply_initial_column_widths()

        StatsDialog(
            sheet,
            rect,
            win.app_settings.decimal_separator,
            win.t,
            _insert,
            parent=win,
        ).exec()

    def recalculate_now(self) -> None:
        win = self._win
        win.formula_engine.recalculate_document()
        win.sheet_model.clear_view_cache()
        if win.sheet_model.rowCount() > 0 and win.sheet_model.columnCount() > 0:
            win.sheet_model.dataChanged.emit(
                win.sheet_model.index(0, 0),
                win.sheet_model.index(
                    win.sheet_model.rowCount() - 1, win.sheet_model.columnCount() - 1
                ),
            )
        win.grid.viewport().update()
        win.show_status(win.t("recalculated_msg"), 3000)

    def apply_theme(self) -> None:
        win = self._win
        compact = win.app_settings.density == "compact"
        if (app := QApplication.instance()) is not None:
            app.setPalette(palette_for(win._tokens))
        grid_tokens = win._tokens if win.app_settings.apply_theme_to_grid else LIGHT
        win.grid.setPalette(palette_for(grid_tokens))
        win.grid.setStyleSheet(table_stylesheet(grid_tokens, chrome_tokens=win._tokens))
        win.setStyleSheet(chrome_stylesheet(win._tokens, compact=compact))
        win.grid.set_tokens(grid_tokens, chrome_tokens=win._tokens)
        win.fmt_toolbar.set_tokens(win._tokens)
        win.main_toolbar.set_tokens(win._tokens)
        win.formula_bar.set_icon_color(win._tokens.text)
        win.sheet_tabs.set_tokens(win._tokens)
        if hasattr(win, "ribbon"):
            win.ribbon.set_tokens(win._tokens)
        if hasattr(win, "start_screen"):
            win.start_screen.set_tokens(win._tokens)

    def set_theme(self, name: str) -> None:
        win = self._win
        if name != "system" and name not in THEMES:
            return
        win.theme_name = name
        win._tokens = resolve_theme_tokens(name)
        win.app_settings.theme = name
        win.settings.setValue("appTheme", name)
        self.apply_theme()
        if hasattr(win, "start_screen") and hasattr(win.start_screen, "settings_view"):
            win.start_screen.settings_view.load_from(win.app_settings)

    def cycle_theme(self) -> None:
        keys = list(THEMES)
        cur = self._win.theme_name if self._win.theme_name in keys else "light"
        self.set_theme(keys[(keys.index(cur) + 1) % len(keys)])

    def apply_layout_direction(self) -> None:
        win = self._win
        direction = (
            Qt.LayoutDirection.RightToLeft if is_rtl(win.language_tag) else Qt.LayoutDirection.LeftToRight
        )
        if (app := QApplication.instance()) is not None:
            app.setLayoutDirection(direction)
        win.setLayoutDirection(direction)
        win.grid.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

    def change_language(self, tag: str) -> None:
        win = self._win
        if not tag:
            return
        win.settings.setValue("appLanguage", tag)
        win.language_tag = tag
        win.app_settings.language = tag
        win.strings = load_locale(tag)
        self.apply_layout_direction()
        win.retranslate()
        if hasattr(win, "start_screen") and hasattr(win.start_screen, "settings_view"):
            win.start_screen.settings_view.load_from(win.app_settings)

    def _on_autosave_tick(self) -> None:
        win = self._win
        if not win.document.dirty:
            return
        if win.document.path:
            win.save_document(save_as=False)
        elif hasattr(win, "start_screen") and hasattr(win.start_screen, "recover_page"):
            win.start_screen.recover_page.store.save_draft("autosave", win.document)

    def stop_timers(self) -> None:
        self._autosave_timer.stop()

    def set_zoom_percent(self, percent: int) -> None:
        win = self._win
        pct = max(10, min(400, int(percent)))
        self._zoom_pct = pct
        scale = pct / 100.0
        grid = win.grid
        base_font = win.app_settings.font_size
        grid.set_zoom_scale(scale)
        font = grid.font()
        font.setPointSizeF(max(5.5, base_font * scale))
        grid.setFont(font)
        win.sheet_model.clear_view_cache()
        grid.viewport().update()

    def zoom(self, factor: float) -> None:
        next_pct = max(10, min(400, int(round(self._zoom_pct * factor))))
        start_pct = self._zoom_pct
        self._win.sheet_tabs.set_zoom_value(next_pct)
        if next_pct == start_pct:
            return
        if not self._ui_animations or not self._win.isVisible():
            self.set_zoom_percent(next_pct)
            return
        self._zoom_anim.stop()
        self._zoom_anim.setStartValue(start_pct)
        self._zoom_anim.setEndValue(next_pct)
        self._zoom_anim.start()

    def get_fx_context(self) -> tuple:
        win = self._win
        r, c = win.grid.current_coord()
        return (win.document, win.document.active_index, win.grid.selected_rect(), r, c, win.language_tag)

    def open_formula_reference(self) -> None:
        dlg = HelpDialog(self._win.t, self._win, lang_tag=self._win.language_tag)
        dlg.tabs.setCurrentIndex(1)
        dlg.exec()

    def on_embedded_chart_requested(self, req: dict) -> None:
        """Open an embedded chart workbook received from SolidWriting via Meshranium v2."""
        from unified_libs.xlsx import read_xlsx_bytes

        win = self._win
        raw_bytes = req.get("xlsx_bytes")
        block_id = str(req.get("block_id") or "").strip()
        if not isinstance(raw_bytes, (bytes, bytearray)) or not block_id:
            return
        ul_wb = read_xlsx_bytes(bytes(raw_bytes))
        if not ul_wb.sheets:
            return
        title = str(req.get("title") or "Chart Data")[:31]
        win.sheet_model.apply_command_result(win.document.apply(AddSheet(title)))
        win._sync_after_doc_change()
        ul_sh = ul_wb.sheets[0]
        edits = [
            (r, c, cell_from_raw(str(u.formula or ("" if u.value is None else u.value))))
            for (r, c), u in ul_sh.cells.items()
        ]
        if edits:
            win.sheet_model.apply_command_result(
                win.document.apply(SetCells(win.document.active_index, edits))
            )
        self._embedded_chart_session = {
            "block_id": block_id,
            "sheet_index": win.document.active_index,
            "callback_app": str(req.get("callback_app") or "solidwriting"),
            "callback_action": str(req.get("callback_action") or "apply_embedded_chart_update"),
        }
        win.grid.apply_initial_column_widths()
        win.show_status(f"Editing embedded chart '{title}' from SolidWriting", 5000)

    def build_embedded_chart_update_payload(self) -> dict | None:
        """Serialize the active embedded-chart sheet back into a Meshranium v2 update payload."""
        import base64

        from unified_libs.sheet import Cell as UlCell
        from unified_libs.sheet import Sheet as UlSheet
        from unified_libs.sheet import Workbook as UlWorkbook
        from unified_libs.xlsx import write_xlsx_bytes

        sess = getattr(self, "_embedded_chart_session", None)
        if not isinstance(sess, dict):
            return None
        s_idx = int(sess.get("sheet_index", -1))
        win = self._win
        if not 0 <= s_idx < len(win.document.sheets):
            return None
        sheet = win.document.sheets[s_idx]
        ul_wb = UlWorkbook()
        ul_sh = UlSheet(name=sheet.name[:31] or "Chart1")
        used_r, used_c = sheet.used_bounds()
        for r in range(used_r):
            for c in range(used_c):
                cell = sheet.get(r, c)
                if not cell.raw:
                    continue
                val = cell.value if cell.value is not None else cell.raw
                ul_sh.cells[(r, c)] = UlCell(
                    value=val if isinstance(val, (type(None), bool, int, float, str)) else str(val)
                )
        ul_wb.sheets.append(ul_sh)
        xlsx_bytes = write_xlsx_bytes(ul_wb)
        return {
            "v": 2,
            "app": sess.get("callback_app", "solidwriting"),
            "action": sess.get("callback_action", "apply_embedded_chart_update"),
            "payload": {
                "block_id": sess["block_id"],
                "xlsx_base64": base64.b64encode(xlsx_bytes).decode("ascii"),
            },
        }

    def on_bridge_table(self, table_data: dict) -> None:
        win = self._win
        headers = table_data.get("headers") or []
        rows = table_data.get("rows") or []
        if not headers and not rows:
            return
        all_rows = ([list(headers)] + [list(r) for r in rows]) if headers else [list(r) for r in rows]
        title = str(table_data.get("title") or win.t("bridge_name"))
        action = str(table_data.get("action") or "import")

        preview_lines = []
        if headers:
            preview_lines.append(" | ".join(str(h) for h in headers[:5]))
        for sample in rows[:2]:
            preview_lines.append(" | ".join(str(c) for c in sample[:5]))
        preview_text = (
            f"{len(rows)} row(s) x {len(headers) or (len(rows[0]) if rows else 0)} col(s)\n"
            + "\n".join(preview_lines)
        )

        applied_steps: list[int] = []

        def _apply(target: str) -> str:
            if target == "new_sheet":
                win.sheet_model.apply_command_result(
                    win.document.apply(AddSheet(title[:31] or "Meshranium"))
                )
                win._sync_after_doc_change()
                r0, c0 = 0, 0
                applied_steps.append(2)
            elif target == "active_sheet_append":
                sheet = win.document.active_sheet
                max_row = max((coord[0] for coord in sheet.cells), default=-1)
                r0, c0 = (max_row + 1) if max_row >= 0 else 0, 0
                applied_steps.append(1)
            else:
                r0, c0 = win.grid.current_coord()
                applied_steps.append(1)
            edits = [
                (r0 + r_i, c0 + c_i, cell_from_raw(str(val)))
                for r_i, row in enumerate(all_rows)
                for c_i, val in enumerate(row)
            ]
            win.sheet_model.apply_command_result(
                win.document.apply(SetCells(win.document.active_index, edits))
            )
            win.grid.apply_initial_column_widths()
            win.bridge_history.record(title, action, len(rows), len(headers))
            self.refresh_bridge_badge()
            win.show_status(
                win.t("bridge_received_msg").format(title=title, rows=len(rows)), 5000
            )
            return f"Imported {len(rows)} row(s) -> {target.replace('_', ' ')}."

        def _undo() -> bool:
            if not applied_steps:
                return False
            steps = applied_steps.pop()
            undone = False
            for _ in range(steps):
                if win.document.undo():
                    undone = True
            if not undone:
                return False
            win.sheet_model.set_document(win.document, win.document.active_index)
            win._sync_after_doc_change()
            return True

        from solidsheets.ui.meshranium_popup import MeshraniumConsentPopup

        popup = getattr(win, "_meshranium_popup", None)
        if popup is None:
            popup = MeshraniumConsentPopup(win, theme_name=getattr(win, "theme_name", "neutral_light"))
            win._meshranium_popup = popup
        else:
            popup.apply_theme(getattr(win, "theme_name", "neutral_light"))
        default_tgt = str(table_data.get("target") or "new_sheet")
        if default_tgt not in {"new_sheet", "active_sheet_append", "active_cell"}:
            default_tgt = "new_sheet"
        popup.present(
            action=action,
            title=title,
            preview_text=preview_text,
            targets=(
                ("new_sheet", "New Sheet"),
                ("active_sheet_append", "Append to Active Sheet"),
                ("active_cell", "Write at Active Cell (Confirm)"),
            ),
            default_target=default_tgt,
            on_apply=_apply,
            on_undo=_undo,
        )

    def refresh_bridge_badge(self) -> None:
        win = self._win
        if hasattr(win, "start_screen") and hasattr(win.start_screen, "settings_view"):
            running = bool(getattr(win.bridge, "is_running", lambda: False)())
            win.start_screen.settings_view.set_bridge_listening(running)
        return None

    def toggle_bridge(self) -> None:
        win = self._win
        win.bridge_enabled = not bool(win.bridge_enabled)
        win.app_settings.meshranium_enabled = win.bridge_enabled
        win.bridge.start() if win.bridge_enabled else win.bridge.stop()
        win.settings.setValue("meshraniumEnabled", win.bridge_enabled)
        self.refresh_bridge_badge()

    def show_bridge_history(self) -> None:
        win = self._win
        show_bridge_history_dialog(win.bridge_history.recent_first(), win.t, win)

    def select_sheet(self, index: int) -> None:
        win = self._win
        win.sheet_model.set_sheet_index(index)
        win._sync_after_doc_change()
        win.grid.set_freeze_panes(
            win.document.active_sheet.frozen_rows > 0,
            win.document.active_sheet.frozen_cols > 0,
        )

    def add_sheet(self) -> None:
        win = self._win
        win.sheet_model.apply_command_result(win.document.apply(AddSheet(win.t("sheet_default_name"))))
        win._sync_after_doc_change()

    def rename_sheet(self, index: int) -> None:
        win = self._win
        dlg = SheetNameDialog(win.t("sheet_rename"), win.document.sheets[index].name, win)
        if dlg.exec() == SheetNameDialog.DialogCode.Accepted and dlg.sheet_name():
            win.sheet_model.apply_command_result(
                win.document.apply(RenameSheet(index, dlg.sheet_name()))
            )

    def duplicate_sheet(self, index: int) -> None:
        win = self._win
        win.sheet_model.apply_command_result(win.document.apply(DuplicateSheet(index)))

    def delete_sheet(self, index: int) -> None:
        win = self._win
        win.sheet_model.apply_command_result(win.document.apply(DeleteSheet(index)))

    def reorder_sheet(self, from_idx: int, to_idx: int) -> None:
        win = self._win
        win.sheet_model.apply_command_result(win.document.apply(ReorderSheet(from_idx, to_idx)))

    def show_find_replace(self, replace: bool = False) -> None:
        win = self._win
        if win.find_dialog is None:
            win.find_dialog = FindReplaceDialog(lambda: win.document, win.t, win)
            win.find_dialog.navigateToMatch.connect(
                lambda si, r, c: (
                    self.select_sheet(si) if si != win.document.active_index else None,
                    win.grid.go_to_cell(r, c),
                )
            )
            win.find_dialog.matchesChanged.connect(
                lambda si, m, cur: win.sheet_model.set_search_matches(m, cur)
                if si == win.document.active_index
                else None
            )
            win.find_dialog.documentEdited.connect(win.sheet_model.apply_command_result)
        win.find_dialog.open_mode(replace=replace)

    def show_goto(self) -> None:
        win = self._win
        dlg = GoToDialog(win.t, win)
        if dlg.exec() != GoToDialog.DialogCode.Accepted:
            return
        text = dlg.target_text()
        if "!" in text:
            sname, text = text.split("!", 1)
            if (target := win.document.sheet_by_name(sname.strip("'\" "))) is not None:
                self.select_sheet(win.document.sheets.index(target))
        if (coord := parse_a1(text)) is not None:
            win.grid.go_to_cell(*coord)

    def show_filter_dialog(self, col: int) -> None:
        win = self._win
        dlg = FilterDialog(win.t, win)
        if dlg.exec() == FilterDialog.DialogCode.Accepted:
            win.grid.proxy_model.set_column_filter(col, dlg.query(), keep_header_row=True)

    def format_selection_stats(self, rect: Rect | None, count: int, total: float, avg: float) -> str:
        t = self._win.t
        if rect is None:
            return ""
        if rect.cell_count == 1:
            return cell_to_a1(rect.top, rect.left)
        if count > 0:
            return t("status_selection_stats").format(
                rows=rect.row_count, cols=rect.col_count, count=count, sum=f"{total:g}", avg=f"{avg:.4g}"
            )
        return t("status_selection_dims").format(rows=rect.row_count, cols=rect.col_count)

    def apply_conditional_format_to_selection(self, kind: str) -> int:
        """Apply a `data_bar`, `color_scale`, or `icon_set` visual rule to the current selection."""
        win = self._win
        rect = win.grid.selected_rect()
        if rect is None:
            return 0
        norm = rect.normalized()
        return win.sheet_model.apply_visual_rule_to_range(
            norm.top, norm.left, norm.bottom, norm.right, kind
        )

    def insert_pivot_table_from_selection(
        self,
        *,
        row_field: int = 0,
        value_field: int = -1,
        agg: str = "sum",
    ) -> object | None:
        """Build a PivotTable from the active sheet's selected/used table and append a summary sheet."""
        from solidsheets.core.pivot import PivotSpec, build_pivot_table, pivot_to_sheet

        win = self._win
        src = win.document.active_sheet
        used_r, used_c = src.used_bounds()
        if used_r < 2 or used_c < 2:
            return None
        vcol = value_field if value_field >= 0 else (used_c - 1)
        headers = [
            str(src.value_at(0, c) if src.value_at(0, c) is not None else src.raw_at(0, c) or f"Col {c + 1}")
            for c in range(used_c)
        ]
        spec = PivotSpec(
            row_fields=(headers[row_field],),
            col_fields=(),
            value_field=headers[vcol],
            agg=agg,  # type: ignore[arg-type]
        )
        result = build_pivot_table(src, Rect(0, 0, used_r - 1, used_c - 1), spec)
        base = "Pivot"
        name = base
        idx = 2
        existing = {s.name for s in win.document.sheets}
        while name in existing:
            name = f"{base} {idx}"
            idx += 1
        pivot_sheet = pivot_to_sheet(result, name=name)
        win.document.sheets.append(pivot_sheet)
        self.select_sheet(len(win.document.sheets) - 1)
        return pivot_sheet

    def open_conditional_format_dialog(self) -> int:
        from solidsheets.ui.cond_format_dialog import ConditionalFormatDialog

        win = self._win
        dlg = ConditionalFormatDialog(win)
        if dlg.exec() != ConditionalFormatDialog.DialogCode.Accepted:
            return 0
        if dlg.clear_requested:
            win.sheet_model.clear_cell_visuals()
            return 0
        return self.apply_conditional_format_to_selection(dlg.selected_kind())

    def open_sparkline_dialog(self) -> bool:
        from solidsheets.core.selection import parse_a1
        from solidsheets.ui.cell_visuals import SparklineSpec
        from solidsheets.ui.cond_format_dialog import SparklineDialog

        win = self._win
        dlg = SparklineDialog(parent=win)
        if dlg.exec() != SparklineDialog.DialogCode.Accepted:
            return False
        kind, rng_txt, loc_txt = dlg.spec_inputs()
        loc = parse_a1(loc_txt)
        if loc is None:
            return False
        parts = rng_txt.split(":")
        start = parse_a1(parts[0])
        end = parse_a1(parts[1]) if len(parts) == 2 else start
        if start is None or end is None:
            return False
        sh = win.document.active_sheet
        vals: list[float] = []
        for r in range(min(start[0], end[0]), max(start[0], end[0]) + 1):
            for c in range(min(start[1], end[1]), max(start[1], end[1]) + 1):
                v = sh.value_at(r, c)
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    vals.append(float(v))
        if not vals:
            return False
        r0, r1 = min(start[0], end[0]), max(start[0], end[0])
        c0, c1 = min(start[1], end[1]), max(start[1], end[1])
        win.sheet_model.set_cell_visual(
            loc[0],
            loc[1],
            SparklineSpec(
                values=tuple(vals),
                kind=kind,  # type: ignore[arg-type]
                source_range=(r0, c0, r1, c1),
            ),
        )
        return True

    def open_custom_sort_dialog(self) -> int:
        from solidsheets.core.commands import SetCells
        from solidsheets.ui.sort_dialog import CustomSortDialog, _cell_sort_key

        win = self._win
        sh = win.document.active_sheet
        used_r, used_c = sh.used_bounds()
        if used_r < 2 or used_c < 1:
            return 0
        headers = [
            str(sh.value_at(0, c) if sh.value_at(0, c) is not None else sh.raw_at(0, c) or f"Col {c + 1}")
            for c in range(used_c)
        ]
        dlg = CustomSortDialog(headers, win)
        if dlg.exec() != CustomSortDialog.DialogCode.Accepted:
            return 0
        levels = dlg.levels()
        start_r = 1 if dlg.has_header() else 0
        if not levels or used_r <= start_r + 1:
            return 0
        row_indices = list(range(start_r, used_r))
        snapshots = {r: [sh.get(r, c) for c in range(used_c)] for r in row_indices}
        for lvl in reversed(levels):
            if 0 <= lvl.col < used_c:
                row_indices.sort(
                    key=lambda r, col=lvl.col: _cell_sort_key(snapshots[r][col].value),
                    reverse=not lvl.ascending,
                )
        edits = [
            (dest_r, c, cell)
            for dest_r, src_r in enumerate(row_indices, start=start_r)
            for c, cell in enumerate(snapshots[src_r])
        ]
        if edits:
            res = win.document.apply(SetCells(win.document.active_index, edits))
            win.sheet_model.apply_command_result(res)
            win._on_document_mutated()
        return len(row_indices)

    def open_data_validation_dialog(self) -> object | None:
        from solidsheets.ui.pivot_pane import DataValidationDialog

        win = self._win
        dlg = DataValidationDialog(win)
        if dlg.exec() != DataValidationDialog.DialogCode.Accepted:
            return None
        rule = dlg.build_rule()
        rect = win.grid.selected_rect()
        if rect is not None:
            norm = rect.normalized()
            rules = getattr(win.document.active_sheet, "validation_rules", None)
            if rules is None:
                rules = {}
                win.document.active_sheet.validation_rules = rules
            for r in range(norm.top, norm.bottom + 1):
                for c in range(norm.left, norm.right + 1):
                    rules[(r, c)] = rule
        return rule

    def open_pivot_table_dialog(self) -> object | None:
        from solidsheets.core.pivot import build_pivot_table, pivot_to_sheet
        from solidsheets.ui.pivot_pane import PivotTableDialog

        win = self._win
        src = win.document.active_sheet
        used_r, used_c = src.used_bounds()
        if used_r < 2 or used_c < 2:
            return None
        headers = [
            str(src.value_at(0, c) if src.value_at(0, c) is not None else src.raw_at(0, c) or f"Col {c + 1}")
            for c in range(used_c)
        ]
        dlg = PivotTableDialog(headers, win)
        if dlg.exec() != PivotTableDialog.DialogCode.Accepted:
            return None
        spec = dlg.build_spec()
        result = build_pivot_table(src, Rect(0, 0, used_r - 1, used_c - 1), spec)
        base = "Pivot"
        name = base
        idx = 2
        existing = {s.name for s in win.document.sheets}
        while name in existing:
            name = f"{base} {idx}"
            idx += 1
        pivot_sheet = pivot_to_sheet(result, name=name)
        win.document.sheets.append(pivot_sheet)
        self.select_sheet(len(win.document.sheets) - 1)
        return pivot_sheet
