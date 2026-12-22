"""Clean, centered AboutDialog, ShortcutsDialog, and HelpDialog with Third-Party Attributions."""

from __future__ import annotations

import os
import platform
import sys
from collections.abc import Callable
from pathlib import Path

from PySide6 import __version__ as PYSIDE_VER
from PySide6.QtCore import Qt, QTimer, qVersion
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from solidsheets import display_version
from solidsheets.core.formula.functions import FUNCTIONS
from solidsheets.mcp.guide import MCP_CLIENT_JSON, build_mcp_prompt_guide
from solidsheets.mcp.live_tools import LIVE_TOOL_SCHEMAS
from solidsheets.mcp.server import _TOOL_SCHEMAS
from solidsheets.ui.formula_presets import describe_function
from solidsheets.ui.shortcuts import SHORTCUT_REFERENCE_GROUPS, strip_mnemonic
from solidsheets.ui.window_utils import position_dialog_in_parent

_SPECIAL_FUNCTIONS: tuple[tuple[str, int, int | None], ...] = (
    ("IF", 2, 3),
    ("IFERROR", 2, 2),
    ("VLOOKUP", 3, 4),
    ("TODAY", 0, 0),
)

_THIRD_PARTY_LIBS: tuple[tuple[str, str, str], ...] = (
    ("PySide6-Essentials (Qt)", "LGPL-3.0", "UI framework, virtualized tables, print and PDF engine"),
    ("NumPy", "BSD-3-Clause", "Numeric array decimation, statistics, and linear regression"),
    ("pyqtgraph", "MIT", "Interactive hardware-accelerated charts"),
    ("openpyxl", "MIT", "XLSX workbook reading and writing"),
    ("et_xmlfile", "MIT", "Low-memory XML writer used by openpyxl"),
    ("xlrd", "BSD-3-Clause", "Legacy XLS workbook import"),
    ("Python runtime", "PSF-2.0", "Embedded interpreter runtime"),
    ("OpenSSL", "Apache-2.0", "Cryptography and TLS runtime in Python"),
    ("libffi", "MIT", "Foreign function runtime for ctypes"),
)


def _find_repo_file(rel: str) -> Path | None:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        p = Path(base) / rel
        if p.exists():
            return p
    exe_dir = Path(sys.executable).resolve().parent
    exe_file = exe_dir / rel
    if exe_file.exists():
        return exe_file
    pkg_legal = Path(__file__).resolve().parents[1] / "assets" / "legal" / rel
    if pkg_legal.exists():
        return pkg_legal
    root = Path(__file__).resolve().parents[3]
    p = root / rel
    return p if p.exists() else None


def _read_legal_text() -> str:
    """Return the bundled LICENSE and NOTICE documents, or a short fallback."""
    parts: list[str] = []
    for name in ("LICENSE", "NOTICE"):
        path = _find_repo_file(name)
        if path is None:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            continue
        if text:
            parts.append(text)
    if parts:
        return "\n\n".join(parts)
    return "Apache License, Version 2.0\nCopyright 2026 Berkay Gediz and SolidSheets contributors."


