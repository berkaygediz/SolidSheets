"""Menu bar builder and mobile drawer adapter driven by ActionRegistry and locale keys."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QMenuBar

from solidsheets.ui.actions import ActionRegistry


class MenuController:
    """Constructs and retranslates the seven top-level menus and mobile drawer mirror."""

    def __init__(
        self,
        menu_bar: QMenuBar,
        registry: ActionRegistry,
        translator: Callable[[str], str],
    ) -> None:
        self._bar = menu_bar
        self._reg = registry
        self._t = translator
        self._menus: list[tuple[QMenu, str]] = []
        self._top_menus: list[QMenu] = []
        self.recent_menu: QMenu | None = None
        self._build()

    def _add_menu(self, key: str) -> QMenu:
        menu = self._bar.addMenu(self._t(key))
        self._menus.append((menu, key))
        self._top_menus.append(menu)
        return menu

    def _build(self) -> None:
        g = self._reg.get

        file_m = self._add_menu("menu_file")
        for aid in ("file.new", "file.open"):
            file_m.addAction(g(aid))
        self.recent_menu = file_m.addMenu(self._t("recent_files"))
        self._menus.append((self.recent_menu, "recent_files"))
        for aid in ("file.save", "file.save_as"):
            file_m.addAction(g(aid))
        file_m.addSeparator()
        for aid in (
            "file.export_csv",
            "file.export_xlsx",
            "file.export_json",
            "file.export_markdown",
            "file.export_pdf",
        ):
            file_m.addAction(g(aid))
        file_m.addSeparator()
        file_m.addAction(g("file.print_preview"))
        file_m.addSeparator()
        file_m.addAction(g("file.exit"))

        edit_m = self._add_menu("menu_edit")
        for aid in ("edit.undo", "edit.redo"):
            edit_m.addAction(g(aid))
        edit_m.addSeparator()
        for aid in ("edit.cut", "edit.copy", "edit.paste", "edit.paste_values"):
            edit_m.addAction(g(aid))
        edit_m.addSeparator()
        for aid in ("edit.fill_down", "edit.fill_right", "edit.clear_contents", "edit.clear_format"):
            edit_m.addAction(g(aid))
        edit_m.addSeparator()
        for aid in ("edit.select_all", "edit.select_row", "edit.select_col", "edit.select_used"):
            edit_m.addAction(g(aid))
        edit_m.addSeparator()
        for aid in ("edit.find", "edit.replace", "edit.goto"):
            edit_m.addAction(g(aid))

        view_m = self._add_menu("menu_view")
        for aid in ("view.toggle_dock", "view.freeze_row", "view.freeze_col", "view.cycle_theme"):
            view_m.addAction(g(aid))
        view_m.addSeparator()
        view_m.addAction(g("view.zoom_in"))
        view_m.addAction(g("view.zoom_out"))

        insert_m = self._add_menu("menu_insert")
        for aid in (
            "insert.row_above",
            "insert.row_below",
            "insert.delete_row",
            "insert.col_left",
            "insert.col_right",
            "insert.delete_col",
        ):
            insert_m.addAction(g(aid))
        insert_m.addSeparator()
        insert_m.addAction(g("insert.sheet_add"))
        insert_m.addAction(g("insert.sheet_duplicate"))

        fmt_m = self._add_menu("menu_format")
        for aid in ("fmt.bold", "fmt.italic", "fmt.underline"):
            fmt_m.addAction(g(aid))
        fmt_m.addSeparator()
        for aid in ("fmt.align_left", "fmt.align_center", "fmt.align_right"):
            fmt_m.addAction(g(aid))
        fmt_m.addSeparator()
        fmt_m.addAction(g("fmt.text_color"))
        fmt_m.addAction(g("fmt.fill_color"))
        nf_sub = fmt_m.addMenu(self._t("fmt_number_format"))
        self._menus.append((nf_sub, "fmt_number_format"))
        for nf in ("general", "integer", "decimal2", "percent", "currency", "date"):
            nf_sub.addAction(g(f"fmt.nf_{nf}"))
        fmt_m.addSeparator()
        for aid in ("fmt.autofit_col", "fmt.autofit_row", "fmt.clear_format"):
            fmt_m.addAction(g(aid))

        tools_m = self._add_menu("menu_tools")
        tools_m.addAction(g("tools.command_palette"))
        tools_m.addAction(g("tools.stats"))
        tools_m.addAction(g("tools.recalculate"))
        tools_m.addSeparator()
        charts_sub = tools_m.addMenu(self._t("charts_menu"))
        self._menus.append((charts_sub, "charts_menu"))
        for aid in (
            "chart.line",
            "chart.point",
            "chart.bar",
            "chart.pie",
            "chart.histogram",
            "chart.regression",
            "chart.clear",
        ):
            charts_sub.addAction(g(aid))
        tools_m.addSeparator()
        tools_m.addAction(g("tools.settings"))

        help_m = self._add_menu("menu_help")
        help_m.addAction(g("help.shortcuts"))
        help_m.addAction(g("help.guide"))
        help_m.addSeparator()
        help_m.addAction(g("help.about"))

    def populate_mobile_menu(self, target: QMenu) -> None:
        """Populate the compact mobile hamburger menu with every top-level submenu."""
        target.clear()
        for top_menu in self._top_menus:
            target.addMenu(top_menu)

    def update_recent_files(
        self,
        paths: list[str],
        on_open: Callable[[str], None],
    ) -> None:
        if self.recent_menu is None:
            return
        self.recent_menu.clear()
        if not paths:
            empty = QAction(self._t("no_recent_files"), self.recent_menu)
            empty.setEnabled(False)
            self.recent_menu.addAction(empty)
            return
        for p in paths:
            act = QAction(p, self.recent_menu)
            act.triggered.connect(lambda _checked=False, target=p: on_open(target))
            self.recent_menu.addAction(act)

    def retranslate(self, translator: Callable[[str], str]) -> None:
        self._t = translator
        for menu, key in self._menus:
            menu.setTitle(self._t(key))
