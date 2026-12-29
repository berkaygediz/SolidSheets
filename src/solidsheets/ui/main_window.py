"""MainWindow: thin composition wiring Document, FormulaEngine, SheetView, and docks."""

from __future__ import annotations

import os

from PySide6.QtCore import QSettings, Signal
from PySide6.QtWidgets import (
    QMainWindow,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from solidsheets.bridge import BridgeHistory, SolidSheetsMeshraniumBridge
from solidsheets.core.commands import SetFormat
from solidsheets.core.document import Document
from solidsheets.core.formula import FormulaEngine
from solidsheets.locales import load_locale
from solidsheets.model import SheetModel
from solidsheets.ui.action_wiring import register_window_actions
from solidsheets.ui.actions import ActionRegistry
from solidsheets.ui.chart_controller import execute_chart_command
from solidsheets.ui.command_palette import CommandPaletteDialog
from solidsheets.ui.find_replace import FindReplaceDialog
from solidsheets.ui.formatting_bar import FormattingBar
from solidsheets.ui.formula_bar import FormulaBar
from solidsheets.ui.formula_presets import build_fx_presets
from solidsheets.ui.graph_dock import GraphDock
from solidsheets.ui.io_controller import IoController
from solidsheets.ui.live_mcp import LiveMcpController
from solidsheets.ui.menus import MenuController
from solidsheets.ui.responsive import ResponsiveController
from solidsheets.ui.ribbon import SolidSheetsRibbon
from solidsheets.ui.session_controller import SessionController
from solidsheets.ui.sheet_tabs import SheetTabsBar
from solidsheets.ui.sheet_view import SheetView
from solidsheets.ui.start_screen import StartScreenView, build_template_document
from solidsheets.ui.theme import resolve_theme_tokens
from solidsheets.ui.toolbar import MainToolbar


class _WorkspaceHost(QWidget):
    """Host widget keeping SheetView at full size beneath the slide-over Charts drawer."""

    resized = Signal()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.resized.emit()


class MainWindow(QMainWindow):
    """Top-level desktop window composing the SolidSheets workspace."""

    def __init__(self, show_start: bool = False) -> None:
        super().__init__()
        self.settings = QSettings("BerkayGediz", "SolidSheets")
        self.app_settings = SessionController.load_app_settings(self.settings)
        self.language_tag = self.app_settings.language
        self.strings = load_locale(self.language_tag)
        self.theme_name = self.app_settings.theme
        self._tokens = resolve_theme_tokens(self.theme_name)
        self._has_open_document = not show_start
        self.setMinimumSize(320, 480)
        geom = self.settings.value("windowGeometry")
        self.restoreGeometry(geom) if geom is not None else self.resize(1280, 820)

        self.document = Document(
            max_undo_steps=self.app_settings.max_undo_steps,
            auto_recalculate=self.app_settings.auto_recalculate,
        )
        self.formula_engine = FormulaEngine.for_document(self.document)
        self.sheet_model = SheetModel(self.document, 0, self._tokens, self)
        self.grid = SheetView(self.sheet_model, self._tokens, self.t, self)
        self.formula_bar = FormulaBar(self.t, self)
        self.sheet_tabs = SheetTabsBar(self.t, self)
        self._build_central_and_status()
        self.bridge = SolidSheetsMeshraniumBridge(self)
        self.live_mcp = LiveMcpController(self)
        self.bridge_history = BridgeHistory()
        self.bridge_enabled = self.app_settings.meshranium_enabled
        self.find_dialog: FindReplaceDialog | None = None
        self.session = SessionController(self)
        self.responsive = ResponsiveController(self)

        self.registry = ActionRegistry(self, self.t)
        register_window_actions(self)
        self.menus = MenuController(self.menuBar(), self.registry, self.t)
        self.main_toolbar = MainToolbar(
            self.registry, self.t, self.menus.populate_mobile_menu, self,
        )
        self.fmt_toolbar = FormattingBar(
            self.registry, self.t, lambda nf: self.apply_format(number_format=nf),
            lambda fg: self.apply_format(fg_color=fg), lambda bg: self.apply_format(bg_color=bg),
            self._tokens, self,
        )
        self.addToolBar(self.main_toolbar)
        self.addToolBarBreak()
        self.addToolBar(self.fmt_toolbar)
        self.main_toolbar.setVisible(False)
        self.fmt_toolbar.setVisible(False)
        self.menuBar().setVisible(False)

        self.ribbon = SolidSheetsRibbon(
            self.registry, self.t, self._tokens, self.menus.populate_mobile_menu, self._editor_page
        )
        self._editor_layout.insertWidget(0, self.ribbon, 0)
        self.mobile_header = self.ribbon.mobile_header
        self.mobile_home_btn = self.ribbon.mobile_home_btn
        self.mobile_title_lbl = self.ribbon.mobile_title_lbl
        self.mobile_cmd_btn = self.ribbon.mobile_cmd_btn
        self.mobile_more_btn = self.ribbon.mobile_more_btn
        self._mobile_overflow_menu = self.ribbon.mobile_overflow_menu
        self.ribbon.fileClicked.connect(lambda: self.open_start_screen("home"))
        self.ribbon.infoClicked.connect(lambda: self.open_start_screen("info"))
        self.ribbon.printClicked.connect(lambda: self.open_start_screen("print"))
        self.ribbon.exportClicked.connect(lambda: self.open_start_screen("export"))
        self.ribbon.optionsClicked.connect(lambda: self.open_start_screen("options"))
        self.ribbon.meshraniumOptionsClicked.connect(lambda: self.session.open_settings_dialog("meshranium"))
        self.ribbon.commandPaletteClicked.connect(self.show_command_palette)
        self.ribbon.chartsToggleClicked.connect(self.graph_dock.toggle_drawer)
        self.ribbon.formulaPresetRequested.connect(self._apply_formula_preset)
        self.ribbon.fxPopupRequested.connect(self.formula_bar.fx_btn.click)
        self.ribbon.numberFormatChanged.connect(lambda nf: self.apply_format(number_format=nf, custom_num_fmt=None))
        self.ribbon.fgColorChanged.connect(lambda fg: self.apply_format(fg_color=fg))
        self.ribbon.bgColorChanged.connect(lambda bg: self.apply_format(bg_color=bg))
        self.ribbon.fontFamilyChanged.connect(lambda fam: self.apply_format(font_family=fam))
        self.ribbon.fontSizeChanged.connect(lambda sz: self.apply_format(font_size=sz))
        self.ribbon.bordersRequested.connect(self.grid.apply_borders_preset)
        self.ribbon.mergeToggleRequested.connect(self.grid.toggle_merge_selection)
        self.ribbon.wrapTextToggled.connect(lambda on: self.apply_format(wrap_text=on))

        self.start_screen.settingsChanged.connect(self.session.apply_settings)
        self.start_screen.rail_autosave_sw.toggled.connect(self._on_rail_autosave_toggled)
        self.start_screen.settings_view._endpoint = self.bridge.endpoint
        self.start_screen.settings_view._on_clear_history = lambda: (
            self.bridge_history.clear(),
            self.session.refresh_bridge_badge(),
        )
        self.start_screen.settings_view._on_view_history = self.session.show_bridge_history
        self.start_screen.settings_view.view_hist_btn.clicked.connect(self.session.show_bridge_history)

        self.io = IoController(
            self, self.settings, self.t, self.sheet_tabs.progress_bar, self.sheet_tabs.cancel_io_btn,
            self.show_status,
        )
        raw_pinned = self.settings.value("pinned_recent_files", [])
        self._pinned_recent_files: set[str] = set(raw_pinned) if isinstance(raw_pinned, list) else set()
        self.document.recent_files = self.io.load_recent_files()
        self.menus.update_recent_files(self.document.recent_files, self.open_file)
        self._wire_signals()
        self.session.apply_settings(self.app_settings)
        self.session.apply_layout_direction()
        self._sync_after_doc_change()
        self.start_screen.sync_document_state(
            self._has_open_document, self.document.recent_files, self._pinned_recent_files
        )
        if show_start:
            self.open_start_screen("home")
        else:
            self.close_start_screen()
        self.responsive.update_for_width(self.width())
        self.graph_dock.set_open(False, animate=False)
        if self.bridge_enabled:
            self.bridge.start()
        if self.app_settings.mcp_live_enabled:
            self.live_mcp.start()
        self.session.refresh_bridge_badge()

    def t(self, key: str) -> str:
        return self.strings.get(key, key)

    def show_status(self, message: str, timeout_ms: int = 0) -> None:
        """Display status text in the unified bottom bar and keep QStatusBar synced silently."""
        self.sheet_tabs.show_status_message(message, timeout_ms)
        self.statusBar().showMessage(message, timeout_ms)

    def _build_central_and_status(self) -> None:
        self._root_stack = QStackedWidget(self)
        self.start_screen = StartScreenView(
            self.t,
            self._tokens,
            current_settings=self.app_settings,
            parent=self._root_stack,
        )
        self.start_screen.templateSelected.connect(self._open_template)
        self.start_screen.openFileRequested.connect(self.open_dialog)
        self.start_screen.openRecentRequested.connect(self.open_file)
        self.start_screen.togglePinRecentRequested.connect(self._toggle_pin_recent_file)
        self.start_screen.removeRecentRequested.connect(self._remove_recent_file)
        self.start_screen.clearRecentsRequested.connect(self._clear_recent_files)
        self.start_screen.backRequested.connect(self.close_start_screen)
        self.start_screen.saveRequested.connect(lambda: self.save_document(False))
        self.start_screen.saveAsRequested.connect(lambda: self.save_document(True))
        self.start_screen.printRequested.connect(lambda: self.open_start_screen("print"))
        self.start_screen.directPrintRequested.connect(
            lambda opts: self.io.print_direct(self.document, self._tokens, opts)
        )
        self.start_screen.savePdfRequested.connect(
            lambda opts: self.io.export_pdf_with_options(self.document, self._tokens, opts)
        )
        self.start_screen.exportFormatRequested.connect(
            lambda fmt: self.io.export_format(self.document, fmt, self._tokens)
        )
        self.start_screen.closeWorkbookRequested.connect(self.close_workbook)
        self.start_screen.settingsRequested.connect(lambda: self.start_screen.select_page("options"))
        self.start_screen.shortcutsRequested.connect(lambda: self.registry.get("help.shortcuts").trigger())
        self.start_screen.recoverDocumentRequested.connect(self._open_recovered_document)

        self._editor_page = QWidget(self._root_stack)
        self._editor_layout = QVBoxLayout(self._editor_page)
        self._editor_layout.setContentsMargins(0, 0, 0, 0)
        self._editor_layout.setSpacing(0)

        self._workspace_host = _WorkspaceHost(self._editor_page)
        host_layout = QVBoxLayout(self._workspace_host)
        host_layout.setContentsMargins(0, 0, 0, 0)
        host_layout.setSpacing(0)
        host_layout.addWidget(self.grid)

        self.graph_dock = GraphDock(self.t, self._workspace_host)
        self._workspace_host.resized.connect(self.graph_dock.sync_host_geometry)

        self._editor_layout.addWidget(self.formula_bar, 0)
        self._editor_layout.addWidget(self._workspace_host, 1)
        self._editor_layout.addWidget(self.sheet_tabs, 0)

        self._root_stack.addWidget(self.start_screen)
        self._root_stack.addWidget(self._editor_page)
        self._root_stack.setCurrentWidget(self._editor_page)
        self.setCentralWidget(self._root_stack)
        self.statusBar().hide()
        self.status_stats = self.sheet_tabs.stats_label
        self.progress_bar = self.sheet_tabs.progress_bar
        self.cancel_io_btn = self.sheet_tabs.cancel_io_btn
        self.show_status(self.t("status_ready"))

    def _on_view_mode_changed(self, mode_id: str) -> None:
        if mode_id == "page_layout":
            self.open_start_screen("print")
        elif mode_id == "page_break":
            self.show_status(self.t("view_mode_page_break"), 2500)
        else:
            self.show_status(self.t("status_ready"))

    def _on_rail_autosave_toggled(self, enabled: bool) -> None:
        self.app_settings.autosave_minutes = 5 if enabled else 0
        self.session.apply_settings(self.app_settings)

    def _apply_formula_preset(self, func_name: str) -> None:
        presets = build_fx_presets(*self.session.get_fx_context())
        match = next((p for p in presets if p.name.upper() == func_name.upper()), None)
        if match is not None and match.formula:
            if match.target_row is not None and match.target_col is not None:
                self.grid.set_raw_text(match.target_row, match.target_col, match.formula)
                self.grid.go_to_cell(match.target_row, match.target_col)
                return
            row, col = self.grid.current_coord()
            if not match.formula.endswith("("):
                self.grid.set_raw_text(row, col, match.formula)
                self.grid.go_to_cell(row, col)
                return
            self.formula_bar.editor.setFocus()
            self.formula_bar.editor.setPlainText(match.formula)
            return
        self.formula_bar.editor.setFocus()
        self.formula_bar.editor.setPlainText(f"={func_name.upper()}(")

    @property
    def has_open_document(self) -> bool:
        return self._has_open_document

    def is_start_screen_active(self) -> bool:
        return self._root_stack.currentWidget() is self.start_screen

    def open_start_screen(self, page: str = "home") -> None:
        self.start_screen.update_info(self.document)
        self.start_screen.sync_document_state(
            self._has_open_document, self.document.recent_files, self._pinned_recent_files
        )
        self.start_screen.select_page(page)
        self._root_stack.setCurrentWidget(self.start_screen)
        if hasattr(self, "responsive"):
            self.responsive.update_for_width(self.width())
        self._update_title()

    def close_start_screen(self) -> None:
        if not self._has_open_document:
            self.open_start_screen("home")
            return
        self._root_stack.setCurrentWidget(self._editor_page)
        if hasattr(self, "responsive"):
            self.responsive.update_for_width(self.width())
        self._update_title()

    def close_workbook(self) -> None:
        if not self._has_open_document:
            return
        if not self.io.confirm_discard(self.document):
            return
        self._set_document(Document())
        self._has_open_document = False
        self.open_start_screen("home")

    def _open_recovered_document(self, doc: Document) -> None:
        if self._has_open_document and not self.io.confirm_discard(self.document):
            return
        self._set_document(doc)
        self._has_open_document = True
        self.close_start_screen()

    def _open_template(self, template_id: str) -> None:
        if self._has_open_document and not self.io.confirm_discard(self.document):
            return
        doc = build_template_document(template_id)
        self._set_document(doc)
        self._has_open_document = True
        self.close_start_screen()

    def _toggle_pin_recent_file(self, path: str) -> None:
        if path in self._pinned_recent_files:
            self._pinned_recent_files.remove(path)
        else:
            self._pinned_recent_files.add(path)
        self.settings.setValue("pinned_recent_files", sorted(self._pinned_recent_files))
        self.start_screen.sync_document_state(
            self._has_open_document, self.document.recent_files, self._pinned_recent_files
        )

    def _remove_recent_file(self, path: str) -> None:
        self._pinned_recent_files.discard(path)
        self.settings.setValue("pinned_recent_files", sorted(self._pinned_recent_files))
        self.document.recent_files = [p for p in self.document.recent_files if p != path]
        self.io.save_recent_files(self.document.recent_files)
        self.menus.update_recent_files(self.document.recent_files, self.open_file)
        self.start_screen.sync_document_state(
            self._has_open_document, self.document.recent_files, self._pinned_recent_files
        )

    def _clear_recent_files(self) -> None:
        kept = [p for p in self.document.recent_files if p in self._pinned_recent_files]
        self.document.recent_files = kept
        self.io.save_recent_files(kept)
        self.menus.update_recent_files(kept, self.open_file)
        self.start_screen.sync_document_state(
            self._has_open_document, kept, self._pinned_recent_files
        )

    def _wire_signals(self) -> None:
        self.grid.currentCoordChanged.connect(self._on_coord_changed)
        self.grid.selectionStatsChanged.connect(
            lambda rect, cnt, tot, avg: self.status_stats.setText(
                self.session.format_selection_stats(rect, cnt, tot, avg)
            )
        )
        self.grid.filterRequested.connect(self.session.show_filter_dialog)
        self.grid.chartRequested.connect(self.run_chart)
        self.grid.statsRequested.connect(self.session.open_stats_dialog)
        self.grid.zoomRequested.connect(self.session.zoom)
        self.graph_dock.chartRequested.connect(self.run_chart)
        self.sheet_model.documentMutated.connect(self._on_document_mutated)
        self.formula_bar.formulaCommitted.connect(
            lambda raw: (
                self.grid.set_formula_preview(""),
                self.grid.set_raw_text(*self.grid.current_coord(), raw),
                self.grid.setFocus(),
            )
        )
        self.formula_bar.formulaTextChanged.connect(
            lambda txt: self.grid.set_formula_preview(
                txt if (self.formula_bar.editor.hasFocus() or (self.formula_bar._overlay_editor is not None and self.formula_bar._overlay_editor.hasFocus())) else ""
            )
        )
        self.grid.set_formula_point_bridge(
            self.formula_bar.is_point_mode_active,
            self.formula_bar.insert_point_reference,
        )
        self.grid.inlineFormulaChanged.connect(
            lambda txt: (
                self.formula_bar.editor.blockSignals(True),
                self.formula_bar.editor.setPlainText(txt),
                self.formula_bar.editor.blockSignals(False),
            )
        )
        self.formula_bar.jumpRequested.connect(self.grid.go_to_cell)
        self.formula_bar.set_context_provider(self.session.get_fx_context)
        self.formula_bar.allFormulasRequested.connect(self.session.open_formula_reference)
        self.sheet_tabs.sheetSelected.connect(self.session.select_sheet)
        self.sheet_tabs.addRequested.connect(self.session.add_sheet)
        self.sheet_tabs.renameRequested.connect(self.session.rename_sheet)
        self.sheet_tabs.duplicateRequested.connect(self.session.duplicate_sheet)
        self.sheet_tabs.deleteRequested.connect(self.session.delete_sheet)
        self.sheet_tabs.reorderRequested.connect(self.session.reorder_sheet)
        self.sheet_tabs.zoomChanged.connect(self.session.set_zoom_percent)
        self.sheet_tabs.viewModeChanged.connect(self._on_view_mode_changed)
        self.bridge.table_received.connect(self.session.on_bridge_table)
        self.bridge.embedded_chart_requested.connect(
            self.session.on_embedded_chart_requested
        )

    def _set_document(self, doc: Document) -> None:
        recent = list(self.document.recent_files)
        doc.max_undo_steps = self.app_settings.max_undo_steps
        doc.auto_recalculate = self.app_settings.auto_recalculate
        self.document, self.document.recent_files = doc, recent
        if doc.path:
            self.document.record_recent(doc.path)
            self.io.save_recent_files(self.document.recent_files)
        self.formula_engine = FormulaEngine.for_document(self.document)
        self.formula_engine.recalculate_document()
        self.sheet_model.set_document(self.document, self.document.active_index)
        self.grid.apply_initial_column_widths()
        self.grid.set_freeze_panes(doc.active_sheet.frozen_rows > 0, doc.active_sheet.frozen_cols > 0)
        self.menus.update_recent_files(self.document.recent_files, self.open_file)
        self._sync_after_doc_change()
        self.grid.horizontalScrollBar().setValue(0)
        self.grid.verticalScrollBar().setValue(0)
        self.grid.go_to_cell(0, 0)

    def new_document(self) -> None:
        if self.io.confirm_discard(self.document):
            self._set_document(Document())
            self.show_status(self.t("status_new"), 3000)

    def open_dialog(self) -> None:
        if self.io.confirm_discard(self.document):
            self.io.open_dialog(self._on_file_loaded)

    def open_file(self, path: str) -> None:
        if self.io.confirm_discard(self.document):
            self.io.open_path(path, self._on_file_loaded)

    def _on_file_loaded(self, doc: Document) -> None:
        self._set_document(doc)
        self._has_open_document = True
        self.close_start_screen()
        if doc.path:
            self.show_status(self.t("status_opened").format(name=os.path.basename(doc.path)), 4000)

    def save_document(self, save_as: bool = False) -> None:
        def _after(path: str) -> None:
            self.document.path, self.document.dirty = path, False
            self.document.record_recent(path)
            self.io.save_recent_files(self.document.recent_files)
            self.menus.update_recent_files(self.document.recent_files, self.open_file)
            self._update_title()
            self.show_status(self.t("status_saved").format(name=os.path.basename(path)), 4000)

        self.io.save_document(self.document, save_as, _after)

    def undo(self) -> None:
        self.sheet_model.apply_command_result(self.document.undo())
        self._sync_after_doc_change()

    def redo(self) -> None:
        self.sheet_model.apply_command_result(self.document.redo())
        self._sync_after_doc_change()

    def _action_opt(self, action_id: str):
        try:
            return self.registry.get(action_id)
        except KeyError:
            return None

    def _on_coord_changed(self, row: int, col: int) -> None:
        sheet = self.document.active_sheet
        pending_fmt = getattr(self, "_format_painter_fmt", None)
        if pending_fmt is not None and not getattr(self, "_format_painter_arming", False):
            self._format_painter_fmt = None
            if (fp := self._action_opt("fmt.format_painter")) is not None:
                fp.setChecked(False)
            self.apply_format(
                bold=pending_fmt.bold,
                italic=pending_fmt.italic,
                underline=pending_fmt.underline,
                strikethrough=pending_fmt.strikethrough,
                align=pending_fmt.align,
                v_align=pending_fmt.v_align,
                fg_color=pending_fmt.fg_color,
                bg_color=pending_fmt.bg_color,
                font_family=pending_fmt.font_family,
                font_size=pending_fmt.font_size,
                number_format=pending_fmt.number_format,
                custom_num_fmt=pending_fmt.custom_num_fmt,
                wrap_text=pending_fmt.wrap_text,
            )
        fmt = sheet.format_at(row, col)
        self.formula_bar.set_cell(row, col, sheet.raw_at(row, col))
        self.fmt_toolbar.sync_from_cell(fmt, self.registry)
        self.ribbon.sync_from_cell(
            fmt,
            default_font_family=self.grid.font().family() or "Carlito",
            default_font_size=float(self.app_settings.font_size),
            is_merged=(sheet.merge_at(row, col) is not None),
        )
        note = sheet.cell_comments.get((row, col))
        if note:
            self.show_status(f"Note: {note}", 4000)

    def _on_document_mutated(self) -> None:
        self._update_title()
        self.registry.get("edit.undo").setEnabled(self.document.can_undo)
        self.registry.get("edit.redo").setEnabled(self.document.can_redo)
        self.sheet_tabs.sync_from_document(self.document)
        self._on_coord_changed(*self.grid.current_coord())

    def _sync_after_doc_change(self) -> None:
        self._on_document_mutated()
        sh = self.document.active_sheet
        self.registry.get("view.freeze_row").setChecked(sh.frozen_rows > 0)
        self.registry.get("view.freeze_col").setChecked(sh.frozen_cols > 0)
        if (sf := self._action_opt("view.show_formulas")) is not None:
            sf.setChecked(bool(sh.show_formulas))
        if (ps := self._action_opt("review.protect_sheet")) is not None:
            ps.setChecked(bool(sh.protected))

    def toggle_format_flag(self, attr: str) -> None:
        r, c = self.grid.current_coord()
        self.apply_format(**{attr: not getattr(self.document.active_sheet.format_at(r, c), attr)})

    def apply_format(self, **changes: object) -> None:
        if self.document.active_sheet.protected:
            self.show_status("Sheet is protected. Unprotect on Review tab to edit.", 3000)
            self._on_coord_changed(*self.grid.current_coord())
            return
        if (rect := self.grid.selected_rect()) is not None:
            self.sheet_model.apply_command_result(self.document.apply(SetFormat(self.document.active_index, rect, changes)))

    def toggle_format_painter(self) -> None:
        armed = self.registry.get("fmt.format_painter").isChecked()
        if armed:
            r, c = self.grid.current_coord()
            self._format_painter_arming = True
            self._format_painter_fmt = self.document.active_sheet.format_at(r, c)
            self._format_painter_arming = False
            self.show_status("Format Painter active: click a cell to apply format.", 3000)
        else:
            self._format_painter_fmt = None

    def step_decimals(self, delta: int) -> None:
        r, c = self.grid.current_coord()
        fmt = self.document.active_sheet.format_at(r, c)
        cur = 0
        if fmt.custom_num_fmt and fmt.custom_num_fmt.startswith("#,##0."):
            cur = len(fmt.custom_num_fmt) - 6
        elif fmt.number_format == "decimal2":
            cur = 2
        elif fmt.number_format == "currency":
            cur = 2
        elif fmt.number_format == "percent":
            cur = 1
        elif fmt.number_format == "integer":
            cur = 0
        else:
            val = self.document.active_sheet.value_at(r, c)
            if isinstance(val, float) and not val.is_integer():
                frac = str(val).split(".", 1)[1]
                cur = min(6, len(frac))
        nxt = max(0, min(6, cur + delta))
        custom = "#,##0" if nxt == 0 else "#,##0." + ("0" * nxt)
        self.apply_format(custom_num_fmt=custom)

    def apply_cell_style(self, preset: str) -> None:
        t = self._tokens
        if preset == "good":
            self.apply_format(bg_color=t.style_good_bg, fg_color=t.style_good_fg)
        elif preset == "bad":
            self.apply_format(bg_color=t.style_bad_bg, fg_color=t.style_bad_fg)
        elif preset == "neutral":
            self.apply_format(bg_color=t.style_neutral_bg, fg_color=t.style_neutral_fg)
        else:
            self.apply_format(bg_color=None, fg_color=None, bold=False, italic=False, underline=False, strikethrough=False)

    def toggle_freeze(self) -> None:
        self.grid.set_freeze_panes(self.registry.get("view.freeze_row").isChecked(), self.registry.get("view.freeze_col").isChecked())

    def freeze_panes_at_active(self) -> None:
        self.grid.freeze_at_active_cell()
        self._sync_after_doc_change()

    def unfreeze_panes(self) -> None:
        self.grid.set_freeze_panes(False, False)
        self._sync_after_doc_change()

    def toggle_show_formulas(self) -> None:
        sh = self.document.active_sheet
        sh.show_formulas = not sh.show_formulas
        if (sf := self._action_opt("view.show_formulas")) is not None:
            sf.setChecked(sh.show_formulas)
        self.sheet_model.clear_view_cache()
        self.grid.viewport().update()

    def edit_cell_note(self) -> None:
        from PySide6.QtWidgets import QInputDialog

        r, c = self.grid.current_coord()
        sh = self.document.active_sheet
        existing = sh.cell_comments.get((r, c), "")
        text, ok = QInputDialog.getMultiLineText(
            self,
            "Cell Note",
            "Enter note (leave empty to remove):",
            existing,
        )
        if not ok:
            return
        cleaned = text.strip()
        if cleaned:
            sh.cell_comments[(r, c)] = cleaned
        else:
            sh.cell_comments.pop((r, c), None)
        self.document.dirty = True
        self._update_title()
        self.grid.viewport().update()

    def toggle_protect_sheet(self) -> None:
        sh = self.document.active_sheet
        sh.protected = not sh.protected
        if (ps := self._action_opt("review.protect_sheet")) is not None:
            ps.setChecked(sh.protected)
        self.show_status("Sheet protected (read-only formatting)." if sh.protected else "Sheet unprotected.", 3000)

    def show_command_palette(self) -> None:
        CommandPaletteDialog(self.registry, self.t, self).exec()

    def run_chart(self, command: str) -> None:
        execute_chart_command(self, command)

    def retranslate(self) -> None:
        self.registry.set_translator(self.t)
        self.registry.retranslate()
        self.menus.retranslate(self.t)
        self.menus.update_recent_files(self.document.recent_files, self.open_file)
        self.main_toolbar.retranslate(self.t)
        self.fmt_toolbar.retranslate(self.t)
        self.ribbon.retranslate(self.t)
        self.formula_bar.retranslate(self.t)
        self.sheet_tabs.retranslate(self.t)
        self.graph_dock.retranslate(self.t)
        self.grid.set_translator(self.t)
        self.io.set_translator(self.t)
        self.start_screen.retranslate(self.t)
        self.cancel_io_btn.setText(self.t("cancel"))
        self.show_status(self.t("status_ready"))
        if self.find_dialog is not None:
            self.find_dialog.retranslate(self.t)
        self.session.refresh_bridge_badge()
        self._update_title()

    def _update_title(self) -> None:
        if self.is_start_screen_active() and not self._has_open_document:
            self.setWindowTitle("SolidSheets")
            self.ribbon.set_title("SolidSheets")
            return
        name = os.path.basename(self.document.path) if self.document.path else self.t("new")
        title = f"{'*' if self.document.dirty else ''}{name}"
        self.setWindowTitle(f"{title} - SolidSheets")
        self.ribbon.set_title(title)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if hasattr(self, "responsive"):
            self.responsive.update_for_width(self.width())
        popup = getattr(self, "_meshranium_popup", None)
        if popup is not None and popup.isVisible():
            popup.reposition()

    def closeEvent(self, event) -> None:  # noqa: N802
        self.settings.setValue("windowGeometry", self.saveGeometry())
        if not self.io.confirm_discard(self.document):
            event.ignore()
            return
        self.session.stop_timers()
        self.bridge.stop()
        self.live_mcp.stop()
        event.accept()
