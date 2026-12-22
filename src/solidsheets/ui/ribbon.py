"""layout-consistent tabbed Ribbon for SolidSheets (desktop, tablet, and mobile)."""

from __future__ import annotations

import os
from collections.abc import Callable

from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QRect,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QAction,
    QColor,
    QFont,
    QIcon,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from solidsheets.core.formatting import VALID_NUMBER_FORMATS, CellFormat
from solidsheets.ui.actions import ActionRegistry
from solidsheets.ui.icons import chevron_icon, line_icon, more_vert_icon
from solidsheets.ui.start_screen import _app_icon_pixmap
from solidsheets.ui.theme import LIGHT, ThemeTokens
from solidsheets.ui.touch_scroll import install_touch_scroll

RIBBON_TABS: tuple[tuple[str, str], ...] = (
    ("file", "menu_file"),
    ("home", "ribbon_tab_home"),
    ("insert", "ribbon_tab_insert"),
    ("formulas", "ribbon_tab_formulas"),
    ("data", "ribbon_tab_data"),
    ("charts", "charts_menu"),
    ("view", "ribbon_tab_view"),
    ("help", "ribbon_tab_help"),
)

DESKTOP_BODY_HEIGHT = 64
MOBILE_BODY_HEIGHT_COMPACT = 64
MOBILE_BODY_HEIGHT = 74


def _is_offscreen() -> bool:
    return os.environ.get("QT_QPA_PLATFORM", "").lower() == "offscreen"


def _swatch_menu_icon(hex_color: str, border_color: str) -> QIcon:
    pix = QPixmap(14, 14)
    pix.fill(QColor(hex_color) if hex_color else QColor(border_color))
    return QIcon(pix)