class AboutDialog(QDialog):
    """Symmetrical About dialog with Overview (including Meshranium), Libraries, and License."""

    def __init__(self, translator: Callable[[str], str], parent=None) -> None:
        super().__init__(parent)
        self._t = translator
        self.setWindowTitle(strip_mnemonic(translator("about")).rstrip("."))
        self.setMinimumSize(420, 430)
        self.resize(620, 470)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        card = QFrame(self)
        card.setFrameShape(QFrame.Shape.StyledPanel)
        header = QHBoxLayout(card)
        header.setContentsMargins(12, 12, 12, 12)
        header.setSpacing(14)

        icon_lbl = QLabel(card)
        if (icon_file := _find_repo_file(os.path.join("assets", "icons", "solidsheets.png"))) is not None:
            pix = QPixmap(str(icon_file)).scaled(
                52, 52, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            icon_lbl.setPixmap(pix)
        title_box = QVBoxLayout()
        title_box.setSpacing(4)
        title_box.addWidget(QLabel(f"<h2 style='margin:0'>SolidSheets {display_version()}</h2>", card))
        desc_lbl = QLabel(translator("about_description"), card)
        desc_lbl.setWordWrap(True)
        title_box.addWidget(desc_lbl)
        header.addWidget(icon_lbl)
        header.addLayout(title_box, 1)
        root.addWidget(card)

        tabs = QTabWidget(self)

        p_diag = QWidget(self)
        l_diag = QVBoxLayout(p_diag)
        l_diag.setContentsMargins(12, 12, 12, 12)
        l_diag.setSpacing(8)
        self._sys_info = (
            f"SolidSheets {display_version()}\n"
            f"Copyright 2026 Berkay Gediz and SolidSheets contributors (Apache License 2.0)\n"
            f"Python {platform.python_version()} ({platform.architecture()[0]})\n"
            f"PySide6 {PYSIDE_VER} / Qt {qVersion()}\n"
            f"OS: {platform.platform()}\n"
            "Meshranium: Local Desktop Named-Pipe Bridge (v1)\n"
            "CLI: solidsheets info | convert | stats | eval | query | mcp\n"
            "MCP Server: 7 Disk File Tools, 9 Live Window Tools"
        )
        diag_box = QPlainTextEdit(self._sys_info, p_diag)
        diag_box.setReadOnly(True)
        copy_btn = QPushButton(translator("about_copy_sysinfo"), p_diag)
        copy_btn.clicked.connect(
            lambda: QApplication.clipboard().setText(self._sys_info)
            if QApplication.clipboard() is not None
            else None
        )
        l_diag.addWidget(diag_box, 1)
        l_diag.addWidget(copy_btn)
        tabs.addTab(p_diag, translator("about_tab_overview"))

        p_libs = QWidget(self)
        l_libs = QVBoxLayout(p_libs)
        l_libs.setContentsMargins(12, 12, 12, 12)
        libs_table = QTableWidget(len(_THIRD_PARTY_LIBS), 3, p_libs)
        libs_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        libs_table.setHorizontalHeaderLabels(
            [translator("about_lib_name"), translator("about_lib_license"), translator("help_mcp_desc")]
        )
        for r_i, (lib, lic, role) in enumerate(_THIRD_PARTY_LIBS):
            libs_table.setItem(r_i, 0, QTableWidgetItem(lib))
            libs_table.setItem(r_i, 1, QTableWidgetItem(lic))
            libs_table.setItem(r_i, 2, QTableWidgetItem(role))
        libs_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        libs_table.resizeColumnsToContents()
        l_libs.addWidget(libs_table, 1)
        tabs.addTab(p_libs, translator("about_tab_libraries"))

        p_lic = QWidget(self)
        l_lic = QVBoxLayout(p_lic)
        l_lic.setContentsMargins(12, 12, 12, 12)
        lic_text = _read_legal_text()
        lic_view = QPlainTextEdit(lic_text, p_lic)
        lic_view.setReadOnly(True)
        l_lic.addWidget(lic_view, 1)
        tabs.addTab(p_lic, translator("about_tab_license"))
        root.addWidget(tabs, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        root.addWidget(buttons)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        position_dialog_in_parent(self)


class ShortcutsDialog(QDialog):
    """Grouped, searchable keyboard shortcut reference table (F1)."""

    def __init__(self, translator: Callable[[str], str], parent=None) -> None:
        super().__init__(parent)
        self._t = translator
        self.setWindowTitle(strip_mnemonic(translator("shortcut_reference")))
        self.setMinimumSize(360, 400)
        self.resize(560, 500)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        self.search_input = QLineEdit(self)
        self.search_input.setPlaceholderText(translator("help_search_placeholder"))
        self.search_input.textChanged.connect(self._render)
        layout.addWidget(self.search_input)

        self.browser = QTextBrowser(self)
        layout.addWidget(self.browser, 1)
        self._render("")

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        position_dialog_in_parent(self)

    def _render(self, query: str) -> None:
        t = self._t
        needle = query.strip().casefold()
        sections: list[str] = []
        for group_key, items in SHORTCUT_REFERENCE_GROUPS:
            rows = []
            for combo, action_key in items:
                label = strip_mnemonic(t(action_key)).rstrip(".")
                if not needle or needle in combo.casefold() or needle in label.casefold():
                    rows.append(
                        f"<tr><td style='padding:4px 18px 4px 0; width:165px'><code>{combo}</code></td>"
                        f"<td style='padding:4px 0'>{label}</td></tr>"
                    )
            if rows:
                sections.append(
                    f"<h3 style='margin-top:12px'>{strip_mnemonic(t(group_key))}</h3>"
                    f"<table width='100%'>{''.join(rows)}</table>"
                )
        self.browser.setHtml("".join(sections))


class HelpDialog(QDialog):
    """Structured User Guide with concise prose cards, Formula Reference, Shortcuts, and MCP Guide."""

    def __init__(self, translator: Callable[[str], str], parent=None, lang_tag: str = "en") -> None:
        super().__init__(parent)
        self._t = translator
        self._lang = lang_tag
        self.setWindowTitle(strip_mnemonic(translator("help")))
        self.setMinimumSize(400, 440)
        self.resize(800, 580)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)
        self.tabs = QTabWidget(self)
        root.addWidget(self.tabs, 1)

        p_qs = QWidget(self)
        l_qs = QVBoxLayout(p_qs)
        l_qs.setContentsMargins(12, 12, 12, 12)
        qs_browser = QTextBrowser(p_qs)
        qs_browser.setHtml(translator("help_body_html"))
        l_qs.addWidget(qs_browser, 1)
        self.tabs.addTab(p_qs, translator("help_tab_quickstart"))

        p_fn = QWidget(self)
        l_fn = QVBoxLayout(p_fn)
        l_fn.setContentsMargins(12, 12, 12, 12)
        l_fn.setSpacing(8)
        self.formula_search = QLineEdit(p_fn)
        self.formula_search.setPlaceholderText(translator("help_search_placeholder"))
        self.formula_search.textChanged.connect(self._filter_formulas)
        self.formula_table = QTableWidget(p_fn)
        self.formula_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.formula_table.setColumnCount(4)
        self.formula_table.setHorizontalHeaderLabels(
            [
                translator("help_fn_name"),
                translator("help_fn_arity"),
                translator("help_fn_syntax"),
                translator("help_fn_purpose"),
            ]
        )
        l_fn.addWidget(self.formula_search)
        l_fn.addWidget(self.formula_table, 1)
        self._filter_formulas("")
        self.tabs.addTab(p_fn, translator("help_tab_formulas"))

        p_sc = QWidget(self)
        l_sc = QVBoxLayout(p_sc)
        l_sc.setContentsMargins(12, 12, 12, 12)
        l_sc.setSpacing(8)
        self.shortcut_search = QLineEdit(p_sc)
        self.shortcut_search.setPlaceholderText(translator("help_search_placeholder"))
        self.shortcut_browser = QTextBrowser(p_sc)
        self.shortcut_search.textChanged.connect(self._render_shortcuts)
        self._render_shortcuts("")
        l_sc.addWidget(self.shortcut_search)
        l_sc.addWidget(self.shortcut_browser, 1)
        self.tabs.addTab(p_sc, strip_mnemonic(translator("shortcut_reference")))

        p_int = QWidget(self)
        l_int = QVBoxLayout(p_int)
        l_int.setContentsMargins(12, 12, 12, 12)
        l_int.setSpacing(8)
        int_view = QTextBrowser(p_int)
        int_view.setMaximumHeight(135)
        int_view.setHtml(translator("help_cli_mcp_html"))
        self.mcp_tools_table = QTableWidget(p_int)
        self.mcp_tools_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.mcp_tools_table.setColumnCount(3)
        self.mcp_tools_table.setHorizontalHeaderLabels(
            [translator("help_mcp_tool"), translator("help_mcp_scope"), translator("help_mcp_desc")]
        )
        self._populate_mcp_tools(translator)
        mcp_edit = QPlainTextEdit(MCP_CLIENT_JSON, p_int)
        mcp_edit.setReadOnly(True)
        mcp_edit.setMaximumHeight(88)
        copy_mcp = QPushButton(translator("settings_copy_mcp"), p_int)
        copy_mcp.clicked.connect(
            lambda: self._copy_btn(copy_mcp, MCP_CLIENT_JSON, translator("settings_copy_mcp"))
        )
        copy_guide = QPushButton(translator("settings_copy_mcp_guide"), p_int)
        copy_guide.clicked.connect(
            lambda: self._copy_btn(
                copy_guide, build_mcp_prompt_guide(), translator("settings_copy_mcp_guide")
            )
        )
        copy_row = QHBoxLayout()
        copy_row.setSpacing(8)
        copy_row.addWidget(copy_mcp)
        copy_row.addWidget(copy_guide)
        l_int.addWidget(int_view)
        l_int.addWidget(self.mcp_tools_table, 1)
        l_int.addWidget(mcp_edit)
        l_int.addLayout(copy_row)
        self.tabs.addTab(p_int, translator("help_tab_integrations"))

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        root.addWidget(buttons)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        position_dialog_in_parent(self)

    def _copy_btn(self, btn: QPushButton, payload: str, orig_label: str) -> None:
        if (cb := QApplication.clipboard()) is not None:
            cb.setText(payload)
        btn.setText(self._t("copied_feedback"))
        QTimer.singleShot(1400, lambda: btn.setText(orig_label))

    def _populate_mcp_tools(self, t: Callable[[str], str]) -> None:
        live_names = {item["name"] for item in LIVE_TOOL_SCHEMAS}
        self.mcp_tools_table.setRowCount(len(_TOOL_SCHEMAS))
        for r_idx, spec in enumerate(_TOOL_SCHEMAS):
            name = str(spec["name"])
            scope = t("help_mcp_live") if name in live_names else t("help_mcp_disk")
            self.mcp_tools_table.setItem(r_idx, 0, QTableWidgetItem(name))
            self.mcp_tools_table.setItem(r_idx, 1, QTableWidgetItem(scope))
            self.mcp_tools_table.setItem(r_idx, 2, QTableWidgetItem(str(spec.get("description", ""))))
        self.mcp_tools_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.mcp_tools_table.resizeColumnsToContents()

    def _filter_formulas(self, query: str) -> None:
        needle = query.strip().casefold()
        seen: set[str] = set()
        entries: list[tuple[str, int, int | None]] = []
        for name, spec in FUNCTIONS.items():
            if spec.name == name and name not in seen:
                entries.append((name, spec.min_args, spec.max_args))
                seen.add(name)
        for name, mn, mx in _SPECIAL_FUNCTIONS:
            if name not in seen:
                entries.append((name, mn, mx))
        entries.sort(key=lambda item: item[0])
        matched = [
            (n, mn, mx, describe_function(n, self._lang))
            for n, mn, mx in entries
            if not needle or needle in n.casefold() or needle in describe_function(n, self._lang).casefold()
        ]
        self.formula_table.setRowCount(len(matched))
        for r_idx, (name, mn, mx, purpose) in enumerate(matched):
            arity = f"{mn}+" if mx is None else (f"{mn}" if mn == mx else f"{mn}..{mx}")
            syntax = f"={name}()" if mx == 0 else f"={name}(A1:A10)" if mx is None else f"={name}(" + ", ".join(f"x{i+1}" for i in range(mn)) + ")"
            self.formula_table.setItem(r_idx, 0, QTableWidgetItem(name))
            self.formula_table.setItem(r_idx, 1, QTableWidgetItem(arity))
            self.formula_table.setItem(r_idx, 2, QTableWidgetItem(syntax))
            self.formula_table.setItem(r_idx, 3, QTableWidgetItem(purpose))
        self.formula_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.formula_table.resizeColumnsToContents()

    def _render_shortcuts(self, query: str) -> None:
        t = self._t
        needle = query.strip().casefold()
        sections: list[str] = []
        for group_key, items in SHORTCUT_REFERENCE_GROUPS:
            rows = []
            for combo, action_key in items:
                label = strip_mnemonic(t(action_key)).rstrip(".")
                if not needle or needle in combo.casefold() or needle in label.casefold():
                    rows.append(
                        f"<tr><td style='padding:4px 16px 4px 0; width:160px'><code>{combo}</code></td>"
                        f"<td style='padding:4px 0'>{label}</td></tr>"
                    )
            if rows:
                sections.append(
                    f"<h3 style='margin-top:10px'>{strip_mnemonic(t(group_key))}</h3>"
                    f"<table width='100%'>{''.join(rows)}</table>"
                )
        self.shortcut_browser.setHtml("".join(sections))


def show_about_dialog(translator: Callable[[str], str], parent=None) -> None:
    """Display the About SolidSheets dialog."""
    AboutDialog(translator, parent=parent).exec()
