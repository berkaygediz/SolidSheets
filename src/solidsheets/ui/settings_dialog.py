"""Standalone modal SettingsDialog wrapping the layout-consistent SettingsView."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QVBoxLayout

from solidsheets.core.settings import AppSettings
from solidsheets.mcp.live_ipc import LIVE_MCP_ENDPOINT
from solidsheets.ui.settings_view import SettingsView
from solidsheets.ui.shortcuts import strip_mnemonic
from solidsheets.ui.theme import ThemeTokens, resolve_theme_tokens
from solidsheets.ui.window_utils import position_dialog_in_parent

_COMPACT_BREAKPOINT = 640


class SettingsDialog(QDialog):
    """Modal wrapper around SettingsView keeping full backwards-compatible attributes."""

    settingsApplied = Signal(object)

    def __init__(
        self,
        current: AppSettings,
        translator: Callable[[str], str],
        bridge_endpoint: str,
        on_clear_bridge_history: Callable[[], None],
        mcp_endpoint: str = LIVE_MCP_ENDPOINT,
        on_view_bridge_history: Callable[[], None] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._t = translator
        self._tokens: ThemeTokens = resolve_theme_tokens(current.normalized().theme)
        self.setWindowTitle(strip_mnemonic(translator("settings_title")).rstrip("."))
        self.setMinimumSize(360, 440)
        self.resize(840, 580)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 8)
        root.setSpacing(6)

        self.view = SettingsView(
            current=current,
            translator=translator,
            bridge_endpoint=bridge_endpoint,
            on_clear_bridge_history=on_clear_bridge_history,
            mcp_endpoint=mcp_endpoint,
            on_view_bridge_history=on_view_bridge_history,
            tokens=self._tokens,
            live_apply=False,
            embedded=False,
            parent=self,
        )
        listening = bool(
            parent is not None
            and getattr(getattr(parent, "bridge", None), "is_running", lambda: False)()
        )
        self.view.set_bridge_listening(listening)
        root.addWidget(self.view, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Apply
            | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.RestoreDefaults,
            self,
        )
        buttons.setContentsMargins(12, 0, 12, 0)
        buttons.accepted.connect(self._on_ok)
        buttons.rejected.connect(self.reject)
        if (apply_btn := buttons.button(QDialogButtonBox.StandardButton.Apply)) is not None:
            apply_btn.clicked.connect(self._emit_apply)
        if (reset_btn := buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults)) is not None:
            reset_btn.clicked.connect(self.view.restore_defaults)
        root.addWidget(buttons)

        # Forward legacy attributes cleanly so existing tests & callers work untouched.
        for attr in (
            "theme_combo",
            "density_combo",
            "font_spin",
            "col_w_spin",
            "chk_grid",
            "chk_alt",
            "chk_zero",
            "chk_smooth",
            "chk_anim",
            "chk_theme_grid",
            "lang_combo",
            "dec_combo",
            "dec_places_combo",
            "enter_combo",
            "autosave_spin",
            "chk_recalc",
            "cache_spin",
            "chunk_spin",
            "undo_spin",
            "chart_sort_combo",
            "chart_hist_spin",
            "chart_h_spin",
            "chart_lw_spin",
            "chk_chart_pts",
            "chk_chart_range",
            "chk_bridge",
            "chk_mcp_live",
            "clear_hist_btn",
            "view_hist_btn",
            "mcp_box",
            "copy_mcp_btn",
            "copy_mcp_guide_btn",
            "cli_lbl",
        ):
            setattr(self, attr, getattr(self.view, attr))

        self.view.set_compact(self.width() < _COMPACT_BREAKPOINT)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        position_dialog_in_parent(self)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.view.set_compact(self.width() < _COMPACT_BREAKPOINT)

    def load_from(self, s: AppSettings) -> None:
        self.view.load_from(s)

    def to_settings(self) -> AppSettings:
        return self.view.to_settings()

    def set_bridge_listening(self, listening: bool) -> None:
        self.view.set_bridge_listening(listening)

    def set_tokens(self, tokens: ThemeTokens) -> None:
        self._tokens = tokens
        self.view.set_tokens(tokens)

    def retranslate(self, translator: Callable[[str], str]) -> None:
        self._t = translator
        self.setWindowTitle(strip_mnemonic(translator("settings_title")).rstrip("."))
        self.view.retranslate(translator)

    def _restore_defaults(self) -> None:
        self.view.restore_defaults()

    def _emit_apply(self) -> None:
        self.settingsApplied.emit(self.view.to_settings())

    def _on_ok(self) -> None:
        self._emit_apply()
        self.accept()
