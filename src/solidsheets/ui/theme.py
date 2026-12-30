"""Centralized neutral/emerald design tokens, palettes, and compact QSS builders."""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPalette, QPen, QPixmap

_ARROW_CACHE: dict[tuple[str, str], tuple[str, str]] = {}


def _ensure_arrow_icons(tokens: ThemeTokens) -> tuple[str, str]:
    """Generate crisp theme-tinted chevron PNGs so combo/spin arrows stay visible in all themes."""
    key = (tokens.name, tokens.text)
    if key in _ARROW_CACHE and all(Path(p).exists() for p in _ARROW_CACHE[key]):
        return _ARROW_CACHE[key]
    if QGuiApplication.instance() is None:
        return "", ""
    base_dir = Path(tempfile.gettempdir()) / "solidsheets_icons"
    base_dir.mkdir(parents=True, exist_ok=True)
    tag = f"{tokens.name}_{tokens.text.lstrip('#')}"
    paths = (base_dir / f"down_{tag}.png", base_dir / f"up_{tag}.png")
    for path, flip in ((paths[0], False), (paths[1], True)):
        pix = QPixmap(12, 12)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QPen(QColor(tokens.text), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        pts = [QPointF(2.5, 7.8), QPointF(6.0, 4.2), QPointF(9.5, 7.8)] if flip else [QPointF(2.5, 4.2), QPointF(6.0, 7.8), QPointF(9.5, 4.2)]
        painter.drawPolyline(pts)
        painter.end()
        pix.save(str(path), "PNG")
    res = (paths[0].as_posix(), paths[1].as_posix())
    _ARROW_CACHE[key] = res
    return res


@dataclass(frozen=True, slots=True)
class ThemeTokens:
    """Every colour and layout metric shared by QSS, CellDelegate, and charts."""

    name: str
    is_dark: bool
    window: str
    base: str
    alt_base: str
    text: str
    subtext: str
    border: str
    header_bg: str
    header_text: str
    selection_bg: str
    selection_text: str
    toolbar_bg: str
    button_bg: str
    button_hover: str
    button_checked: str
    input_bg: str
    accent: str
    accent_alt: str
    danger: str
    success: str
    warning: str
    match_bg: str
    match_current_bg: str
    error_text: str
    chart_bg: str
    chart_fg: str
    chart_grid: str
    chart_palette: tuple[str, ...]
    cell_fg_swatches: tuple[tuple[str, str], ...]
    cell_bg_swatches: tuple[tuple[str, str], ...]
    border_strong: str = "#667085"
    ribbon_card_bg: str = "#FFFFFF"
    ribbon_card_border: str = "#D4D4D8"
    rail_bg: str = "#F1F1EE"
    rail_text: str = "#18181B"
    rail_hover: str = "#ECECE8"
    rail_active: str = "#DCFCE7"
    rail_active_text: str = "#14532D"
    header_sel_bg: str = "#DCFCE7"
    header_sel_text: str = "#15803D"
    sel_border: str = "#15803D"
    ref_palette: tuple[str, ...] = (
        "#2563EB",
        "#DC2626",
        "#7C3AED",
        "#15803D",
        "#D97706",
        "#0891B2",
    )
    style_normal_bg: str = "#FFFFFF"
    style_normal_fg: str = "#18181B"
    style_good_bg: str = "#C6EFCE"
    style_good_fg: str = "#006100"
    style_bad_bg: str = "#FFC7CE"
    style_bad_fg: str = "#9C0006"
    style_neutral_bg: str = "#FFEB9C"
    style_neutral_fg: str = "#9C6500"
    row_height: int = 23
    min_col_width: int = 84
    max_col_width: int = 300
    dock_min_width: int = 300
    border_radius: int = 4


ThemeColors = ThemeTokens

_CHART_PALETTE_LIGHT = ("#107C41", "#2F6FCF", "#C8601A", "#8350C8", "#13808A", "#C8372D", "#9C6C00", "#5A6B7D")
_CHART_PALETTE_DARK = ("#5CC587", "#6EA8F7", "#F0965A", "#B394EE", "#4CC7CF", "#F07B6E", "#F2C14E", "#A9B6C4")
_CHART_PALETTE_HC = ("#F59E0B", "#2DD4BF", "#F43F5E", "#A3E635", "#FFFFFF", "#E879F9", "#FDE047", "#38BDF8")

_FG_SWATCHES = (
    ("Default", ""), ("Ink", "#18181B"), ("Emerald", "#107C41"),
    ("Blue", "#1D4ED8"), ("Crimson", "#B91C1C"), ("Plum", "#6D28D9"), ("Ochre", "#B45309"),
)
_BG_SWATCHES = (
    ("None", ""), ("Sage Tint", "#DFF1E6"), ("Blue Tint", "#E8F0FE"),
    ("Sand Tint", "#FEF3C7"), ("Rose Tint", "#FFE4E6"), ("Stone Tint", "#E7E5E4"), ("Lavender Tint", "#F3E8FF"),
)

LIGHT = ThemeTokens(
    name="light", is_dark=False, window="#F7F7F5", base="#FFFFFF", alt_base="#FAFAF8",
    text="#18181B", subtext="#52525B", border="#D4D4D8", header_bg="#F1F1EE",
    header_text="#27272A", selection_bg="#DCFCE7", selection_text="#14532D",
    toolbar_bg="#F7F7F5", button_bg="#FFFFFF", button_hover="#ECECE8",
    button_checked="#DCFCE7", input_bg="#FFFFFF", accent="#15803D", accent_alt="#166534",
    danger="#BE123C", success="#15803D", warning="#B45309", match_bg="#FEF08A",
    match_current_bg="#F59E0B", error_text="#BE123C", chart_bg="#FFFFFF",
    chart_fg="#18181B", chart_grid="#D4D4D0", chart_palette=_CHART_PALETTE_LIGHT,
    cell_fg_swatches=_FG_SWATCHES, cell_bg_swatches=_BG_SWATCHES, border_strong="#667085",
    ribbon_card_bg="#FFFFFF", ribbon_card_border="#D4D4D8",
    rail_bg="#F1F1EE", rail_text="#18181B", rail_hover="#ECECE8",
    rail_active="#DCFCE7", rail_active_text="#14532D",
    header_sel_bg="#DCFCE7", header_sel_text="#15803D", sel_border="#15803D",
)

DARK = ThemeTokens(
    name="dark", is_dark=True, window="#1E1F22", base="#1E1F22", alt_base="#25272C",
    text="#DFE1E5", subtext="#9DA3AE", border="#3C4049", header_bg="#26282E",
    header_text="#CFD3DA", selection_bg="#1E4631", selection_text="#FFFFFF",
    toolbar_bg="#26282E", button_bg="#30333B", button_hover="#3B3F49",
    button_checked="#1E4631", input_bg="#18191C", accent="#4ADE80", accent_alt="#22C55E",
    danger="#D96B78", success="#4ADE80", warning="#CCA35E", match_bg="#4E4226",
    match_current_bg="#735F2F", error_text="#E5737F", chart_bg="#16181C",
    chart_fg="#DFE1E5", chart_grid="#393D47", chart_palette=_CHART_PALETTE_DARK,
    cell_fg_swatches=_FG_SWATCHES, cell_bg_swatches=_BG_SWATCHES, border_strong="#8A93A2",
    ribbon_card_bg="#25272C", ribbon_card_border="#3C4049",
    rail_bg="#18191C", rail_text="#DFE1E5", rail_hover="#2D3038",
    rail_active="#1E4631", rail_active_text="#FFFFFF",
    header_sel_bg="#1E4631", header_sel_text="#4ADE80", sel_border="#15803D",
)

HIGH_CONTRAST = ThemeTokens(
    name="high_contrast", is_dark=True, window="#000000", base="#000000", alt_base="#0E0E0E",
    text="#FFFFFF", subtext="#E5E5E5", border="#D4D4D4", header_bg="#141414",
    header_text="#F59E0B", selection_bg="#F59E0B", selection_text="#000000",
    toolbar_bg="#000000", button_bg="#141414", button_hover="#262626",
    button_checked="#2DD4BF", input_bg="#000000", accent="#F59E0B", accent_alt="#2DD4BF",
    danger="#FF5252", success="#A3E635", warning="#F59E0B", match_bg="#064E3B",
    match_current_bg="#10B981", error_text="#FF5252", chart_bg="#000000",
    chart_fg="#FFFFFF", chart_grid="#737373", chart_palette=_CHART_PALETTE_HC,
    cell_fg_swatches=_FG_SWATCHES, cell_bg_swatches=_BG_SWATCHES, border_strong="#FFFFFF",
    ribbon_card_bg="#000000", ribbon_card_border="#D4D4D4",
    rail_bg="#141414", rail_text="#FFFFFF", rail_hover="#262626",
    rail_active="#F59E0B", rail_active_text="#000000",
    header_sel_bg="#262626", header_sel_text="#F59E0B", sel_border="#F59E0B",
)

def _make_theme(
    name: str, window: str, header_bg: str, base: str, alt_base: str,
    text: str, subtext: str, border: str, button_bg: str, button_hover: str,
    sel_bg: str, sel_text: str, accent: str, border_radius: int = 5,
    border_strong: str = "#667085",
) -> ThemeTokens:
    return ThemeTokens(
        name=name, is_dark=False, window=window, base=base, alt_base=alt_base,
        text=text, subtext=subtext, border=border, header_bg=header_bg,
        header_text=text, selection_bg=sel_bg, selection_text=sel_text,
        toolbar_bg=header_bg, button_bg=button_bg, button_hover=button_hover,
        button_checked=sel_bg, input_bg=base, accent=accent, accent_alt=accent,
        danger="#BE123C", success="#15803D", warning="#B45309",
        match_bg="#FEF08A", match_current_bg="#F59E0B", error_text="#BE123C",
        chart_bg=base, chart_fg=text, chart_grid=border,
        chart_palette=_CHART_PALETTE_LIGHT, cell_fg_swatches=_FG_SWATCHES,
        cell_bg_swatches=_BG_SWATCHES, border_strong=border_strong,
        ribbon_card_bg=base, ribbon_card_border=border,
        rail_bg=header_bg, rail_text=text, rail_hover=button_hover,
        rail_active=sel_bg, rail_active_text=sel_text,
        header_sel_bg=sel_bg, header_sel_text=sel_text, sel_border=accent,
        border_radius=border_radius,
    )


FRUTIGER_AERO = _make_theme(
    "frutiger_aero", "#C6E2F0", "#D0EEFA", "#FAFDFF", "#F0F9FD",
    "#123750", "#3C6E91", "#87C3E1", "#D2F0FA", "#B8E4F5", "#DEF2FC", "#123750", "#0082BE",
)
WIN98 = _make_theme(
    "win98", "#C0C0C0", "#C0C0C0", "#FFFFFF", "#F5F5F5",
    "#000000", "#808080", "#808080", "#C0C0C0", "#D8D8D8", "#DEDEF0", "#000080", "#000080", 0,
)
LUNA = _make_theme(
    "luna", "#ECE9D8", "#F3F1E4", "#FFFFFF", "#FAF8F0",
    "#000000", "#6A6A5A", "#A09D8C", "#F3F1E4", "#E6E2CC", "#E1EBFC", "#1556C5", "#1556C5",
)
AQUA = _make_theme(
    "aqua", "#ECECEC", "#E0E4EC", "#FAFAFC", "#F2F4F8",
    "#141923", "#6E7380", "#AAACB6", "#E0E4EC", "#CFD6E4", "#DFECFC", "#0066CC", "#0066CC",
)

THEMES: dict[str, ThemeTokens] = {
    "light": LIGHT,
    "dark": DARK,
    "high_contrast": HIGH_CONTRAST,
    "frutiger_aero": FRUTIGER_AERO,
    "win98": WIN98,
    "luna": LUNA,
    "aqua": AQUA,
}


def resolve_theme_tokens(name: str) -> ThemeTokens:
    """Resolve a theme key (including ``'system'`` OS light/dark detection) to ThemeTokens."""
    key = (name or "light").strip().lower()
    if key == "system":
        try:
            from PySide6.QtCore import Qt
            from PySide6.QtGui import QGuiApplication

            app = QGuiApplication.instance()
            if isinstance(app, QGuiApplication):
                if app.styleHints().colorScheme() == Qt.ColorScheme.Dark:
                    return DARK
        except Exception:
            pass
        return LIGHT
    return THEMES.get(key, LIGHT)


def palette_for(tokens: ThemeTokens) -> QPalette:
    """Build a QPalette from theme tokens."""
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(tokens.window))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(tokens.text))
    palette.setColor(QPalette.ColorRole.Base, QColor(tokens.base))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(tokens.alt_base))
    palette.setColor(QPalette.ColorRole.Text, QColor(tokens.text))
    palette.setColor(QPalette.ColorRole.Button, QColor(tokens.button_bg))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(tokens.text))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(tokens.selection_bg))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(tokens.selection_text))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(tokens.base))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(tokens.text))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(tokens.subtext))
    return palette


