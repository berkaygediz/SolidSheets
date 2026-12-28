"""Modern 10-tab 2-row rounded-card Ribbon with Top QAT Bar for SolidSheets (desktop, tablet, and mobile)."""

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
    ("draw", "ribbon_tab_draw"),
    ("page_layout", "ribbon_tab_page_layout"),
    ("formulas", "ribbon_tab_formulas"),
    ("data", "ribbon_tab_data"),
    ("review", "ribbon_tab_review"),
    ("view", "ribbon_tab_view"),
    ("automate", "ribbon_tab_automate"),
)

DESKTOP_BODY_HEIGHT = 104
MOBILE_BODY_HEIGHT_COMPACT = 92
MOBILE_BODY_HEIGHT = 104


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
    size: int = 18,
) -> QIcon:
    """Draw a crisp A/fill button icon with a live color bar beneath."""
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    if fill_glyph:
        p.setPen(QPen(QColor(ink_color), 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(QColor(bar_color) if bar_color else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(3, 2, size - 8, size - 9, 2.0, 2.0)
        p.drawLine(QPointF(size - 5, 6), QPointF(size - 3, 10))
    else:
        font = QFont()
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.Bold)
        p.setFont(font)
        p.setPen(QColor(ink_color))
        p.drawText(0, 0, size, size - 5, int(Qt.AlignmentFlag.AlignCenter), glyph)
    bar_hex = bar_color or ink_color
    p.fillRect(2, size - 4, size - 4, 3, QColor(bar_hex))
    p.end()
    return QIcon(pix)


class _RibbonTabButton(QPushButton):
    """Ribbon tab button painting its own active bottom emerald underline."""

    def __init__(
        self,
        text: str,
        tokens: ThemeTokens,
        *,
        is_file: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(text, parent)
        self._tokens = tokens
        self._active = False
        self._suppress_bar = False
        self.setObjectName("RibbonTabBtn")
        if is_file:
            self.setProperty("fileTab", True)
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
                QRect(2, self.height() - 3, max(16, self.width() - 4), 3),
                QColor(self._tokens.accent),
            )
            p.end()


class _ColorSwatchButton(QToolButton):
    """Flat borderless swatch button showing live color bar + dropdown."""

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
        self._current_color: str = tokens.danger if not is_fill else tokens.match_bg
        self.setObjectName("RibbonIconBtn")
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)
        self.setIconSize(QSize(18, 18))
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
        bar = self._current_color or (self._tokens.match_bg if self._is_fill else self._tokens.danger)
        self.setIcon(
            _letter_swatch_icon("A", bar, self._tokens.text, fill_glyph=self._is_fill, size=18)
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


def _make_sep(parent: QWidget) -> QFrame:
    sep = QFrame(parent)
    sep.setObjectName("RibbonSep")
    sep.setFixedWidth(1)
    sep.setFixedHeight(58)
    return sep


class SolidSheetsRibbon(QWidget):
    """Top QAT Bar + 10-tab Strip + 2-row Rounded Ribbon Card across all 7 themes."""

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
    fontFamilyChanged = Signal(str)
    fontSizeChanged = Signal(float)
    bordersRequested = Signal(str)
    mergeToggleRequested = Signal()
    wrapTextToggled = Signal(bool)
    autosaveToggled = Signal(bool)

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
        self._tab_btns: dict[str, _RibbonTabButton] = {}
        self._action_btns: list[tuple[QToolButton, str, str]] = []
        self._action_links: list[tuple[QToolButton, QAction, str, bool]] = []
        self._custom_icon_btns: list[tuple[QToolButton, str, int]] = []
        self._tab_indices: dict[str, int] = {}
        self._body_scrolls: list[QScrollArea] = []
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

        # 2. SolidWriting-unified Top Tab Strip: [SS icon] [File Home Insert ... Automate] | [</>] [Charts] [Export] [^]
        self.tab_strip = QFrame(self)
        self.tab_strip.setObjectName("RibbonTabStrip")
        self.tab_strip.setFixedHeight(36)
        ts_lay = QHBoxLayout(self.tab_strip)
        ts_lay.setContentsMargins(8, 2, 8, 2)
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

        self._tab_scroll = QScrollArea(self.tab_strip)
        self._tab_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._tab_scroll.setWidgetResizable(True)
        self._tab_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._tab_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._tab_scroll.setFixedHeight(30)
        install_touch_scroll(self._tab_scroll, horizontal=True, vertical=False)

        self._tab_inner = QWidget(self._tab_scroll)
        self._tab_inner.setObjectName("RibbonTabInner")
        tab_row = QHBoxLayout(self._tab_inner)
        tab_row.setContentsMargins(0, 0, 0, 0)
        tab_row.setSpacing(3)
        for tab_id, key in RIBBON_TABS:
            btn = _RibbonTabButton(
                self._clean_label(key),
                tokens,
                is_file=(tab_id == "file"),
                parent=self._tab_inner,
            )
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

        # Right-side controls matching SolidWriting: </> | Charts | [Export] | ^
        self.quick_cmd_btn = self._make_qat_custom_btn(
            "devtools", translator("command_palette"), self.commandPaletteClicked.emit, self.tab_strip
        )
        ts_lay.addWidget(self.quick_cmd_btn)

        self.quick_charts_btn = QToolButton(self.tab_strip)
        self.quick_charts_btn.setObjectName("RibbonToolBtn")
        self.quick_charts_btn.setText(translator("charts_menu"))
        self.quick_charts_btn.setToolTip(translator("graph_log"))
        self.quick_charts_btn.setAccessibleName(translator("graph_log"))
        self.quick_charts_btn.setFixedHeight(26)
        self.quick_charts_btn.setCursor(Qt.CursorShape.PointingHandCursor)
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

        # 3. Edge-to-edge SolidWriting-style Ribbon Body with centered bottom group captions
        self._body_container = QFrame(self)
        self._body_container.setObjectName("RibbonBodyFrame")
        self._body_container.setFixedHeight(DESKTOP_BODY_HEIGHT)
        bc_lay = QVBoxLayout(self._body_container)
        bc_lay.setContentsMargins(0, 0, 0, 0)
        bc_lay.setSpacing(0)

        self._card_frame = QFrame(self._body_container)
        self._card_frame.setObjectName("RibbonCardFrame")
        card_lay = QVBoxLayout(self._card_frame)
        card_lay.setContentsMargins(4, 2, 4, 2)
        card_lay.setSpacing(0)

        self._body_stack = QStackedWidget(self._card_frame)
        card_lay.addWidget(self._body_stack)
        bc_lay.addWidget(self._card_frame)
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
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(inner)
        install_touch_scroll(area, horizontal=True, vertical=False)
        self._body_scrolls.append(area)
        return area

    def _make_group(self, parent: QWidget, caption: str) -> tuple[QFrame, QHBoxLayout]:
        """Create a SolidWriting-style RibbonGroup with centered 10px caption at bottom."""
        grp = QFrame(parent)
        grp.setObjectName("RibbonGroup")
        outer = QVBoxLayout(grp)
        outer.setContentsMargins(6, 2, 8, 2)
        outer.setSpacing(2)
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(4)
        body.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        outer.addLayout(body, 1)
        cap = QLabel(caption, grp)
        cap.setObjectName("RibbonGroupCaption")
        cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(cap, 0)
        return grp, body

    def _action_tooltip(self, act: QAction) -> str:
        clean = act.text().replace("&", "").rstrip(".")
        sc = act.shortcut().toString()
        return f"{clean} ({sc})" if sc else clean

    def _make_qat_custom_btn(
        self,
        icon_name: str,
        tooltip: str,
        handler: Callable[[], None],
        parent: QWidget,
    ) -> QToolButton:
        btn = QToolButton(parent)
        btn.setObjectName("RibbonIconBtn")
        btn.setFixedSize(26, 26)
        btn.setIcon(line_icon(icon_name, self._tokens.text, 15))
        btn.setIconSize(QSize(15, 15))
        btn.setToolTip(tooltip)
        btn.setAccessibleName(tooltip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(handler)
        self._custom_icon_btns.append((btn, icon_name, 15))
        return btn

    def _make_qat_action_btn(self, action_id: str, icon_name: str, parent: QWidget) -> QToolButton:
        btn = self._make_action_btn(action_id, parent, icon_name=icon_name, icon_only=True)
        btn.setFixedSize(26, 26)
        return btn

    def _make_action_btn(
        self,
        action_id: str,
        parent: QWidget,
        *,
        icon_name: str = "",
        short_text: str | None = None,
        icon_only: bool = False,
        big: bool = False,
        small_row: bool = False,
        compact_badge: bool = False,
    ) -> QToolButton:
        act = self._registry.get(action_id)
        btn = QToolButton(parent)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clean_text = act.text().replace("&", "").rstrip(".")
        label = short_text if short_text is not None else clean_text
        if icon_name:
            sz = 22 if big else (14 if small_row else 16)
            btn.setIcon(line_icon(icon_name, self._tokens.text, sz))
            btn.setIconSize(QSize(sz, sz))

        if icon_only:
            btn.setObjectName("RibbonIconBtn")
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            btn.setText("")
            btn.setFixedSize(26, 24)
        elif big:
            btn.setObjectName("RibbonBigBtn")
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            btn.setText(label)
            btn.setMinimumSize(52, 68)
        elif small_row:
            btn.setObjectName("RibbonToolBtn")
            btn.setToolButtonStyle(
                Qt.ToolButtonStyle.ToolButtonTextBesideIcon
                if icon_name
                else Qt.ToolButtonStyle.ToolButtonTextOnly
            )
            btn.setText(label)
            btn.setFixedHeight(24)
        elif compact_badge:
            btn.setObjectName("RibbonBadgeBtn")
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            btn.setText(label)
            btn.setFixedSize(26, 26)
        else:
            btn.setObjectName("RibbonToolBtn")
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            btn.setText(label)
            btn.setMinimumHeight(26)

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

    def _make_big_custom_btn(
        self,
        text: str,
        icon_name: str,
        handler: Callable[[], None],
        parent: QWidget,
    ) -> QToolButton:
        btn = QToolButton(parent)
        btn.setObjectName("RibbonBigBtn")
        btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        btn.setIcon(line_icon(icon_name, self._tokens.text, 22))
        btn.setIconSize(QSize(22, 22))
        btn.setText(text)
        btn.setToolTip(text.replace("\n", " "))
        btn.setAccessibleName(text.replace("\n", " "))
        btn.setMinimumSize(52, 66)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(handler)
        self._custom_icon_btns.append((btn, icon_name, 22))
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
        btn.setFixedHeight(26)
        btn.clicked.connect(handler)
        return btn

    def _make_page_host(self) -> tuple[QWidget, QHBoxLayout]:
        host = QWidget(self._body_stack)
        host.setObjectName("RibbonBodyInner")
        row = QHBoxLayout(host)
        row.setContentsMargins(4, 0, 4, 0)
        row.setSpacing(6)
        row.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        return host, row

    def _build_pages(self) -> None:
        # 0. File (real ribbon tab matching SolidWriting: Document | Save | Undo | Settings)
        fl, flrow = self._make_page_host()
        g_doc, gd = self._make_group(fl, "Document")
        gd.addWidget(self._make_action_btn("file.new", g_doc, icon_name="new", big=True))
        gd.addWidget(self._make_action_btn("file.open", g_doc, icon_name="open", big=True))
        flrow.addWidget(g_doc)
        g_sav, gs = self._make_group(fl, "Save")
        gs.addWidget(self._make_action_btn("file.save", g_sav, icon_name="save", big=True))
        gs.addWidget(self._make_action_btn("file.save_as", g_sav, icon_name="save_as", big=True))
        gs.addWidget(
            self._make_action_btn(
                "file.print_preview", g_sav, icon_name="print", short_text=self._t("print_action"), big=True
            )
        )
        flrow.addWidget(g_sav)
        g_hist, gh = self._make_group(fl, "History")
        gh.addWidget(self._make_action_btn("edit.undo", g_hist, icon_name="undo", big=True))
        gh.addWidget(self._make_action_btn("edit.redo", g_hist, icon_name="redo", big=True))
        flrow.addWidget(g_hist)
        g_app, ga = self._make_group(fl, "Workbook")
        self._file_options_btn = self._make_big_custom_btn(
            self._t("start_options"), "settings", self.optionsClicked.emit, g_app
        )
        ga.addWidget(self._file_options_btn)
        ga.addWidget(self._make_big_custom_btn(self._t("start_export"), "share", self.exportClicked.emit, g_app))
        flrow.addWidget(g_app)
        flrow.addStretch(1)
        self._tab_indices["file"] = self._body_stack.addWidget(self._wrap_tab_scroll(fl))

        # 1. Home (SolidWriting-unified grouped layout with captions)
        home, hrow = self._make_page_host()
        # Clipboard group
        g_clip, gcl = self._make_group(home, "Clipboard")
        gcl.addWidget(self._make_action_btn("edit.paste", g_clip, icon_name="paste", big=True))
        clip_col = QVBoxLayout()
        clip_col.setContentsMargins(0, 0, 0, 0)
        clip_col.setSpacing(1)
        clip_col.addWidget(self._make_action_btn("edit.cut", g_clip, icon_name="cut", icon_only=True))
        clip_col.addWidget(self._make_action_btn("edit.copy", g_clip, icon_name="copy", icon_only=True))
        clip_col.addWidget(self._make_action_btn("fmt.clear_format", g_clip, icon_name="clear_fmt", icon_only=True))
        gcl.addLayout(clip_col)
        hrow.addWidget(g_clip)

        # Font group: wired family + size + B/I/U + real Borders menu + Fill/Font swatches
        g_font, gfl = self._make_group(home, "Font")
        font_col = QVBoxLayout()
        font_col.setContentsMargins(0, 0, 0, 0)
        font_col.setSpacing(3)
        f_r1 = QHBoxLayout()
        f_r1.setSpacing(3)
        self.font_family_combo = QComboBox(g_font)
        self.font_family_combo.addItems(["Carlito", "Calibri", "Liberation Sans", "Segoe UI", "Arial", "Consolas"])
        self.font_family_combo.setFixedSize(118, 24)
        self.font_family_combo.currentTextChanged.connect(self.fontFamilyChanged.emit)
        self.font_size_combo = QComboBox(g_font)
        self.font_size_combo.addItems(["8", "9", "10", "11", "12", "14", "16", "18", "20", "24"])
        self.font_size_combo.setCurrentText("11")
        self.font_size_combo.setFixedSize(74, 24)
        self.font_size_combo.currentTextChanged.connect(
            lambda txt: self.fontSizeChanged.emit(float(txt)) if txt.replace(".", "", 1).isdigit() else None
        )
        f_r1.addWidget(self.font_family_combo)
        f_r1.addWidget(self.font_size_combo)
        f_r1.addWidget(self._make_action_btn("view.zoom_in", g_font, icon_name="zoom_in", icon_only=True))
        f_r1.addWidget(self._make_action_btn("view.zoom_out", g_font, icon_name="zoom_out", icon_only=True))
        font_col.addLayout(f_r1)

        f_r2 = QHBoxLayout()
        f_r2.setSpacing(3)
        b_bold = self._make_action_btn("fmt.bold", g_font, short_text="B", compact_badge=True)
        bf = QFont(b_bold.font())
        bf.setBold(True)
        b_bold.setFont(bf)
        b_ital = self._make_action_btn("fmt.italic", g_font, short_text="I", compact_badge=True)
        itf = QFont(b_ital.font())
        itf.setItalic(True)
        b_ital.setFont(itf)
        b_und = self._make_action_btn("fmt.underline", g_font, short_text="U", compact_badge=True)
        unf = QFont(b_und.font())
        unf.setUnderline(True)
        b_und.setFont(unf)
        f_r2.addWidget(b_bold)
        f_r2.addWidget(b_ital)
        f_r2.addWidget(b_und)

        self.borders_btn = QToolButton(g_font)
        self.borders_btn.setObjectName("RibbonIconBtn")
        self.borders_btn.setFixedSize(26, 24)
        self.borders_btn.setIcon(line_icon("borders", self._tokens.text, 15))
        self.borders_btn.setIconSize(QSize(15, 15))
        self.borders_btn.setToolTip("Borders")
        self.borders_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        b_menu = QMenu(self.borders_btn)
        for blabel, bpreset in (
            ("All Borders", "all"),
            ("Outside Borders", "outer"),
            ("Thick Outside", "thick_outer"),
            ("Bottom Border", "bottom"),
            ("Top Border", "top"),
            ("No Border", "none"),
        ):
            b_menu.addAction(blabel, lambda _c=False, p=bpreset: self.bordersRequested.emit(p))
        self.borders_btn.setMenu(b_menu)
        self._custom_icon_btns.append((self.borders_btn, "borders", 15))
        f_r2.addWidget(self.borders_btn)

        self.bg_swatch = _ColorSwatchButton(
            self._t("fmt_fill_color"), is_fill=True, tokens=self._tokens, translator=self._t, parent=g_font
        )
        self.bg_swatch.setMinimumSize(28, 24)
        self.bg_swatch.colorPicked.connect(self.bgColorChanged.emit)
        self.fg_swatch = _ColorSwatchButton(
            self._t("fmt_text_color"), is_fill=False, tokens=self._tokens, translator=self._t, parent=g_font
        )
        self.fg_swatch.setMinimumSize(28, 24)
        self.fg_swatch.colorPicked.connect(self.fgColorChanged.emit)
        f_r2.addWidget(self.bg_swatch)
        f_r2.addWidget(self.fg_swatch)
        f_r2.addStretch(1)
        font_col.addLayout(f_r2)
        gfl.addLayout(font_col)
        hrow.addWidget(g_font)

        # Alignment group: L/C/R + Wrap Text + Merge & Center
        g_align, gal = self._make_group(home, "Alignment")
        align_col = QVBoxLayout()
        align_col.setContentsMargins(0, 0, 0, 0)
        align_col.setSpacing(3)
        a_r1 = QHBoxLayout()
        a_r1.setSpacing(2)
        for aid, short in (("fmt.align_left", "L"), ("fmt.align_center", "C"), ("fmt.align_right", "R")):
            a_r1.addWidget(self._make_action_btn(aid, g_align, short_text=short, compact_badge=True))
        self.wrap_btn = QToolButton(g_align)
        self.wrap_btn.setObjectName("RibbonToolBtn")
        self.wrap_btn.setText("Wrap")
        self.wrap_btn.setCheckable(True)
        self.wrap_btn.setFixedHeight(24)
        self.wrap_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.wrap_btn.toggled.connect(self.wrapTextToggled.emit)
        a_r1.addWidget(self.wrap_btn)
        align_col.addLayout(a_r1)
        a_r2 = QHBoxLayout()
        a_r2.setSpacing(3)
        self.merge_btn = QToolButton(g_align)
        self.merge_btn.setObjectName("RibbonToolBtn")
        self.merge_btn.setText("Merge")
        self.merge_btn.setFixedHeight(24)
        self.merge_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.merge_btn.clicked.connect(self.mergeToggleRequested.emit)
        a_r2.addWidget(self.merge_btn)
        a_r2.addWidget(self._make_action_btn("fmt.autofit_col", g_align, small_row=True))
        align_col.addLayout(a_r2)
        gal.addLayout(align_col)
        hrow.addWidget(g_align)

        # Number group
        g_num, gnl = self._make_group(home, "Number")
        num_col = QVBoxLayout()
        num_col.setContentsMargins(0, 0, 0, 0)
        num_col.setSpacing(3)
        self.num_fmt_combo = QComboBox(g_num)
        self.num_fmt_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.num_fmt_combo.setMinimumWidth(112)
        self.num_fmt_combo.setFixedHeight(24)
        if (nv := self.num_fmt_combo.view()) is not None:
            install_touch_scroll(nv, horizontal=False, vertical=True)
        self.num_fmt_combo.setToolTip(self._t("fmt_number_format"))
        self.num_fmt_combo.setAccessibleName(self._t("fmt_number_format"))
        self._populate_number_formats()
        self.num_fmt_combo.currentIndexChanged.connect(
            lambda idx: self.numberFormatChanged.emit(str(self.num_fmt_combo.itemData(idx)))
        )
        num_col.addWidget(self.num_fmt_combo)
        n_r2 = QHBoxLayout()
        n_r2.setSpacing(2)
        for nf_aid, sym in (
            ("fmt.nf_currency", "$"),
            ("fmt.nf_percent", "%"),
            ("fmt.nf_decimal2", ".00"),
            ("fmt.nf_integer", "0"),
        ):
            b = self._make_action_btn(nf_aid, g_num, short_text=sym, small_row=True)
            b.setMinimumWidth(26)
            n_r2.addWidget(b)
        num_col.addLayout(n_r2)
        gnl.addLayout(num_col)
        hrow.addWidget(g_num)

        # Styles group
        g_sty, gsl = self._make_group(home, "Styles")
        gsl.addWidget(self._make_action_btn("fmt.cond_format", g_sty, icon_name="cond_fmt", big=True))
        gsl.addWidget(self._make_action_btn("insert.pivot_table", g_sty, icon_name="table", big=True))
        hrow.addWidget(g_sty)

        # Cells group
        g_cells, gcel = self._make_group(home, "Cells")
        cells_col = QVBoxLayout()
        cells_col.setContentsMargins(0, 0, 0, 0)
        cells_col.setSpacing(1)
        cells_col.addWidget(self._make_action_btn("insert.row_below", g_cells, icon_name="sheet", small_row=True))
        cells_col.addWidget(self._make_action_btn("insert.delete_row", g_cells, icon_name="clear_fmt", small_row=True))
        cells_col.addWidget(self._make_action_btn("insert.col_right", g_cells, icon_name="table", small_row=True))
        gcel.addLayout(cells_col)
        hrow.addWidget(g_cells)

        # Editing group
        g_ed, ged = self._make_group(home, "Editing")
        edit_stack = QVBoxLayout()
        edit_stack.setContentsMargins(0, 0, 0, 0)
        edit_stack.setSpacing(1)
        sum_btn = self._make_qat_custom_btn(
            "autosum", "=SUM()", lambda: self.formulaPresetRequested.emit("SUM"), g_ed
        )
        sum_btn.setFixedSize(26, 22)
        edit_stack.addWidget(sum_btn)
        edit_stack.addWidget(self._make_action_btn("edit.fill_right", g_ed, icon_name="replace", icon_only=True))
        edit_stack.addWidget(self._make_action_btn("edit.clear_contents", g_ed, icon_name="clear_fmt", icon_only=True))
        ged.addLayout(edit_stack)
        ged.addWidget(self._make_action_btn("data.custom_sort", g_ed, icon_name="sort_filter", big=True))
        ged.addWidget(self._make_action_btn("edit.find", g_ed, icon_name="find", big=True))
        hrow.addWidget(g_ed)
        hrow.addStretch(1)
        self._tab_indices["home"] = self._body_stack.addWidget(self._wrap_tab_scroll(home))

        # 2. Insert (2-row grouped layout)
        ins, irow = self._make_page_host()
        irow.addWidget(self._make_action_btn("insert.pivot_table", ins, icon_name="pivot", big=True))
        irow.addWidget(self._make_action_btn("insert.sheet_add", ins, icon_name="table", big=True))
        irow.addWidget(_make_sep(ins))

        rc_col = QVBoxLayout()
        rc_col.setContentsMargins(0, 0, 0, 0)
        rc_col.setSpacing(1)
        rc_col.addWidget(self._make_action_btn("insert.row_above", ins, small_row=True))
        rc_col.addWidget(self._make_action_btn("insert.row_below", ins, small_row=True))
        rc_col.addWidget(self._make_action_btn("insert.col_right", ins, small_row=True))
        irow.addLayout(rc_col)
        irow.addWidget(_make_sep(ins))

        # Charts: Recommended Charts (big) + 2x3 mini chart icons
        self._insert_charts_btn = self._make_big_custom_btn(
            self._t("charts_menu"), "chart", self.chartsToggleClicked.emit, ins
        )
        irow.addWidget(self._insert_charts_btn)
        ch_grid = QVBoxLayout()
        ch_grid.setContentsMargins(0, 2, 0, 2)
        ch_grid.setSpacing(4)
        ch_r1 = QHBoxLayout()
        ch_r1.setSpacing(3)
        ch_r1.addWidget(self._make_action_btn("chart.bar", ins, icon_name="chart", icon_only=True))
        ch_r1.addWidget(self._make_action_btn("chart.line", ins, icon_name="chart_line", icon_only=True))
        ch_r1.addWidget(self._make_action_btn("chart.pie", ins, icon_name="chart_pie", icon_only=True))
        ch_grid.addLayout(ch_r1)
        ch_r2 = QHBoxLayout()
        ch_r2.setSpacing(3)
        ch_r2.addWidget(self._make_action_btn("chart.point", ins, icon_name="chart_scatter", icon_only=True))
        ch_r2.addWidget(self._make_action_btn("chart.histogram", ins, icon_name="chart", icon_only=True))
        ch_r2.addWidget(self._make_action_btn("chart.area", ins, icon_name="sparkline", icon_only=True))
        ch_grid.addLayout(ch_r2)
        irow.addLayout(ch_grid)
        irow.addWidget(_make_sep(ins))

        irow.addWidget(self._make_action_btn("insert.sparkline", ins, icon_name="sparkline", big=True))
        irow.addWidget(self._make_action_btn("tools.stats", ins, icon_name="cond_fmt", big=True))
        irow.addWidget(_make_sep(ins))
        irow.addWidget(self._make_action_btn("insert.sheet_duplicate", ins, icon_name="sheet", big=True))
        irow.addWidget(self._make_action_btn("chart.clear", ins, icon_name="clear_fmt", big=True))
        irow.addStretch(1)
        self._tab_indices["insert"] = self._body_stack.addWidget(self._wrap_tab_scroll(ins))

        # 3. Draw
        drw, drrow = self._make_page_host()
        drrow.addWidget(self._make_action_btn("fmt.text_color", drw, icon_name="borders", big=True))
        drrow.addWidget(self._make_action_btn("fmt.fill_color", drw, icon_name="cond_fmt", big=True))
        drrow.addWidget(self._make_action_btn("fmt.clear_format", drw, icon_name="clear_fmt", big=True))
        drrow.addWidget(_make_sep(drw))
        drrow.addWidget(self._make_action_btn("edit.select_used", drw, icon_name="select_all", big=True))
        drrow.addWidget(self._make_action_btn("edit.select_all", drw, icon_name="table", big=True))
        drrow.addStretch(1)
        self._tab_indices["draw"] = self._body_stack.addWidget(self._wrap_tab_scroll(drw))

        # 4. Page Layout
        pl, plrow = self._make_page_host()
        plrow.addWidget(self._make_action_btn("view.cycle_theme", pl, icon_name="theme", big=True))
        plrow.addWidget(_make_sep(pl))
        plrow.addWidget(
            self._make_action_btn(
                "file.print_preview", pl, icon_name="print", short_text=self._t("print_action"), big=True
            )
        )
        plrow.addWidget(self._make_action_btn("file.export_pdf", pl, icon_name="share", big=True))
        plrow.addWidget(_make_sep(pl))
        pl_col = QVBoxLayout()
        pl_col.setSpacing(3)
        pl_col.addWidget(self._make_action_btn("fmt.autofit_col", pl, small_row=True))
        pl_col.addWidget(self._make_action_btn("fmt.autofit_row", pl, small_row=True))
        plrow.addLayout(pl_col)
        plrow.addWidget(_make_sep(pl))
        plrow.addWidget(self._make_action_btn("view.freeze_row", pl, icon_name="sheet", big=True))
        plrow.addWidget(self._make_action_btn("view.freeze_col", pl, icon_name="table", big=True))
        plrow.addStretch(1)
        self._tab_indices["page_layout"] = self._body_stack.addWidget(self._wrap_tab_scroll(pl))

        # 5. Formulas
        frm, frow = self._make_page_host()
        self._fx_btn = self._make_big_custom_btn(
            "fx", "autosum", self.fxPopupRequested.emit, frm
        )
        self._fx_btn.setToolTip(self._t("fx_tooltip"))
        self._fx_btn.setAccessibleName(self._t("fx_tooltip"))
        frow.addWidget(self._fx_btn)
        frow.addWidget(
            self._make_big_custom_btn(
                "SUM", "autosum", lambda: self.formulaPresetRequested.emit("SUM"), frm
            )
        )
        frow.addWidget(_make_sep(frm))
        fx_col = QVBoxLayout()
        fx_col.setSpacing(4)
        fx_r1 = QHBoxLayout()
        fx_r1.setSpacing(3)
        for fn_name in ("AVERAGE", "COUNT", "MIN", "MAX", "IF"):
            fx_r1.addWidget(
                self._make_custom_btn(
                    fn_name, f"={fn_name}()", lambda _c=False, f=fn_name: self.formulaPresetRequested.emit(f), frm
                )
            )
        fx_r2 = QHBoxLayout()
        fx_r2.setSpacing(3)
        for fn_name in ("XLOOKUP", "SUMIFS", "UNIQUE", "FILTER", "ROUND"):
            fx_r2.addWidget(
                self._make_custom_btn(
                    fn_name, f"={fn_name}()", lambda _c=False, f=fn_name: self.formulaPresetRequested.emit(f), frm
                )
            )
        fx_col.addLayout(fx_r1)
        fx_col.addLayout(fx_r2)
        frow.addLayout(fx_col)
        frow.addWidget(_make_sep(frm))
        frow.addWidget(self._make_action_btn("tools.recalculate", frm, icon_name="recalc", big=True))
        calc_col = QVBoxLayout()
        calc_col.setSpacing(3)
        calc_col.addWidget(self._make_action_btn("edit.fill_down", frm, small_row=True))
        calc_col.addWidget(self._make_action_btn("edit.fill_right", frm, small_row=True))
        frow.addLayout(calc_col)
        frow.addStretch(1)
        self._tab_indices["formulas"] = self._body_stack.addWidget(self._wrap_tab_scroll(frm))

        # 6. Data
        dat, drow = self._make_page_host()
        drow.addWidget(self._make_action_btn("data.custom_sort", dat, icon_name="sort_filter", big=True))
        drow.addWidget(self._make_action_btn("data.validation", dat, icon_name="cond_fmt", big=True))
        drow.addWidget(self._make_action_btn("tools.stats", dat, icon_name="chart", big=True))
        drow.addWidget(_make_sep(dat))
        d_col = QVBoxLayout()
        d_col.setSpacing(3)
        d_col.addWidget(self._make_action_btn("edit.paste_values", dat, small_row=True))
        d_col.addWidget(self._make_action_btn("edit.clear_contents", dat, small_row=True))
        drow.addLayout(d_col)
        drow.addWidget(self._make_action_btn("edit.select_used", dat, icon_name="select_all", big=True))
        drow.addStretch(1)
        self._tab_indices["data"] = self._body_stack.addWidget(self._wrap_tab_scroll(dat))

        # 7. Review
        rev, rrow = self._make_page_host()
        rrow.addWidget(self._make_action_btn("edit.find", rev, icon_name="find", big=True))
        rrow.addWidget(self._make_action_btn("edit.replace", rev, icon_name="replace", big=True))
        rrow.addWidget(self._make_action_btn("edit.goto", rev, icon_name="goto", big=True))
        rrow.addWidget(_make_sep(rev))
        rrow.addWidget(self._make_action_btn("help.guide", rev, icon_name="help", big=True))
        rrow.addWidget(self._make_action_btn("help.shortcuts", rev, icon_name="devtools", big=True))
        rrow.addWidget(self._make_action_btn("help.about", rev, icon_name="info", big=True))
        rrow.addStretch(1)
        self._tab_indices["review"] = self._body_stack.addWidget(self._wrap_tab_scroll(rev))

        # 8. View
        vw, vrow = self._make_page_host()
        vrow.addWidget(self._make_action_btn("view.freeze_row", vw, icon_name="sheet", big=True))
        vrow.addWidget(self._make_action_btn("view.freeze_col", vw, icon_name="table", big=True))
        vrow.addWidget(_make_sep(vw))
        vrow.addWidget(self._make_action_btn("view.zoom_in", vw, icon_name="zoom_in", big=True))
        vrow.addWidget(self._make_action_btn("view.zoom_out", vw, icon_name="zoom_out", big=True))
        vrow.addWidget(_make_sep(vw))
        vrow.addWidget(self._make_action_btn("view.toggle_dock", vw, icon_name="chart", big=True))
        vrow.addWidget(self._make_action_btn("view.cycle_theme", vw, icon_name="theme", big=True))
        vrow.addWidget(self._make_action_btn("tools.settings", vw, icon_name="settings", big=True))
        vrow.addStretch(1)
        self._tab_indices["view"] = self._body_stack.addWidget(self._wrap_tab_scroll(vw))

        # 9. Automate
        aut, arow = self._make_page_host()
        arow.addWidget(self._make_action_btn("tools.command_palette", aut, icon_name="devtools", big=True))
        arow.addWidget(self._make_action_btn("tools.recalculate", aut, icon_name="recalc", big=True))
        arow.addWidget(_make_sep(aut))
        arow.addWidget(self._make_action_btn("tools.settings", aut, icon_name="settings", big=True))
        self._automate_bridge_btn = self._make_big_custom_btn(
            self._t("bridge_name"), "share", self.optionsClicked.emit, aut
        )
        arow.addWidget(self._automate_bridge_btn)
        arow.addStretch(1)
        self._tab_indices["automate"] = self._body_stack.addWidget(self._wrap_tab_scroll(aut))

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
        return QRect(geo.x() + 6, geo.bottom() - 1, max(14, geo.width() - 12), 2)

    def _on_indicator_tick(self, value: object) -> None:
        t = float(value) if isinstance(value, (int, float)) else 1.0
        s, e = self._indicator_start, self._indicator_end
        x = round(s.x() + (e.x() - s.x()) * t)
        w = max(14, round(s.width() + (e.width() - s.width()) * t))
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
            swatch_h = 38 if self._mobile_density == "compact" else 44
        else:
            swatch_h = 24
        self.fg_swatch.setMinimumSize(swatch_h, swatch_h)
        self.bg_swatch.setMinimumSize(swatch_h, swatch_h)
        tab_h = 40 if self._mobile else 30
        self.tab_strip.setFixedHeight(44 if self._mobile else 36)
        self._tab_scroll.setFixedHeight(tab_h)
        for btn in self._tab_btns.values():
            btn.setFixedHeight(tab_h)
        h_pol = Qt.ScrollBarPolicy.ScrollBarAlwaysOff if self._touch_mode else Qt.ScrollBarPolicy.ScrollBarAsNeeded
        for sc in self._body_scrolls:
            sc.setHorizontalScrollBarPolicy(h_pol)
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
        self.wrap_btn.blockSignals(True)
        self.wrap_btn.setChecked(fmt.wrap_text)
        self.wrap_btn.blockSignals(False)
        if fmt.font_family:
            self.font_family_combo.blockSignals(True)
            fi = self.font_family_combo.findText(fmt.font_family)
            if fi >= 0:
                self.font_family_combo.setCurrentIndex(fi)
            self.font_family_combo.blockSignals(False)
        if fmt.font_size:
            self.font_size_combo.blockSignals(True)
            si = self.font_size_combo.findText(str(int(round(fmt.font_size))))
            if si >= 0:
                self.font_size_combo.setCurrentIndex(si)
            self.font_size_combo.blockSignals(False)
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
        self.mobile_cmd_btn.setIcon(line_icon("devtools", tokens.text, 18))
        self._tab_indicator.setStyleSheet(f"background-color: {tokens.accent}; border-radius: 1px;")
        for btn, _fixed, icon_name in self._action_btns:
            if icon_name:
                sz = 22 if btn.objectName() == "RibbonBigBtn" else 15
                btn.setIcon(line_icon(icon_name, tokens.text, sz))
        for btn, icon_name, sz in self._custom_icon_btns:
            btn.setIcon(line_icon(icon_name, tokens.text, sz))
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
        self.quick_export_btn.setToolTip(translator("ribbon_share"))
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
        self._insert_charts_btn.setText(translator("charts_menu"))
        self._insert_charts_btn.setToolTip(translator("charts_menu"))
        self._automate_bridge_btn.setText(translator("bridge_name"))
        self._automate_bridge_btn.setToolTip(translator("bridge_name"))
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
