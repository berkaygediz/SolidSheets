"""Decluttered responsive main toolbar with mobile hamburger drawer and 1-click chart menu."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMenu, QToolBar, QToolButton

from solidsheets.ui.actions import ActionRegistry
from solidsheets.ui.icons import chevron_icon, hamburger_icon
from solidsheets.ui.theme import LIGHT, ThemeTokens


class MainToolbar(QToolBar):
    """Primary application toolbar adapted for desktop, tablet, and mobile viewports."""

    def __init__(
        self,
        registry: ActionRegistry,
        translator: Callable[[str], str],
        populate_mobile_menu: Callable[[QMenu], None] | None = None,
        parent=None,
    ) -> None:
        super().__init__(translator("toolbar_main"), parent)
        self.setObjectName("MainToolbar")
        self.setMovable(False)
        self._t = translator

        self.mobile_menu_btn = QToolButton(self)
        self.mobile_menu_btn.setIcon(hamburger_icon(LIGHT.text))
        self.mobile_menu_btn.setAccessibleName(translator("mobile_menu_name"))
        self.mobile_menu_btn.setToolTip(translator("mobile_menu_tooltip"))
        self.mobile_menu_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._mobile_menu = QMenu(self)
        if populate_mobile_menu is not None:
            self._mobile_menu.aboutToShow.connect(lambda: populate_mobile_menu(self._mobile_menu))
        self.mobile_menu_btn.setMenu(self._mobile_menu)
        self._mobile_menu_action = self.addWidget(self.mobile_menu_btn)
        self._mobile_menu_action.setVisible(False)
        self.mobile_menu_btn.setVisible(False)

        for aid in (
            "file.new",
            "file.open",
            "file.save",
            None,
            "edit.undo",
            "edit.redo",
            None,
            "edit.cut",
            "edit.copy",
            "edit.paste",
            None,
            "edit.find",
        ):
            if aid is None:
                self.addSeparator()
            else:
                self.addAction(registry.get(aid))

        self.chart_btn = QToolButton(self)
        self.chart_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.chart_btn.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.chart_btn.setIcon(chevron_icon(LIGHT.text))
        self.chart_btn.setText(translator("charts_menu"))
        self.chart_btn.setAccessibleName(translator("charts_menu"))
        self.chart_btn.setToolTip(translator("quick_chart_tooltip"))
        self.chart_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        chart_menu = QMenu(self)
        for aid in (
            "chart.line",
            "chart.bar",
            "chart.pie",
            "chart.point",
            "chart.histogram",
            "chart.regression",
        ):
            chart_menu.addAction(registry.get(aid))
        chart_menu.addSeparator()
        chart_menu.addAction(registry.get("chart.clear"))
        self.chart_btn.setMenu(chart_menu)
        self.addWidget(self.chart_btn)

        self.addAction(registry.get("tools.stats"))
        self.addAction(registry.get("view.toggle_dock"))
        self.addAction(registry.get("tools.settings"))

        self._desktop_only_actions = [
            registry.get("file.new"),
            registry.get("file.open"),
            registry.get("edit.cut"),
            registry.get("edit.copy"),
            registry.get("edit.paste"),
            registry.get("edit.find"),
            registry.get("tools.stats"),
            registry.get("view.toggle_dock"),
        ]

    def set_tokens(self, tokens: ThemeTokens) -> None:
        self.mobile_menu_btn.setIcon(hamburger_icon(tokens.text))
        self.chart_btn.setIcon(chevron_icon(tokens.text))

    def set_responsive_mode(self, mode: str) -> None:
        """Show hamburger drawer and compact controls on mobile; restore desktop chrome above."""
        is_mobile = mode == "mobile"
        self._mobile_menu_action.setVisible(is_mobile)
        self.mobile_menu_btn.setVisible(is_mobile)
        for act in self._desktop_only_actions:
            act.setVisible(not is_mobile)

    def retranslate(self, translator: Callable[[str], str]) -> None:
        self._t = translator
        self.setWindowTitle(translator("toolbar_main"))
        self.mobile_menu_btn.setAccessibleName(translator("mobile_menu_name"))
        self.mobile_menu_btn.setToolTip(translator("mobile_menu_tooltip"))
        self.chart_btn.setText(translator("charts_menu"))
        self.chart_btn.setAccessibleName(translator("charts_menu"))
        self.chart_btn.setToolTip(translator("quick_chart_tooltip"))