def table_stylesheet(tokens: ThemeTokens, chrome_tokens: ThemeTokens | None = None) -> str:
    """Compact style sheet for QTableView spreadsheet grids and headers."""
    hdr = chrome_tokens or tokens
    return f"""
    QTableView {{
        background-color: {tokens.base};
        alternate-background-color: {tokens.alt_base};
        gridline-color: {tokens.border};
        color: {tokens.text};
        selection-background-color: {tokens.selection_bg};
        selection-color: {tokens.selection_text};
        border: none;
    }}
    QHeaderView::section {{
        background-color: {hdr.header_bg};
        color: {hdr.header_text};
        border: none;
        border-right: 1px solid {hdr.border};
        border-bottom: 1px solid {hdr.border};
        padding: 2px 6px;
        font-weight: 500;
        font-size: 11px;
    }}
    QTableCornerButton::section {{
        background-color: {hdr.header_bg};
        border: none;
        border-right: 1px solid {hdr.border};
        border-bottom: 1px solid {hdr.border};
    }}
    """


def chrome_stylesheet(tokens: ThemeTokens, compact: bool = True) -> str:
    """Compact style sheet for toolbars, menus, tabs, inputs, settings, and drawers."""
    r = tokens.border_radius
    accent_ink = "#000000" if tokens.name == "high_contrast" else "#FFFFFF"
    btn_pad = "2px 7px" if compact else "4px 10px"
    input_pad = "3px 7px" if compact else "5px 9px"
    tab_pad = "3px 10px" if compact else "5px 12px"
    down_url, up_url = _ensure_arrow_icons(tokens)
    combo_arrow = f'image: url("{down_url}"); width: 10px; height: 10px;' if down_url else ""
    spin_up = f'image: url("{up_url}"); width: 9px; height: 9px;' if up_url else ""
    spin_down = f'image: url("{down_url}"); width: 9px; height: 9px;' if down_url else ""
    return f"""
    QMainWindow, QDialog {{ background-color: {tokens.window}; color: {tokens.text}; }}
    QToolBar {{
        background-color: {tokens.toolbar_bg};
        border-bottom: 1px solid {tokens.border};
        padding: 1px 4px;
        spacing: 2px;
    }}
    QToolButton {{
        background-color: {tokens.button_bg};
        color: {tokens.text};
        border: 1px solid {tokens.border};
        border-radius: {r}px;
        margin: 0px;
        padding: {btn_pad};
        font-size: 12px;
        font-weight: 500;
    }}
    QToolButton::menu-indicator {{ image: none; width: 0px; height: 0px; }}
    QToolButton:hover {{ background-color: {tokens.button_hover}; border-color: {tokens.accent}; }}
    QToolButton:checked {{
        background-color: {tokens.button_checked};
        color: {tokens.selection_text};
        border-color: {tokens.accent};
    }}
    QToolButton:disabled {{ color: {tokens.subtext}; }}
    QMenuBar {{
        background-color: {tokens.toolbar_bg};
        color: {tokens.text};
        border-bottom: 1px solid {tokens.border};
        padding: 1px 2px;
    }}
    QMenuBar::item {{ padding: 3px 8px; border-radius: {r}px; }}
    QMenuBar::item:selected {{ background-color: {tokens.button_hover}; }}
    QMenu {{ background-color: {tokens.base}; color: {tokens.text}; border: 1px solid {tokens.border}; padding: 3px; }}
    QMenu::item {{ padding: 4px 18px 4px 10px; border-radius: 3px; }}
    QMenu::item:selected {{ background-color: {tokens.selection_bg}; color: {tokens.selection_text}; }}
    QLineEdit, QPlainTextEdit, QSpinBox {{
        background-color: {tokens.input_bg};
        color: {tokens.text};
        border: 1px solid {tokens.border_strong};
        border-radius: {r}px;
        padding: {input_pad};
        font-size: 12px;
    }}
    QPlainTextEdit#LegalNoticesText {{
        background-color: {tokens.header_bg};
        color: {tokens.text};
        border: 1px solid {tokens.border};
        border-radius: {r}px;
        padding: 10px;
    }}
    QSpinBox {{ padding-right: 20px; }}
    QSpinBox::up-button, QSpinBox::down-button {{
        subcontrol-origin: border;
        width: 18px;
        border-left: 1px solid {tokens.border};
        background-color: {tokens.button_bg};
    }}
    QSpinBox::up-button {{ subcontrol-position: top right; border-top-right-radius: {r}px; }}
    QSpinBox::down-button {{ subcontrol-position: bottom right; border-bottom-right-radius: {r}px; }}
    QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background-color: {tokens.button_hover}; }}
    QSpinBox::up-arrow {{ {spin_up} }}
    QSpinBox::down-arrow {{ {spin_down} }}
    QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {tokens.accent}; }}
    QPlainTextEdit#FormulaExpandOverlay {{ border: 1.5px solid {tokens.accent}; }}
    QComboBox {{
        background-color: {tokens.input_bg};
        color: {tokens.text};
        border: 1px solid {tokens.border_strong};
        border-radius: {r}px;
        padding: 2px 24px 2px 7px;
        font-size: 12px;
    }}
    QComboBox::drop-down {{
        subcontrol-origin: border;
        subcontrol-position: top right;
        width: 20px;
        border-left: 1px solid {tokens.border};
        border-top-right-radius: {r}px;
        border-bottom-right-radius: {r}px;
        background-color: {tokens.button_bg};
    }}
    QComboBox::drop-down:hover {{ background-color: {tokens.button_hover}; }}
    QComboBox::down-arrow {{ {combo_arrow} }}
    QComboBox QAbstractItemView {{
        background-color: {tokens.base};
        color: {tokens.text};
        border: 1px solid {tokens.border};
        selection-background-color: {tokens.selection_bg};
        selection-color: {tokens.selection_text};
    }}
    QTabBar::tab {{
        background-color: {tokens.header_bg};
        color: {tokens.header_text};
        border: 1px solid {tokens.border};
        padding: {tab_pad};
        margin-right: 2px;
        border-top-left-radius: {r}px;
        border-top-right-radius: {r}px;
        font-size: 12px;
    }}
    QTabBar::tab:selected {{
        background-color: {tokens.base};
        color: {tokens.text};
        font-weight: 600;
        border-bottom: 2px solid {tokens.accent};
    }}
    QFrame#SheetTabsBar {{
        background-color: {tokens.toolbar_bg};
        border-top: 1px solid {tokens.border};
    }}
    QFrame#SheetTabStrip {{
        background-color: {tokens.toolbar_bg};
        border-bottom: 1px solid {tokens.border};
    }}
    QFrame#StatusStrip {{
        background-color: {tokens.window};
    }}
    QTabBar#SheetTabBar::tab {{
        background-color: transparent;
        color: {tokens.subtext};
        border: none;
        border-bottom: 2px solid transparent;
        padding: 3px 12px;
        margin-right: 2px;
        font-size: 11px;
        font-weight: 500;
    }}
    QTabBar#SheetTabBar::tab:hover {{
        color: {tokens.text};
        background-color: {tokens.button_hover};
    }}
    QTabBar#SheetTabBar::tab:selected {{
        background-color: {tokens.ribbon_card_bg};
        color: {tokens.accent};
        font-weight: 700;
        border-bottom: 2px solid {tokens.accent};
    }}
    QPushButton#SheetChromeBtn, QToolButton#SheetChromeBtn {{
        background-color: transparent;
        color: {tokens.subtext};
        border: 1px solid transparent;
        border-radius: 3px;
        padding: 0px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#SheetChromeBtn:hover, QToolButton#SheetChromeBtn:hover {{
        background-color: {tokens.button_hover};
        color: {tokens.text};
    }}
    QPushButton#SheetChromeBtn:checked, QToolButton#SheetChromeBtn:checked {{
        background-color: {tokens.selection_bg};
        color: {tokens.accent};
        border-color: {tokens.accent};
    }}
    QWidget#FormulaBarHost {{
        background-color: {tokens.window};
        border-bottom: 1px solid {tokens.border};
    }}
    QPushButton#FormulaIconBtn {{
        background-color: transparent;
        color: {tokens.subtext};
        border: 1px solid transparent;
        border-radius: {r}px;
        padding: 2px 4px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#FormulaIconBtn:hover {{
        background-color: {tokens.button_hover};
        color: {tokens.text};
    }}
    QLabel#BottomStatusLabel {{ color: {tokens.subtext}; font-size: 11px; }}
    QStatusBar {{ background-color: {tokens.toolbar_bg}; color: {tokens.subtext}; border-top: 1px solid {tokens.border}; font-size: 11px; }}
    QLabel {{ color: {tokens.text}; }}
    QGroupBox {{
        color: {tokens.text};
        border: 1px solid {tokens.border};
        border-radius: {r}px;
        margin-top: 8px;
        padding-top: 8px;
        font-weight: 600;
    }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 8px; padding: 0 4px; }}
    QFrame#GraphLogDock {{
        background-color: {tokens.window};
        border-left: 1px solid {tokens.border};
        border-top: 1px solid {tokens.border};
    }}
    QFrame#GraphDockPlaceholder {{
        background-color: {tokens.alt_base};
        border: 1px dashed {tokens.border};
        border-radius: 6px;
    }}
    QFrame#GraphChartCard {{
        background-color: {tokens.header_bg};
        border: 1px solid {tokens.border};
        border-radius: {r}px;
    }}
    QFrame#CommandPaletteCard {{
        background-color: {tokens.base};
        border: 1px solid {tokens.border_strong};
        border-radius: 10px;
    }}
    QLabel#CommandPaletteTitle {{
        color: {tokens.text};
        font-size: 13px;
        font-weight: 600;
        background: transparent;
    }}
    QPushButton#CommandPaletteCloseBtn {{
        background-color: {tokens.button_bg};
        color: {tokens.text};
        border: 1px solid {tokens.border};
        border-radius: 6px;
        padding: 0px;
    }}
    QPushButton#CommandPaletteCloseBtn:hover {{
        background-color: {tokens.button_hover};
        border-color: {tokens.border_strong};
    }}
    QLineEdit#CommandPaletteSearch {{
        background-color: {tokens.input_bg};
        color: {tokens.text};
        border: 1px solid {tokens.border_strong};
        border-radius: 6px;
        padding: 6px 10px;
        font-size: 14px;
    }}
    QLineEdit#CommandPaletteSearch:focus {{
        border: 1.5px solid {tokens.accent};
    }}
    QListWidget#CommandPaletteList {{
        background-color: transparent;
        outline: none;
    }}
    QListWidget#CommandPaletteList::item {{
        border-radius: 6px;
    }}
    QListWidget#CommandPaletteList::item:selected {{
        background-color: {tokens.selection_bg};
        color: {tokens.selection_text};
    }}
    QLabel#CommandPaletteEmpty {{
        color: {tokens.subtext};
        font-size: 12px;
        padding: 12px 4px;
        background: transparent;
    }}
    QSlider::groove:horizontal {{ background-color: {tokens.border}; height: 4px; border-radius: 2px; }}
    QSlider::handle:horizontal {{
        background-color: {tokens.accent};
        width: 12px;
        height: 12px;
        margin: -4px 0;
        border-radius: 6px;
    }}
    QScrollBar:vertical {{ background: {tokens.header_bg}; width: 12px; border: none; margin: 0px; }}
    QScrollBar::handle:vertical {{ background: {tokens.border_strong}; min-height: 32px; border-radius: 5px; margin: 2px; }}
    QScrollBar::handle:vertical:hover {{ background: {tokens.accent}; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; border: none; background: none; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}
    QScrollBar:horizontal {{ background: {tokens.header_bg}; height: 12px; border: none; margin: 0px; }}
    QScrollBar::handle:horizontal {{ background: {tokens.border_strong}; min-width: 32px; border-radius: 5px; margin: 2px; }}
    QScrollBar::handle:horizontal:hover {{ background: {tokens.accent}; }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0px; border: none; background: none; }}
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: none; }}
    QScrollArea {{ border: none; background-color: transparent; }}
    QTabWidget::pane {{ border: 1px solid {tokens.border}; background-color: {tokens.base}; border-radius: {r}px; }}
    QPushButton {{ background-color: {tokens.button_bg}; color: {tokens.text}; border: 1px solid {tokens.border}; border-radius: {r}px; padding: {btn_pad}; font-size: 12px; }}
    QPushButton:hover {{ background-color: {tokens.button_hover}; border-color: {tokens.accent}; }}
    QPushButton:pressed {{ background-color: {tokens.button_checked}; border-color: {tokens.accent}; }}
    QPushButton:disabled {{ background-color: {tokens.header_bg}; color: {tokens.subtext}; border-color: {tokens.border}; }}
    QListWidget {{ background-color: {tokens.base}; color: {tokens.text}; border: 1px solid {tokens.border}; border-radius: {r}px; }}
    QListWidget::item:selected {{ background-color: {tokens.selection_bg}; color: {tokens.selection_text}; }}
    QFrame#StartScreenRail {{
        background-color: {tokens.rail_bg};
        border-right: 1px solid {tokens.border};
    }}
    QFrame#StartScreenRail[compact="true"] {{
        border-right: none;
        border-bottom: 1px solid {tokens.border};
    }}
    QLabel#RailBrandTitle, QLabel#RailAutosaveLabel {{
        color: {tokens.rail_text};
        background-color: transparent;
    }}
    QWidget#StartScreenRoot {{
        background-color: {tokens.window};
        color: {tokens.text};
    }}
    QFrame#StartScreenCard {{
        background-color: {tokens.ribbon_card_bg};
        border: 1px solid {tokens.border};
        border-radius: {r}px;
    }}
    QFrame#StartRecentPanel {{
        background-color: {tokens.ribbon_card_bg};
        border: 1px solid {tokens.border};
        border-radius: {r}px;
    }}
    QPushButton#StartActionBtn {{
        background-color: {tokens.button_bg};
        color: {tokens.text};
        border: 1px solid {tokens.border_strong};
        border-radius: {r}px;
        padding: 5px 12px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#StartActionBtn:hover {{
        background-color: {tokens.button_hover};
    }}
    QPushButton#StartActionBtn:disabled {{
        background-color: {tokens.header_bg};
        color: {tokens.subtext};
        border-color: {tokens.border};
    }}
    QPushButton#AboutLinkBtn {{
        background-color: {tokens.header_bg};
        color: {tokens.text};
        border: 1px solid {tokens.border};
        border-radius: {r}px;
        padding: 5px 10px;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#AboutLinkBtn:hover {{
        background-color: {tokens.button_hover};
        border-color: {tokens.border_strong};
    }}
    QPushButton#StartNavBtn {{
        background-color: transparent;
        color: {tokens.rail_text};
        border: 1px solid transparent;
        border-radius: {r}px;
        padding: 7px 10px;
        font-size: 13px;
        font-weight: 500;
        text-align: center;
    }}
    QPushButton#StartNavBtn:hover {{
        background-color: {tokens.rail_hover};
        border-color: {tokens.border};
    }}
    QPushButton#StartNavBtn[active="true"] {{
        background-color: {tokens.rail_active};
        color: {tokens.rail_active_text};
        border: 1px solid {tokens.accent};
        font-weight: 600;
    }}
    QPushButton#StartNavBtn:disabled {{
        background-color: transparent;
        color: {tokens.subtext};
        border: 1px dashed {tokens.border};
    }}
    QPushButton#StartBackBtn {{
        background-color: {tokens.base};
        color: {tokens.rail_text};
        border: 1px solid {tokens.border};
        border-radius: {r}px;
        padding: 4px;
        font-size: 15px;
        font-weight: 600;
    }}
    QPushButton#StartBackBtn:hover {{
        background-color: {tokens.rail_hover};
        border-color: {tokens.accent};
    }}
    QPushButton#StartBackBtn:disabled {{
        background-color: transparent;
        color: {tokens.subtext};
        border: 1px dashed {tokens.border};
    }}
    QPushButton#StartMoreTemplatesCard {{
        background-color: transparent;
        color: {tokens.text};
        border: 1px dashed {tokens.border};
        border-radius: {r + 2}px;
        font-size: 13px;
        font-weight: 500;
    }}
    QPushButton#StartMoreTemplatesCard:hover {{
        background-color: {tokens.button_hover};
        border-color: {tokens.accent};
    }}
    QPushButton#StartPrimaryBtn {{
        background-color: {tokens.accent};
        color: {accent_ink};
        border: 1px solid {tokens.accent};
        border-radius: {r}px;
        padding: 6px 14px;
        font-weight: 600;
    }}
    QPushButton#StartPrimaryBtn:hover {{
        background-color: {tokens.accent_alt};
        border-color: {tokens.accent_alt};
    }}
    QPushButton#StartPrimaryBtn:disabled {{
        background-color: {tokens.header_bg if tokens.name == "high_contrast" else tokens.selection_bg};
        color: {tokens.subtext};
        border-color: {tokens.border};
    }}
    QPushButton#StartTemplateCard {{
        background-color: {tokens.ribbon_card_bg};
        color: {tokens.text};
        border: 1px solid {tokens.border};
        border-radius: {r}px;
        padding: 0px;
        text-align: left;
    }}
    QPushButton#StartTemplateCard:hover {{
        background-color: {tokens.alt_base};
        border-color: {tokens.accent};
    }}
    QFrame#MobileHeaderBar {{
        background-color: {tokens.toolbar_bg};
        border-bottom: 1px solid {tokens.border};
    }}
    QLabel#MobileHeaderTitle {{
        color: {tokens.text};
        font-size: 14px;
        font-weight: 600;
    }}
    QToolButton#MobileHeaderBtn {{
        background-color: transparent;
        color: {tokens.text};
        border: 1px solid transparent;
        border-radius: {r}px;
        padding: 4px;
        font-size: 14px;
        font-weight: 600;
    }}
    QToolButton#MobileHeaderBtn:hover {{
        background-color: {tokens.button_hover};
        border-color: {tokens.border};
    }}
    QWidget#RibbonHost {{
        background-color: {tokens.toolbar_bg};
    }}
    QFrame#RibbonTabStrip {{
        background-color: {tokens.toolbar_bg};
        border-bottom: 1px solid {tokens.border};
    }}
    QWidget#RibbonTabInner, QWidget#RibbonBodyInner {{
        background-color: transparent;
    }}
    QPushButton#RibbonFileBtn {{
        background-color: {tokens.accent};
        color: {accent_ink};
        border: 1px solid {tokens.accent};
        border-radius: {r}px;
        padding: 3px 12px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#RibbonFileBtn:hover {{
        background-color: {tokens.accent_alt};
        border-color: {tokens.accent_alt};
    }}
    QPushButton#RibbonTabBtn {{
        background-color: transparent;
        color: {tokens.subtext};
        border: 1px solid transparent;
        border-bottom: none;
        border-top-left-radius: {r}px;
        border-top-right-radius: {r}px;
        border-bottom-left-radius: 0px;
        border-bottom-right-radius: 0px;
        padding: 4px 12px;
        font-size: 13px;
        font-weight: 500;
    }}
    QPushButton#RibbonTabBtn:hover {{
        background-color: {tokens.button_hover};
        color: {tokens.text};
    }}
    QPushButton#RibbonTabBtn[active="true"] {{
        background-color: {tokens.base};
        color: {tokens.text};
        border-top: 1px solid {tokens.border};
        border-left: 1px solid {tokens.border};
        border-right: 1px solid {tokens.border};
        border-bottom: none;
        font-weight: 600;
    }}
    QToolButton#RibbonBigBtn {{
        background-color: transparent;
        color: {tokens.text};
        border: 1px solid transparent;
        border-radius: {r}px;
        padding: 3px 7px;
        font-size: 11px;
        font-weight: 500;
    }}
    QToolButton#RibbonBigBtn:hover {{
        background-color: {tokens.button_hover};
        border-color: {tokens.border};
    }}
    QToolButton#RibbonBigBtn:checked {{
        background-color: {tokens.selection_bg};
        color: {tokens.selection_text};
        border-color: {tokens.accent};
    }}
    QToolButton#RibbonBigBtn:disabled {{
        color: {tokens.subtext};
    }}
    QFrame#RibbonSep {{
        background-color: {tokens.border};
    }}
    QFrame#RibbonBodyFrame {{
        background-color: {tokens.base};
        border-bottom: 1px solid {tokens.border};
    }}
    QFrame#RibbonCardFrame {{
        background-color: transparent;
        border: none;
    }}
    QScrollArea#RibbonBodyScroll {{
        background-color: transparent;
        border: none;
    }}
    QToolButton#RibbonQuickBtn, QToolButton#RibbonCollapseBtn {{
        background-color: {tokens.button_bg};
        color: {tokens.text};
        border: 1px solid {tokens.border};
        border-radius: {r}px;
        padding: 2px 8px;
        font-size: 11px;
        font-weight: 600;
    }}
    QToolButton#RibbonQuickBtn:hover, QToolButton#RibbonCollapseBtn:hover {{
        background-color: {tokens.button_hover};
        border-color: {tokens.accent};
    }}
    QToolButton#RibbonIconBtn {{
        background-color: transparent;
        color: {tokens.text};
        border: 1px solid transparent;
        border-radius: {r}px;
        padding: 0px;
    }}
    QToolButton#RibbonIconBtn:hover {{
        background-color: {tokens.button_hover};
        border-color: {tokens.border};
    }}
    QToolButton#RibbonIconBtn:checked {{
        background-color: {tokens.selection_bg};
        color: {tokens.selection_text};
        border-color: {tokens.accent};
    }}
    QToolButton#RibbonIconBtn:disabled {{
        color: {tokens.subtext};
    }}
    QToolButton#RibbonToolBtn, QPushButton#RibbonToolBtn {{
        background-color: transparent;
        color: {tokens.text};
        border: 1px solid transparent;
        border-radius: {r}px;
        padding: 3px 7px;
        font-size: 11px;
        font-weight: 500;
    }}
    QToolButton#RibbonToolBtn:hover, QPushButton#RibbonToolBtn:hover {{
        background-color: {tokens.button_hover};
        border-color: {tokens.border};
    }}
    QToolButton#RibbonToolBtn:checked, QPushButton#RibbonToolBtn:checked {{
        background-color: {tokens.selection_bg};
        color: {tokens.selection_text};
        border-color: {tokens.accent};
    }}
    QToolButton#RibbonToolBtn:disabled {{
        color: {tokens.subtext};
    }}
    QPushButton#RibbonQuickExportBtn {{
        background-color: {tokens.button_bg};
        color: {tokens.text};
        border: 1px solid {tokens.border};
        border-radius: {r}px;
        padding: 2px 10px;
        font-size: 11px;
        font-weight: 500;
    }}
    QPushButton#RibbonQuickExportBtn:hover {{
        background-color: {tokens.button_hover};
        border-color: {tokens.accent};
    }}
    QFrame#RibbonGroup {{
        background-color: transparent;
        border: none;
        border-right: 1px solid {tokens.border};
    }}
    QLabel#RibbonGroupCaption {{
        color: {tokens.subtext};
        font-size: 10px;
        font-weight: 500;
    }}
    QToolButton#RibbonBtn, QPushButton#RibbonBtn {{
        background-color: {tokens.button_bg};
        color: {tokens.text};
        border: 1px solid {tokens.border};
        border-radius: {r}px;
        padding: 3px 9px;
        font-size: 12px;
        font-weight: 500;
    }}
    QToolButton#RibbonBadgeBtn {{
        background-color: transparent;
        color: {tokens.text};
        border: 1px solid transparent;
        border-radius: {r}px;
        padding: 0px 2px;
        font-size: 13px;
        font-weight: 700;
    }}
    QToolButton#RibbonBtn:hover, QPushButton#RibbonBtn:hover, QToolButton#RibbonBadgeBtn:hover {{
        background-color: {tokens.button_hover};
        border-color: {tokens.border};
    }}
    QToolButton#RibbonBtn:checked, QPushButton#RibbonBtn:checked, QToolButton#RibbonBadgeBtn:checked {{
        background-color: {tokens.selection_bg};
        color: {tokens.selection_text};
        border-color: {tokens.accent};
        font-weight: 700;
    }}
    QScrollArea#SettingsCatStrip {{
        background-color: transparent;
        border: none;
    }}
    QPushButton#SettingsCatPill {{
        background-color: {tokens.base};
        color: {tokens.text};
        border: 1px solid {tokens.border};
        border-radius: {r}px;
        padding: 5px 12px;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#SettingsCatPill:hover {{
        background-color: {tokens.button_hover};
        border-color: {tokens.border_strong};
    }}
    QPushButton#SettingsCatPill[active="true"] {{
        background-color: {tokens.selection_bg};
        color: {tokens.selection_text};
        border: 1.5px solid {tokens.accent};
        font-weight: 600;
    }}
    QWidget#SettingsViewRoot, QWidget#SettingsPageInner, QWidget#SettingsNavInner, QWidget#StartNavHost {{
        background-color: transparent;
    }}
    QFrame#SettingsNavRail {{
        background-color: {tokens.header_bg};
        border-right: 1px solid {tokens.border};
    }}
    QFrame#SettingsNavRail[compact="true"] {{
        border-right: none;
        border-bottom: 1px solid {tokens.border};
    }}
    QLabel#SettingsRailTitle {{
        color: {tokens.subtext};
        padding-left: 6px;
    }}
    QPushButton#SettingsNavBtn {{
        background-color: transparent;
        color: {tokens.text};
        border: 1px solid transparent;
        border-radius: {r}px;
        padding: 6px 10px;
        font-size: 12px;
        font-weight: 500;
        text-align: left;
    }}
    QPushButton#SettingsNavBtn:hover {{
        background-color: {tokens.button_hover};
        border-color: {tokens.border};
    }}
    QPushButton#SettingsNavBtn[active="true"] {{
        background-color: {tokens.selection_bg};
        color: {tokens.selection_text};
        border: 1px solid {tokens.accent};
        font-weight: 600;
    }}
    QFrame#SettingsCard {{
        background-color: {tokens.base};
        border: 1px solid {tokens.border};
        border-radius: {r + 2}px;
    }}
    QLabel#SettingsCardTitle {{
        color: {tokens.accent};
    }}
    QFrame#SettingsRowDivider {{
        background-color: {tokens.border};
    }}
    QLabel#SettingsRowHint {{
        color: {tokens.subtext};
        font-size: 11px;
    }}
    QPushButton#SettingsPillBtn {{
        background-color: {tokens.button_bg};
        color: {tokens.text};
        border: 1px solid {tokens.border};
        border-radius: {r}px;
        padding: 4px 10px;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#SettingsPillBtn:hover {{
        background-color: {tokens.button_hover};
        border-color: {tokens.accent};
    }}
    QPushButton#SettingsPillBtn[active="true"] {{
        background-color: {tokens.selection_bg};
        color: {tokens.selection_text};
        border: 1.5px solid {tokens.accent};
        font-weight: 700;
    }}
    QPushButton#SettingsResetBtn {{
        background-color: {tokens.base};
        color: {tokens.text};
        border: 1px solid {tokens.border_strong};
        border-radius: {r}px;
        padding: 5px 12px;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#ExportFormatRow {{
        background-color: {tokens.base};
        border: 1px solid {tokens.border};
        border-radius: {r}px;
        padding: 0px;
        text-align: left;
    }}
    QPushButton#ExportFormatRow:hover {{
        background-color: {tokens.button_hover};
        border-color: {tokens.accent};
    }}
    QPushButton#ExportFormatRow:checked, QPushButton#ExportFormatRow[active="true"] {{
        background-color: {tokens.selection_bg};
        border: 2px solid {tokens.accent};
    }}
    QLabel#ExportFormatTitle {{
        color: {tokens.text};
        font-size: 12px;
        font-weight: 600;
        background: transparent;
    }}
    QLabel#ExportFormatTitle[active="true"] {{
        color: {tokens.selection_text};
    }}
    QLabel#ExportFormatDesc {{
        color: {tokens.subtext};
        font-size: 12px;
        background: transparent;
    }}
    QLabel#ExportFormatDesc[active="true"] {{
        color: {tokens.selection_text};
    }}
    QWidget#PrintPreviewHost, QWidget#PrintControlsHost {{
        background-color: transparent;
    }}
    QLabel#MeshStatePill {{
        padding: 2px 8px;
        border-radius: 10px;
        font-size: 11px;
        font-weight: 600;
        background-color: {tokens.header_bg};
        color: {tokens.subtext};
        border: 1px solid {tokens.border};
    }}
    QLabel#MeshStatePill[state="on"] {{
        background-color: {tokens.success};
        color: #FFFFFF;
        border-color: {tokens.success};
    }}
    QLabel#MeshStatePill[state="error"] {{
        background-color: {tokens.danger};
        color: #FFFFFF;
        border-color: {tokens.danger};
    }}
    QScrollArea#PrintPreviewScroll {{
        background-color: {tokens.header_bg};
        border: 1px solid {tokens.border};
        border-radius: {r + 2}px;
    }}
    QFrame#PrintPageCard {{
        background-color: {tokens.base};
        border: 1px solid {tokens.border};
        border-radius: {r}px;
    }}
    QScrollBar:vertical {{
        background: {tokens.header_bg};
        width: 12px;
        margin: 0px;
        border-left: 1px solid {tokens.border};
    }}
    QScrollBar::handle:vertical {{
        background: {tokens.border_strong};
        min-height: 28px;
        border-radius: 4px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {tokens.accent};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
        background: transparent;
    }}
    QScrollBar:horizontal {{
        background: {tokens.header_bg};
        height: 12px;
        margin: 0px;
        border-top: 1px solid {tokens.border};
    }}
    QScrollBar::handle:horizontal {{
        background: {tokens.border_strong};
        min-width: 28px;
        border-radius: 4px;
        margin: 2px;
    }}
    QScrollBar::handle:horizontal:hover {{
        background: {tokens.accent};
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        width: 0px;
        background: transparent;
    }}
    """