def _letter_swatch_icon(
    glyph: str,
    bar_color: str,
    ink_color: str,
    *,
    fill_glyph: bool = False,
    size: int = 20,
) -> QIcon:
    """Draw a crisp layout-consistent A/fill button icon with a live color bar beneath."""
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    if fill_glyph:
        p.setPen(QPen(QColor(ink_color), 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(QColor(bar_color) if bar_color else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(4, 3, 11, 9, 2.0, 2.0)
        p.drawLine(QPointF(15, 7), QPointF(17, 11))
    else:
        font = QFont()
        font.setPixelSize(13)
        font.setWeight(QFont.Weight.Bold)
        p.setFont(font)
        p.setPen(QColor(ink_color))
        p.drawText(0, 0, size, size - 5, int(Qt.AlignmentFlag.AlignCenter), glyph)
    bar_hex = bar_color or ink_color
    p.fillRect(2, size - 4, size - 4, 3, QColor(bar_hex))
    p.end()
    return QIcon(pix)


class _RibbonTabButton(QPushButton):
    """Ribbon tab button painting its own active bottom underline (matching desktop layout)."""

    def __init__(self, text: str, tokens: ThemeTokens, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._tokens = tokens
        self._active = False
        self._suppress_bar = False
        self.setObjectName("RibbonTabBtn")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(30)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

    def set_active(self, active: bool) -> None:
        self._active = bool(active)
        self.setProperty("active", self._active)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def set_suppress_bar(self, suppress: bool) -> None:
        self._suppress_bar = bool(suppress)
        self.update()

    def set_tokens(self, tokens: ThemeTokens) -> None:
        self._tokens = tokens
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        super().paintEvent(event)
        if self._active and not self._suppress_bar:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            p.fillRect(
                QRect(4, self.height() - 3, max(12, self.width() - 8), 2),
                QColor(self._tokens.accent),
            )
            p.end()


class _ColorSwatchButton(QToolButton):
    """Flat borderless desktop layout swatch button showing live color bar + dropdown."""

    colorPicked = Signal(object)  # str | None

    def __init__(
        self,
        tooltip: str,
        *,
        is_fill: bool,
        tokens: ThemeTokens,
        translator: Callable[[str], str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._is_fill = is_fill
        self._tokens = tokens
        self._t = translator
        self._current_color: str = tokens.accent if not is_fill else tokens.match_bg
        self.setObjectName("RibbonIconBtn")
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)
        self.setIconSize(QSize(20, 20))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.menu_obj = QMenu(self)
        self.setMenu(self.menu_obj)
        self._refresh_icon()
        self._rebuild_menu()

    def set_color(self, hex_color: str | None) -> None:
        self._current_color = hex_color or ""
        self._refresh_icon()

    def set_tokens(self, tokens: ThemeTokens) -> None:
        self._tokens = tokens
        self._refresh_icon()
        self._rebuild_menu()

    def retranslate(self, tooltip: str, translator: Callable[[str], str]) -> None:
        self._t = translator
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)
        self._rebuild_menu()

    def _refresh_icon(self) -> None:
        bar = self._current_color or (self._tokens.match_bg if self._is_fill else self._tokens.text)
        self.setIcon(
            _letter_swatch_icon("A", bar, self._tokens.text, fill_glyph=self._is_fill, size=20)
        )

    def _rebuild_menu(self) -> None:
        self.menu_obj.clear()
        swatches = self._tokens.cell_bg_swatches if self._is_fill else self._tokens.cell_fg_swatches
        for label, hex_val in swatches:
            act = self.menu_obj.addAction(_swatch_menu_icon(hex_val, self._tokens.border), label)
            val = hex_val or None
            act.triggered.connect(lambda _c=False, v=val: self._emit_pick(v))
        self.menu_obj.addSeparator()
        self.menu_obj.addAction(self._t("fmt_custom_color")).triggered.connect(self._pick_custom)

    def _emit_pick(self, hex_val: str | None) -> None:
        self.set_color(hex_val)
        self.colorPicked.emit(hex_val)

    def _pick_custom(self) -> None:
        chosen = QColorDialog.getColor(parent=self)
        if chosen.isValid():
            self._emit_pick(chosen.name())


class _RibbonGroup(QFrame):
    """Labeled horizontal group container matching  ribbon groups."""

    def __init__(self, caption_key: str, translator: Callable[[str], str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("RibbonGroup")
        self.caption_key = caption_key
        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 4, 8, 3)
        outer.setSpacing(2)

        self.row = QHBoxLayout()
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(3)
        self.row.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        outer.addLayout(self.row, 1)

        self.caption_lbl = QLabel(translator(caption_key), self)
        self.caption_lbl.setObjectName("RibbonGroupCaption")
        self.caption_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(self.caption_lbl, 0)

    def add_widget(self, w: QWidget) -> None:
        self.row.addWidget(w)

    def retranslate(self, translator: Callable[[str], str]) -> None:
        self.caption_lbl.setText(translator(self.caption_key))


class SolidSheetsRibbon(QWidget):
    """Borderless layout-consistent Ribbon with real File tab, sliding underline, and icons."""

    fileClicked = Signal()
    infoClicked = Signal()
    printClicked = Signal()
    exportClicked = Signal()
    optionsClicked = Signal()
    commandPaletteClicked = Signal()
    chartsToggleClicked = Signal()
    formulaPresetRequested = Signal(str)
    fxPopupRequested = Signal()
    numberFormatChanged = Signal(str)
    fgColorChanged = Signal(object)
    bgColorChanged = Signal(object)

    def __init__(
        self,
        registry: ActionRegistry,
        translator: Callable[[str], str],
        tokens: ThemeTokens = LIGHT,
        populate_mobile_menu: Callable[[QMenu], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("RibbonHost")
        self._registry = registry
        self._t = translator
        self._tokens = tokens
        self._mobile = False
        self._touch_mode = False
        self._mobile_density = "auto"
        self._collapsed = False
        self._animations_enabled = True
        self._active_tab = "home"
        self._groups: list[_RibbonGroup] = []
        self._tab_btns: dict[str, _RibbonTabButton] = {}
        self._action_btns: list[tuple[QToolButton, str, str]] = []  # (btn, fixed_text, icon_name)
        self._action_links: list[tuple[QToolButton, QAction, str, bool]] = []  # (btn, act, fixed, icon_only)
        self._custom_icon_btns: list[tuple[QToolButton, str]] = []
        self._tab_indices: dict[str, int] = {}
        self._indicator_start = QRect()
        self._indicator_end = QRect()
        del populate_mobile_menu

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 1. Mobile Header Bar: [SS icon] [Centered Title] [</>] [⋮]
        self.mobile_header = QFrame(self)
        self.mobile_header.setObjectName("MobileHeaderBar")
        self.mobile_header.setFixedHeight(44)
        mh_lay = QHBoxLayout(self.mobile_header)
        mh_lay.setContentsMargins(8, 2, 6, 2)
        mh_lay.setSpacing(6)

        self.mobile_home_btn = QToolButton(self.mobile_header)
        self.mobile_home_btn.setObjectName("MobileHeaderBtn")
        self.mobile_home_btn.setIcon(QIcon(_app_icon_pixmap(24, tokens)))
        self.mobile_home_btn.setIconSize(QSize(24, 24))
        self.mobile_home_btn.setFixedSize(36, 36)
        self.mobile_home_btn.setToolTip(translator("start_home"))
        self.mobile_home_btn.setAccessibleName(translator("start_home"))
        self.mobile_home_btn.clicked.connect(self.fileClicked.emit)

        self.mobile_title_lbl = QLabel("SolidSheets", self.mobile_header)
        self.mobile_title_lbl.setObjectName("MobileHeaderTitle")
        self.mobile_title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.mobile_cmd_btn = QToolButton(self.mobile_header)
        self.mobile_cmd_btn.setObjectName("MobileHeaderBtn")
        self.mobile_cmd_btn.setIcon(line_icon("devtools", tokens.text, 18))
        self.mobile_cmd_btn.setIconSize(QSize(18, 18))
        self.mobile_cmd_btn.setFixedSize(36, 36)
        self.mobile_cmd_btn.setToolTip(translator("command_palette"))
        self.mobile_cmd_btn.setAccessibleName(translator("command_palette"))
        self.mobile_cmd_btn.clicked.connect(self.commandPaletteClicked.emit)

        self.mobile_more_btn = QToolButton(self.mobile_header)
        self.mobile_more_btn.setObjectName("MobileHeaderBtn")
        self.mobile_more_btn.setIcon(more_vert_icon(tokens.text, 18))
        self.mobile_more_btn.setIconSize(QSize(18, 18))
        self.mobile_more_btn.setFixedSize(36, 36)
        self.mobile_more_btn.setToolTip(translator("mobile_menu_tooltip"))
        self.mobile_more_btn.setAccessibleName(translator("mobile_menu_name"))
        self.mobile_more_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.mobile_overflow_menu = QMenu(self.mobile_more_btn)
        self.mobile_overflow_menu.aboutToShow.connect(self._build_mobile_overflow_menu)
        self.mobile_more_btn.setMenu(self.mobile_overflow_menu)

        mh_lay.addWidget(self.mobile_home_btn)
        mh_lay.addWidget(self.mobile_title_lbl, 1)
        mh_lay.addWidget(self.mobile_cmd_btn)
        mh_lay.addWidget(self.mobile_more_btn)
        self.mobile_header.setVisible(False)
        root.addWidget(self.mobile_header)

        # 2. Top Tab Strip (matching desktop reference layout: [SS] [File Home Insert ...])
        self.tab_strip = QFrame(self)
        self.tab_strip.setObjectName("RibbonTabStrip")
        self.tab_strip.setFixedHeight(38)
        ts_lay = QHBoxLayout(self.tab_strip)
        ts_lay.setContentsMargins(8, 2, 8, 0)
        ts_lay.setSpacing(6)

        self.desktop_home_btn = QToolButton(self.tab_strip)
        self.desktop_home_btn.setObjectName("MobileHeaderBtn")
        self.desktop_home_btn.setIcon(QIcon(_app_icon_pixmap(22, tokens)))
        self.desktop_home_btn.setIconSize(QSize(22, 22))
        self.desktop_home_btn.setFixedSize(28, 28)
        self.desktop_home_btn.setToolTip(translator("start_home"))
        self.desktop_home_btn.setAccessibleName(translator("start_home"))
        self.desktop_home_btn.clicked.connect(self.fileClicked.emit)
        ts_lay.addWidget(self.desktop_home_btn)

        # Keep alias pointing to File tab button for backwards compat
        self._tab_scroll = QScrollArea(self.tab_strip)
        self._tab_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._tab_scroll.setWidgetResizable(True)
        self._tab_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._tab_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._tab_scroll.setFixedHeight(34)
        install_touch_scroll(self._tab_scroll, horizontal=True, vertical=False)

        self._tab_inner = QWidget(self._tab_scroll)
        self._tab_inner.setObjectName("RibbonTabInner")
        tab_row = QHBoxLayout(self._tab_inner)
        tab_row.setContentsMargins(0, 0, 0, 2)
        tab_row.setSpacing(4)
        for tab_id, key in RIBBON_TABS:
            btn = _RibbonTabButton(self._clean_label(key), tokens, self._tab_inner)
            btn.clicked.connect(lambda _c=False, tid=tab_id: self.set_active_tab(tid, animate=True))
            tab_row.addWidget(btn)
            self._tab_btns[tab_id] = btn
        tab_row.addStretch(1)
        self._tab_scroll.setWidget(self._tab_inner)
        self.file_btn = self._tab_btns["file"]

        self._tab_indicator = QWidget(self._tab_inner)
        self._tab_indicator.setObjectName("RibbonTabIndicator")
        self._tab_indicator.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._tab_indicator.hide()
        self._indicator_anim = QVariantAnimation(self)
        self._indicator_anim.setDuration(140)
        self._indicator_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._indicator_anim.setStartValue(0.0)
        self._indicator_anim.setEndValue(1.0)
        self._indicator_anim.valueChanged.connect(self._on_indicator_tick)
        self._indicator_anim.finished.connect(self._on_indicator_finished)

        ts_lay.addWidget(self._tab_scroll, 1)

        # Right-side header controls matching desktop layout: devtools icon | Charts | [Export] | ^
        self.quick_cmd_btn = QToolButton(self.tab_strip)
        self.quick_cmd_btn.setObjectName("RibbonIconBtn")
        self.quick_cmd_btn.setIcon(line_icon("devtools", tokens.text, 16))
        self.quick_cmd_btn.setIconSize(QSize(16, 16))
        self.quick_cmd_btn.setFixedSize(28, 26)
        self.quick_cmd_btn.setToolTip(translator("command_palette"))
        self.quick_cmd_btn.setAccessibleName(translator("command_palette"))
        self.quick_cmd_btn.clicked.connect(self.commandPaletteClicked.emit)
        ts_lay.addWidget(self.quick_cmd_btn)

        self.quick_charts_btn = QToolButton(self.tab_strip)
        self.quick_charts_btn.setObjectName("RibbonToolBtn")
        self.quick_charts_btn.setText(translator("charts_menu"))
        self.quick_charts_btn.setToolTip(translator("graph_log"))
        self.quick_charts_btn.setAccessibleName(translator("graph_log"))
        self.quick_charts_btn.setFixedHeight(26)
        self.quick_charts_btn.clicked.connect(self.chartsToggleClicked.emit)
        ts_lay.addWidget(self.quick_charts_btn)

        self.quick_export_btn = QPushButton(translator("start_export"), self.tab_strip)
        self.quick_export_btn.setObjectName("RibbonQuickExportBtn")
        self.quick_export_btn.setFixedHeight(26)
        self.quick_export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.quick_export_btn.clicked.connect(self.exportClicked.emit)
        ts_lay.addWidget(self.quick_export_btn)

        self.collapse_btn = QToolButton(self.tab_strip)
        self.collapse_btn.setObjectName("RibbonIconBtn")
        self.collapse_btn.setFixedSize(26, 26)
        self.collapse_btn.setIcon(chevron_icon(tokens.text, up=True, size=11))
        self.collapse_btn.setToolTip(translator("ribbon_collapse"))
        self.collapse_btn.setAccessibleName(translator("ribbon_collapse"))
        self.collapse_btn.clicked.connect(lambda: self.set_collapsed(not self._collapsed, animate=True))
        ts_lay.addWidget(self.collapse_btn)

        root.addWidget(self.tab_strip)

        # 3. Uniform-Height Body Area with horizontal kinetic scroll
        self._body_container = QFrame(self)
        self._body_container.setObjectName("RibbonBodyFrame")
        self._body_container.setFixedHeight(DESKTOP_BODY_HEIGHT)
        bc_lay = QVBoxLayout(self._body_container)
        bc_lay.setContentsMargins(0, 0, 0, 0)
        bc_lay.setSpacing(0)

        self._body_stack = QStackedWidget(self._body_container)
        bc_lay.addWidget(self._body_stack)
        self._build_pages()
        root.addWidget(self._body_container)

        self._fade_anim: QVariantAnimation | None = None
        self._collapse_anim = QVariantAnimation(self)
        self._collapse_anim.setDuration(160)
        self._collapse_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._collapse_anim.valueChanged.connect(lambda v: self._body_container.setFixedHeight(int(v)))

        self.set_tokens(tokens)
        self.set_active_tab("home", animate=False)

    def _build_mobile_overflow_menu(self) -> None:
        menu = self.mobile_overflow_menu
        menu.clear()
        t = self._t
        items: tuple[tuple[str, Callable[[], None]], ...] = (
            (t("charts_menu"), self.chartsToggleClicked.emit),
            (t("start_export"), self.exportClicked.emit),
            (t("start_info"), self.infoClicked.emit),
            (t("print_action"), self.printClicked.emit),
            (t("find").replace("&", "").rstrip("."), lambda: self._registry.get("edit.find").trigger()),
            (t("stats_action").replace("&", "").rstrip("."), lambda: self._registry.get("tools.stats").trigger()),
            (t("start_options"), self.optionsClicked.emit),
            (t("start_about"), lambda: self._registry.get("help.about").trigger()),
        )
        for label, handler in items:
            act = menu.addAction(label)
            act.triggered.connect(lambda _c=False, h=handler: h())

    def _clean_label(self, key: str) -> str:
        return self._t(key).replace("&", "").rstrip(".")

    def _wrap_tab_scroll(self, inner: QWidget) -> QScrollArea:
        area = QScrollArea(self._body_stack)
        area.setObjectName("RibbonBodyScroll")
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(inner)
        install_touch_scroll(area, horizontal=True, vertical=False)
        return area

    def _action_tooltip(self, act: QAction) -> str:
        clean = act.text().replace("&", "").rstrip(".")
        sc = act.shortcut().toString()
        return f"{clean} ({sc})" if sc else clean

    def _make_action_btn(
        self,
        action_id: str,
        parent: QWidget,
        *,
        icon_name: str = "",
        short_text: str | None = None,
        icon_only: bool = False,
        large: bool = False,
        compact_badge: bool = False,
    ) -> QToolButton:
        act = self._registry.get(action_id)
        btn = QToolButton(parent)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clean_text = act.text().replace("&", "").rstrip(".")
        label = short_text if short_text is not None else clean_text
        if icon_name:
            sz = 15 if large else 18
            btn.setIcon(line_icon(icon_name, self._tokens.text, sz))
            btn.setIconSize(QSize(sz, sz))
        if icon_only:
            btn.setObjectName("RibbonIconBtn")
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            btn.setText("")
            btn.setFixedSize(30, 30)
        elif large:
            btn.setObjectName("RibbonToolBtn")
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            btn.setText(label)
            btn.setMinimumHeight(32)
        elif compact_badge:
            btn.setObjectName("RibbonBadgeBtn")
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            btn.setText(label)
            btn.setFixedSize(30, 30)
        else:
            btn.setObjectName("RibbonToolBtn")
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            btn.setText(label)
            btn.setMinimumHeight(30)

        # Bind manually instead of setDefaultAction() so shared QAction state changes
        # (toolbar hiding or sync_from_cell setChecked) never overwrite ribbon text,
        # badge letters ("B"), or monochrome line icons with blank/truncated action text.
        def _sync_from_action(b: QToolButton = btn, a: QAction = act) -> None:
            b.setCheckable(a.isCheckable())
            if b.isChecked() != a.isChecked():
                b.setChecked(a.isChecked())
            b.setEnabled(a.isEnabled())
            tip = self._action_tooltip(a)
            b.setToolTip(tip)
            b.setAccessibleName(a.text().replace("&", "").rstrip("."))

        _sync_from_action()
        btn.clicked.connect(act.trigger)
        act.changed.connect(_sync_from_action)

        btn.setSizePolicy(
            QSizePolicy.Policy.Fixed if (icon_only or compact_badge) else QSizePolicy.Policy.Minimum,
            QSizePolicy.Policy.Fixed,
        )
        fixed = "" if short_text is None else short_text
        self._action_btns.append((btn, fixed, icon_name))
        self._action_links.append((btn, act, fixed, icon_only))
        return btn

    def _make_large_custom_btn(
        self,
        text: str,
        icon_name: str,
        handler: Callable[[], None],
        parent: QWidget,
    ) -> QToolButton:
        btn = QToolButton(parent)
        btn.setObjectName("RibbonToolBtn")
        btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        btn.setIcon(line_icon(icon_name, self._tokens.text, 15))
        btn.setIconSize(QSize(15, 15))
        btn.setText(text)
        btn.setToolTip(text)
        btn.setAccessibleName(text)
        btn.setMinimumHeight(32)
        btn.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(handler)
        self._custom_icon_btns.append((btn, icon_name))
        return btn

    def _make_custom_btn(
        self,
        text: str,
        tooltip: str,
        handler: Callable[[], None],
        parent: QWidget,
    ) -> QPushButton:
        btn = QPushButton(text, parent)
        btn.setObjectName("RibbonToolBtn")
        btn.setToolTip(tooltip)
        btn.setAccessibleName(tooltip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setMinimumHeight(32)
        btn.clicked.connect(handler)
        return btn

    def _new_group(self, host: QWidget, row: QHBoxLayout, caption_key: str) -> _RibbonGroup:
        grp = _RibbonGroup(caption_key, self._t, host)
        row.addWidget(grp)
        self._groups.append(grp)
        return grp

    def _make_page_host(self) -> tuple[QWidget, QHBoxLayout]:
        host = QWidget(self._body_stack)
        host.setObjectName("RibbonBodyInner")
        row = QHBoxLayout(host)
        row.setContentsMargins(6, 0, 6, 0)
        row.setSpacing(2)
        return host, row

    def _build_pages(self) -> None:
        # 0. File (exact desktop reference layout layout!)
        fl, flrow = self._make_page_host()
        g_doc = self._new_group(fl, flrow, "ribbon_grp_document")
        g_doc.add_widget(self._make_action_btn("file.new", g_doc, icon_name="new", large=True))
        g_doc.add_widget(self._make_action_btn("file.open", g_doc, icon_name="open", large=True))
        g_sav = self._new_group(fl, flrow, "save")
        g_sav.add_widget(self._make_action_btn("file.save", g_sav, icon_name="save", large=True))
        g_sav.add_widget(self._make_action_btn("file.save_as", g_sav, icon_name="save_as", large=True))
        g_sav.add_widget(
            self._make_action_btn(
                "file.print_preview",
                g_sav,
                icon_name="print",
                short_text=self._t("print_action"),
                large=True,
            )
        )
        g_un = self._new_group(fl, flrow, "undo")
        g_un.add_widget(self._make_action_btn("edit.undo", g_un, icon_name="undo", icon_only=True))
        g_un.add_widget(self._make_action_btn("edit.redo", g_un, icon_name="redo", icon_only=True))
        g_set = self._new_group(fl, flrow, "settings_title")
        self._file_options_btn = self._make_large_custom_btn(
            self._t("start_options"), "settings", self.optionsClicked.emit, g_set
        )
        g_set.add_widget(self._file_options_btn)
        flrow.addStretch(1)
        self._tab_indices["file"] = self._body_stack.addWidget(self._wrap_tab_scroll(fl))

        # 1. Home
        home, hrow = self._make_page_host()
        g_clip = self._new_group(home, hrow, "ribbon_grp_clipboard")
        g_clip.add_widget(self._make_action_btn("edit.paste", g_clip, icon_name="paste", large=True))
        g_clip.add_widget(self._make_action_btn("edit.copy", g_clip, icon_name="copy", icon_only=True))
        g_clip.add_widget(self._make_action_btn("edit.cut", g_clip, icon_name="cut", icon_only=True))
        g_clip.add_widget(self._make_action_btn("edit.undo", g_clip, icon_name="undo", icon_only=True))
        g_clip.add_widget(self._make_action_btn("edit.redo", g_clip, icon_name="redo", icon_only=True))

        g_style = self._new_group(home, hrow, "ribbon_grp_style")
        b_bold = self._make_action_btn("fmt.bold", g_style, short_text="B", compact_badge=True)
        bf = QFont(b_bold.font())
        bf.setBold(True)
        b_bold.setFont(bf)
        b_ital = self._make_action_btn("fmt.italic", g_style, short_text="I", compact_badge=True)
        itf = QFont(b_ital.font())
        itf.setItalic(True)
        b_ital.setFont(itf)
        b_und = self._make_action_btn("fmt.underline", g_style, short_text="U", compact_badge=True)
        unf = QFont(b_und.font())
        unf.setUnderline(True)
        b_und.setFont(unf)
        g_style.add_widget(b_bold)
        g_style.add_widget(b_ital)
        g_style.add_widget(b_und)

        self.fg_swatch = _ColorSwatchButton(
            self._t("fmt_text_color"), is_fill=False, tokens=self._tokens, translator=self._t, parent=g_style
        )
        self.fg_swatch.setMinimumSize(32, 32)
        self.fg_swatch.colorPicked.connect(self.fgColorChanged.emit)
        self.bg_swatch = _ColorSwatchButton(
            self._t("fmt_fill_color"), is_fill=True, tokens=self._tokens, translator=self._t, parent=g_style
        )
        self.bg_swatch.setMinimumSize(32, 32)
        self.bg_swatch.colorPicked.connect(self.bgColorChanged.emit)
        g_style.add_widget(self.fg_swatch)
        g_style.add_widget(self.bg_swatch)

        g_align = self._new_group(home, hrow, "ribbon_grp_align")
        for aid, short in (("fmt.align_left", "L"), ("fmt.align_center", "C"), ("fmt.align_right", "R")):
            g_align.add_widget(self._make_action_btn(aid, g_align, short_text=short, compact_badge=True))

        g_num = self._new_group(home, hrow, "ribbon_grp_number")
        self.num_fmt_combo = QComboBox(g_num)
        self.num_fmt_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.num_fmt_combo.setMinimumWidth(116)
        self.num_fmt_combo.setMinimumHeight(30)
        if (nv := self.num_fmt_combo.view()) is not None:
            install_touch_scroll(nv, horizontal=False, vertical=True)
        self.num_fmt_combo.setToolTip(self._t("fmt_number_format"))
        self.num_fmt_combo.setAccessibleName(self._t("fmt_number_format"))
        self._populate_number_formats()
        self.num_fmt_combo.currentIndexChanged.connect(
            lambda idx: self.numberFormatChanged.emit(str(self.num_fmt_combo.itemData(idx)))
        )
        g_num.add_widget(self.num_fmt_combo)
        g_num.add_widget(self._make_action_btn("fmt.autofit_col", g_num))
        g_num.add_widget(self._make_action_btn("fmt.autofit_row", g_num))
        g_num.add_widget(self._make_action_btn("fmt.clear_format", g_num))

        g_edit = self._new_group(home, hrow, "ribbon_grp_editing")
        g_edit.add_widget(self._make_action_btn("edit.find", g_edit))
        g_edit.add_widget(self._make_action_btn("edit.replace", g_edit))
        g_edit.add_widget(self._make_action_btn("edit.goto", g_edit))
        g_edit.add_widget(self._make_action_btn("edit.select_all", g_edit))
        hrow.addStretch(1)
        self._tab_indices["home"] = self._body_stack.addWidget(self._wrap_tab_scroll(home))

        # 2. Insert
        ins, irow = self._make_page_host()
        g_rows = self._new_group(ins, irow, "rows")
        for aid in ("insert.row_above", "insert.row_below", "insert.delete_row"):
            g_rows.add_widget(self._make_action_btn(aid, g_rows))
        g_cols = self._new_group(ins, irow, "columns")
        for aid in ("insert.col_left", "insert.col_right", "insert.delete_col"):
            g_cols.add_widget(self._make_action_btn(aid, g_cols))
        g_sheets = self._new_group(ins, irow, "ribbon_grp_sheets")
        g_sheets.add_widget(self._make_action_btn("insert.sheet_add", g_sheets))
        g_sheets.add_widget(self._make_action_btn("insert.sheet_duplicate", g_sheets))
        irow.addStretch(1)
        self._tab_indices["insert"] = self._body_stack.addWidget(self._wrap_tab_scroll(ins))

        # 3. Formulas
        frm, frow = self._make_page_host()
        g_fx = self._new_group(frm, frow, "ribbon_grp_functions")
        self._fx_btn = self._make_custom_btn(
            "fx", self._t("fx_tooltip"), self.fxPopupRequested.emit, g_fx
        )
        fx_font = QFont(self._fx_btn.font())
        fx_font.setItalic(True)
        fx_font.setBold(True)
        self._fx_btn.setFont(fx_font)
        g_fx.add_widget(self._fx_btn)
        for fn_name in ("SUM", "AVERAGE", "COUNT", "MIN", "MAX", "IF"):
            btn = self._make_custom_btn(
                fn_name,
                f"={fn_name}()",
                lambda _c=False, f=fn_name: self.formulaPresetRequested.emit(f),
                g_fx,
            )
            g_fx.add_widget(btn)
        g_calc = self._new_group(frm, frow, "ribbon_grp_calculation")
        g_calc.add_widget(self._make_action_btn("tools.recalculate", g_calc))
        g_calc.add_widget(self._make_action_btn("edit.fill_down", g_calc))
        g_calc.add_widget(self._make_action_btn("edit.fill_right", g_calc))
        frow.addStretch(1)
        self._tab_indices["formulas"] = self._body_stack.addWidget(self._wrap_tab_scroll(frm))

        # 4. Data
        dat, drow = self._make_page_host()
        g_an = self._new_group(dat, drow, "ribbon_grp_analysis")
        g_an.add_widget(self._make_action_btn("tools.stats", g_an))
        g_dclip = self._new_group(dat, drow, "ribbon_grp_clipboard")
        g_dclip.add_widget(self._make_action_btn("edit.paste_values", g_dclip))
        g_dclip.add_widget(self._make_action_btn("edit.clear_contents", g_dclip))
        g_dclip.add_widget(self._make_action_btn("edit.select_used", g_dclip))
        drow.addStretch(1)
        self._tab_indices["data"] = self._body_stack.addWidget(self._wrap_tab_scroll(dat))

        # 5. Charts
        cht, crow = self._make_page_host()
        g_ins_ch = self._new_group(cht, crow, "charts_menu")
        for aid in (
            "chart.line",
            "chart.bar",
            "chart.pie",
            "chart.point",
            "chart.histogram",
            "chart.regression",
        ):
            g_ins_ch.add_widget(self._make_action_btn(aid, g_ins_ch))
        g_pan = self._new_group(cht, crow, "ribbon_grp_panel")
        g_pan.add_widget(self._make_action_btn("view.toggle_dock", g_pan))
        g_pan.add_widget(self._make_action_btn("chart.clear", g_pan))
        crow.addStretch(1)
        self._tab_indices["charts"] = self._body_stack.addWidget(self._wrap_tab_scroll(cht))

        # 6. View
        vw, vrow = self._make_page_host()
        g_fr = self._new_group(vw, vrow, "ribbon_grp_freeze")
        g_fr.add_widget(self._make_action_btn("view.freeze_row", g_fr))
        g_fr.add_widget(self._make_action_btn("view.freeze_col", g_fr))
        g_zm = self._new_group(vw, vrow, "zoom_slider_name")
        g_zm.add_widget(self._make_action_btn("view.zoom_in", g_zm))
        g_zm.add_widget(self._make_action_btn("view.zoom_out", g_zm))
        g_ap = self._new_group(vw, vrow, "settings_tab_appearance")
        g_ap.add_widget(self._make_action_btn("view.cycle_theme", g_ap))
        g_ap.add_widget(self._make_action_btn("tools.settings", g_ap))
        vrow.addStretch(1)
        self._tab_indices["view"] = self._body_stack.addWidget(self._wrap_tab_scroll(vw))

        # 7. Help
        hlp, hlrow = self._make_page_host()
        g_sup = self._new_group(hlp, hlrow, "ribbon_grp_support")
        g_sup.add_widget(self._make_action_btn("help.guide", g_sup))
        g_sup.add_widget(self._make_action_btn("help.shortcuts", g_sup))
        g_sup.add_widget(self._make_action_btn("help.about", g_sup))
        hlrow.addStretch(1)
        self._tab_indices["help"] = self._body_stack.addWidget(self._wrap_tab_scroll(hlp))

    def _populate_number_formats(self) -> None:
        current = self.num_fmt_combo.currentData()
        self.num_fmt_combo.blockSignals(True)
        self.num_fmt_combo.clear()
        for nf in VALID_NUMBER_FORMATS:
            self.num_fmt_combo.addItem(self._t(f"nf_{nf}"), nf)
        idx = self.num_fmt_combo.findData(current)
        self.num_fmt_combo.setCurrentIndex(max(0, idx))
        self.num_fmt_combo.blockSignals(False)

    def _bar_rect_for(self, tab_id: str) -> QRect:
        btn = self._tab_btns.get(tab_id)
        if btn is None or btn.width() <= 0:
            return QRect()
        geo = btn.geometry()
        return QRect(geo.x() + 4, geo.bottom() - 2, max(12, geo.width() - 8), 2)

    def _on_indicator_tick(self, value: object) -> None:
        t = float(value) if isinstance(value, (int, float)) else 1.0
        s, e = self._indicator_start, self._indicator_end
        x = round(s.x() + (e.x() - s.x()) * t)
        w = max(12, round(s.width() + (e.width() - s.width()) * t))
        self._tab_indicator.setGeometry(x, e.y(), w, 2)

    def _on_indicator_finished(self) -> None:
        self._tab_indicator.hide()
        btn = self._tab_btns.get(self._active_tab)
        if btn is not None:
            btn.set_suppress_bar(False)

    def _animate_indicator(self, prev_id: str, next_id: str, animate: bool) -> None:
        end_rect = self._bar_rect_for(next_id)
        start_rect = self._bar_rect_for(prev_id) if prev_id != next_id else end_rect
        for b in self._tab_btns.values():
            b.set_suppress_bar(False)
        if (
            not animate
            or not self._animations_enabled
            or not self.isVisible()
            or _is_offscreen()
            or start_rect.isNull()
            or end_rect.isNull()
            or start_rect == end_rect
        ):
            self._indicator_anim.stop()
            self._tab_indicator.hide()
            return
        self._indicator_start = start_rect
        self._indicator_end = end_rect
        self._tab_btns[next_id].set_suppress_bar(True)
        self._tab_indicator.setGeometry(start_rect)
        self._tab_indicator.show()
        self._tab_indicator.raise_()
        self._indicator_anim.stop()
        self._indicator_anim.start()

    def _animate_content_fade(self) -> None:
        if not self._animations_enabled or not self.isVisible() or _is_offscreen():
            return
        page = self._body_stack.currentWidget()
        if page is None:
            return
        eff = QGraphicsOpacityEffect(page)
        eff.setOpacity(0.55)
        page.setGraphicsEffect(eff)
        if self._fade_anim is not None:
            self._fade_anim.stop()
        anim = QVariantAnimation(self)
        anim.setDuration(115)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.setStartValue(0.55)
        anim.setEndValue(1.0)
        anim.valueChanged.connect(lambda v: eff.setOpacity(float(v)))
        anim.finished.connect(lambda: page.setGraphicsEffect(None))
        self._fade_anim = anim
        anim.start()

    def _target_body_height(self) -> int:
        if self._touch_mode or self._mobile:
            if self._mobile_density == "compact":
                return MOBILE_BODY_HEIGHT_COMPACT
            return MOBILE_BODY_HEIGHT
        return DESKTOP_BODY_HEIGHT

    @property
    def active_tab(self) -> str:
        return self._active_tab

    @property
    def is_collapsed(self) -> bool:
        return self._collapsed

    @property
    def body_height(self) -> int:
        return self._body_container.height()

    def set_active_tab(self, tab_id: str, animate: bool = True) -> None:
        if tab_id not in self._tab_indices:
            return
        prev_id = self._active_tab
        self._active_tab = tab_id
        self._body_stack.setCurrentIndex(self._tab_indices[tab_id])
        for tid, btn in self._tab_btns.items():
            btn.set_active(tid == tab_id)
        if self._collapsed:
            self.set_collapsed(False, animate=animate)
        self._animate_indicator(prev_id, tab_id, animate=animate)
        if animate and prev_id != tab_id:
            self._animate_content_fade()

    def set_collapsed(self, collapsed: bool, animate: bool = True) -> None:
        self._collapsed = bool(collapsed)
        self.collapse_btn.setIcon(chevron_icon(self._tokens.text, up=not self._collapsed, size=11))
        tip_key = "ribbon_expand" if self._collapsed else "ribbon_collapse"
        self.collapse_btn.setToolTip(self._t(tip_key))
        self.collapse_btn.setAccessibleName(self._t(tip_key))
        target = 0 if self._collapsed else self._target_body_height()
        self._collapse_anim.stop()
        if not animate or not self._animations_enabled or not self.isVisible() or _is_offscreen():
            self._body_container.setFixedHeight(target)
            return
        self._collapse_anim.setStartValue(self._body_container.height())
        self._collapse_anim.setEndValue(target)
        self._collapse_anim.start()

    def set_mobile_mode(self, mobile: bool) -> None:
        self.set_touch_and_density(
            mobile=mobile,
            touch=mobile or self._touch_mode,
            density=self._mobile_density,
        )

    def set_touch_and_density(
        self,
        *,
        mobile: bool,
        touch: bool,
        density: str = "auto",
    ) -> None:
        self._mobile = bool(mobile)
        self._touch_mode = bool(touch)
        self._mobile_density = density if density in ("auto", "compact", "normal") else "auto"
        self.mobile_header.setVisible(self._mobile)
        self.desktop_home_btn.setVisible(not self._mobile)
        self.quick_cmd_btn.setVisible(not self._mobile)
        self.quick_charts_btn.setVisible(not self._mobile)
        self.quick_export_btn.setVisible(not self._mobile)
        if self._touch_mode:
            btn_h = 38 if self._mobile_density == "compact" else 44
        else:
            btn_h = 30
        for btn, _fixed, _icon in self._action_btns:
            if btn.objectName() in ("RibbonBadgeBtn", "RibbonIconBtn"):
                btn.setFixedSize(btn_h, btn_h)
            else:
                btn.setMinimumHeight(btn_h)
        self._file_options_btn.setMinimumHeight(btn_h)
        self.fg_swatch.setFixedSize(btn_h, btn_h)
        self.bg_swatch.setFixedSize(btn_h, btn_h)
        self._fx_btn.setMinimumHeight(btn_h)
        self.num_fmt_combo.setMinimumHeight(btn_h)
        if not self._collapsed:
            self._body_container.setFixedHeight(self._target_body_height())
        self._tab_indicator.hide()
        for tid, b in self._tab_btns.items():
            b.set_suppress_bar(False)
            b.set_active(tid == self._active_tab)

    def set_title(self, title: str) -> None:
        self.mobile_title_lbl.setText(title)

    def set_animations_enabled(self, enabled: bool) -> None:
        self._animations_enabled = bool(enabled)

    def sync_from_cell(self, fmt: CellFormat) -> None:
        self._registry.get("fmt.bold").setChecked(fmt.bold)
        self._registry.get("fmt.italic").setChecked(fmt.italic)
        self._registry.get("fmt.underline").setChecked(fmt.underline)
        idx = self.num_fmt_combo.findData(fmt.number_format)
        if idx >= 0:
            self.num_fmt_combo.blockSignals(True)
            self.num_fmt_combo.setCurrentIndex(idx)
            self.num_fmt_combo.blockSignals(False)
        if fmt.fg_color:
            self.fg_swatch.set_color(fmt.fg_color)
        if fmt.bg_color:
            self.bg_swatch.set_color(fmt.bg_color)

    def set_tokens(self, tokens: ThemeTokens) -> None:
        self._tokens = tokens
        self.fg_swatch.set_tokens(tokens)
        self.bg_swatch.set_tokens(tokens)
        self.collapse_btn.setIcon(chevron_icon(tokens.text, up=not self._collapsed, size=11))
        self.mobile_more_btn.setIcon(more_vert_icon(tokens.text, 18))
        self.quick_cmd_btn.setIcon(line_icon("devtools", tokens.text, 16))
        self.mobile_cmd_btn.setIcon(line_icon("devtools", tokens.text, 18))
        self._tab_indicator.setStyleSheet(f"background-color: {tokens.accent}; border-radius: 1px;")
        for btn, _fixed, icon_name in self._action_btns:
            if icon_name:
                sz = 15 if btn.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonTextBesideIcon else 18
                btn.setIcon(line_icon(icon_name, tokens.text, sz))
        for btn, icon_name in self._custom_icon_btns:
            btn.setIcon(line_icon(icon_name, tokens.text, 15))
        for btn in self._tab_btns.values():
            btn.set_tokens(tokens)

    def retranslate(self, translator: Callable[[str], str]) -> None:
        self._t = translator
        for tab_id, key in RIBBON_TABS:
            self._tab_btns[tab_id].setText(self._clean_label(key))
        self.quick_cmd_btn.setToolTip(translator("command_palette"))
        self.quick_cmd_btn.setAccessibleName(translator("command_palette"))
        self.quick_charts_btn.setText(translator("charts_menu"))
        self.quick_charts_btn.setToolTip(translator("graph_log"))
        self.quick_charts_btn.setAccessibleName(translator("graph_log"))
        self.quick_export_btn.setText(translator("start_export"))
        self.mobile_home_btn.setToolTip(translator("start_home"))
        self.mobile_home_btn.setAccessibleName(translator("start_home"))
        self.desktop_home_btn.setToolTip(translator("start_home"))
        self.desktop_home_btn.setAccessibleName(translator("start_home"))
        self.mobile_cmd_btn.setToolTip(translator("command_palette"))
        self.mobile_cmd_btn.setAccessibleName(translator("command_palette"))
        self.mobile_more_btn.setToolTip(translator("mobile_menu_tooltip"))
        self.mobile_more_btn.setAccessibleName(translator("mobile_menu_name"))
        tip_key = "ribbon_expand" if self._collapsed else "ribbon_collapse"
        self.collapse_btn.setToolTip(translator(tip_key))
        self.collapse_btn.setAccessibleName(translator(tip_key))
        self._file_options_btn.setText(translator("start_options"))
        self._file_options_btn.setToolTip(translator("start_options"))
        for grp in self._groups:
            grp.retranslate(translator)
        for btn, act, fixed, icon_only in self._action_links:
            if icon_only:
                btn.setText("")
            elif fixed:
                btn.setText(fixed)
            else:
                btn.setText(act.text().replace("&", "").rstrip("."))
            btn.setToolTip(self._action_tooltip(act))
            btn.setAccessibleName(act.text().replace("&", "").rstrip("."))
        self.fg_swatch.retranslate(translator("fmt_text_color"), translator)
        self.bg_swatch.retranslate(translator("fmt_fill_color"), translator)
        self._fx_btn.setToolTip(translator("fx_tooltip"))
        self._fx_btn.setAccessibleName(translator("fx_tooltip"))
        self.num_fmt_combo.setToolTip(translator("fmt_number_format"))
        self.num_fmt_combo.setAccessibleName(translator("fmt_number_format"))
        self._populate_number_formats()
        QTimer.singleShot(0, lambda: self._animate_indicator(self._active_tab, self._active_tab, animate=False))
