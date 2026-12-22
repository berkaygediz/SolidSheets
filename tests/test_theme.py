"""Theme token completeness, delegate consistency, and colour-literal hygiene tests."""

from __future__ import annotations

import re
from dataclasses import fields
from pathlib import Path

from PySide6.QtWidgets import QApplication

from solidsheets.ui.cell_delegate import CellDelegate
from solidsheets.ui.theme import (
    THEMES,
    ThemeTokens,
    chrome_stylesheet,
    palette_for,
    table_stylesheet,
)

HEX_COLOR_RE = re.compile(r"#[0-9A-Fa-f]{6}\b")


def test_all_palettes_define_every_token() -> None:
    assert {"light", "dark", "high_contrast", "frutiger_aero", "win98", "luna", "aqua"} <= set(THEMES)
    for name, tokens in THEMES.items():
        for f in fields(ThemeTokens):
            val = getattr(tokens, f.name)
            if isinstance(val, str):
                assert val.strip(), f"{name}.{f.name} is empty"
        assert len(tokens.chart_palette) >= 6


def test_qss_and_delegate_receive_same_tokens() -> None:
    _ = QApplication.instance() or QApplication([])
    for tokens in THEMES.values():
        qss_table = table_stylesheet(tokens)
        qss_chrome = chrome_stylesheet(tokens)
        pal = palette_for(tokens)
        delegate = CellDelegate(tokens)
        assert tokens.base in qss_table
        assert tokens.selection_bg in qss_table
        assert tokens.toolbar_bg in qss_chrome
        assert pal.color(pal.ColorRole.Highlight).name().lower() == tokens.selection_bg.lower()
        assert delegate._tokens is tokens


def test_no_hex_color_literals_outside_theme() -> None:
    src_root = Path(__file__).resolve().parents[1] / "src" / "solidsheets"
    offenders: list[str] = []
    for py_file in src_root.rglob("*.py"):
        if py_file.name == "theme.py":
            continue
        text = py_file.read_text(encoding="utf-8")
        if HEX_COLOR_RE.search(text):
            offenders.append(str(py_file.relative_to(src_root)))
    assert not offenders, f"Hardcoded hex colour literals found outside theme.py: {offenders}"
