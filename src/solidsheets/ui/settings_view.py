"""layout-consistent searchable Settings view (top horizontal pill strip + single-column cards)."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from solidsheets.core.settings import AppSettings
from solidsheets.locales import available_tags, language_names
from solidsheets.mcp.guide import MCP_CLIENT_JSON, build_mcp_prompt_guide
from solidsheets.mcp.live_ipc import LIVE_MCP_ENDPOINT
from solidsheets.ui.theme import LIGHT, THEMES, ThemeTokens
from solidsheets.ui.toggle_switch import MaterialSwitch
from solidsheets.ui.touch_scroll import install_touch_scroll

_CATEGORY_KEYS: tuple[tuple[str, str], ...] = (
    ("appearance", "settings_tab_appearance"),
    ("region", "settings_tab_region"),
    ("performance", "settings_tab_performance"),
    ("charts", "settings_tab_charts"),
    ("meshranium", "settings_tab_meshranium"),
    ("mcp", "settings_tab_mcp_cli"),
)


class _SettingRow(QWidget):
    """Single horizontal settings row: left title/hint, right-pinned control."""

    def __init__(
        self,
        title: str,
        control: QWidget,
        *,
        title_key: str = "",
        hint: str = "",
        hint_key: str = "",
        stack_on_wide: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("SettingsRow")
        self.title_key = title_key
        self.hint_key = hint_key
        self.control = control
        self.search_text = f"{title} {hint}".casefold()
        self._hint_lbl: QLabel | None = None

        if stack_on_wide:
            lay = QVBoxLayout(self)
            lay.setContentsMargins(14, 9, 14, 9)
            lay.setSpacing(6)
            self._title_lbl = QLabel(title, self)
            tf = QFont(self.font())
            tf.setPixelSize(12)
            tf.setWeight(QFont.Weight.DemiBold)
            self._title_lbl.setFont(tf)
            self._title_lbl.setWordWrap(True)
            lay.addWidget(self._title_lbl)
            if hint or hint_key:
                self._hint_lbl = QLabel(hint, self)
                self._hint_lbl.setObjectName("SettingsRowHint")
                self._hint_lbl.setWordWrap(True)
                lay.addWidget(self._hint_lbl)
            lay.addWidget(control)
        else:
            row = QHBoxLayout(self)
            row.setContentsMargins(14, 8, 14, 8)
            row.setSpacing(12)
            left = QVBoxLayout()
            left.setContentsMargins(0, 0, 0, 0)
            left.setSpacing(1)
            self._title_lbl = QLabel(title, self)
            tf = QFont(self.font())
            tf.setPixelSize(12)
            tf.setWeight(QFont.Weight.DemiBold)
            self._title_lbl.setFont(tf)
            self._title_lbl.setWordWrap(True)
            left.addWidget(self._title_lbl)
            if hint or hint_key:
                self._hint_lbl = QLabel(hint, self)
                self._hint_lbl.setObjectName("SettingsRowHint")
                self._hint_lbl.setWordWrap(True)
                left.addWidget(self._hint_lbl)
            row.addLayout(left, 1)
            row.addWidget(control, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    def set_text(self, title: str, hint: str | None = None) -> None:
        self._title_lbl.setText(title)
        if hint is not None and self._hint_lbl is not None:
            self._hint_lbl.setText(hint)
        eff_hint = self._hint_lbl.text() if self._hint_lbl is not None else ""
        self.search_text = f"{title} {eff_hint}".casefold()
        if isinstance(self.control, MaterialSwitch):
            self.control.setAccessibleName(title)


class _SettingsCard(QFrame):
    """Rounded card holding one or more divider-separated setting rows."""

    def __init__(
        self,
        title: str = "",
        *,
        title_key: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("SettingsCard")
        self.title_key = title_key
        self._rows: list[_SettingRow] = []
        self._dividers: list[QFrame] = []
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(0)
        self._header_lbl: QLabel | None = None
        if title:
            self._header_lbl = QLabel(title, self)
            self._header_lbl.setObjectName("SettingsCardTitle")
            self._header_lbl.setContentsMargins(14, 9, 14, 5)
            hf = QFont(self.font())
            hf.setPixelSize(11)
            hf.setWeight(QFont.Weight.Bold)
            self._header_lbl.setFont(hf)
            self._lay.addWidget(self._header_lbl)

    def set_title(self, title: str) -> None:
        if self._header_lbl is not None:
            self._header_lbl.setText(title)

    def add_row(self, row: _SettingRow) -> None:
        if self._rows:
            div = QFrame(self)
            div.setObjectName("SettingsRowDivider")
            div.setFixedHeight(1)
            self._lay.addWidget(div)
            self._dividers.append(div)
        self._lay.addWidget(row)
        self._rows.append(row)

    def filter_rows(self, query: str) -> int:
        visible = 0
        for idx, row in enumerate(self._rows):
            match = not query or query in row.search_text
            row.setVisible(match)
            if idx > 0:
                self._dividers[idx - 1].setVisible(match and visible > 0)
            if match:
                visible += 1
        self.setVisible(visible > 0)
        return visible


class SettingsView(QWidget):
    """Exact layout-consistent Settings layout: top category pills + search bar + card stack."""

    settingsChanged = Signal(object)
    shortcutsRequested = Signal()

    def __init__(
        self,
        current: AppSettings,
        translator: Callable[[str], str],
        bridge_endpoint: str = "",
        on_clear_bridge_history: Callable[[], None] | None = None,
        mcp_endpoint: str = LIVE_MCP_ENDPOINT,
        on_view_bridge_history: Callable[[], None] | None = None,
        *,
        tokens: ThemeTokens = LIGHT,
        live_apply: bool = False,
        embedded: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("SettingsViewRoot")
        self._t = translator
        self._tokens = tokens
        self._endpoint = bridge_endpoint
        self._mcp_endpoint = mcp_endpoint
        self._on_clear_history = on_clear_bridge_history or (lambda: None)
        self._on_view_history = on_view_bridge_history
        self._live_apply = live_apply
        self._embedded = embedded
        self._loading = False
        self._compact = False
        self._bridge_listening = False
        self._switches: list[MaterialSwitch] = []
        self._all_cards: list[_SettingsCard] = []
        self._all_rows: list[_SettingRow] = []
        self._nav_btns: dict[str, QPushButton] = {}
        self._rail_btns: dict[str, QPushButton] = {}
        self._cards_by_cat: dict[str, list[_SettingsCard]] = {}
        self._cat_scrolls: dict[str, QScrollArea] = {}
        self._active_cat = "appearance"

        # Match desktop layout SettingsWindow: left vertical rail when standalone on desktop,
        # top horizontal pill strip when embedded in Backstage or on compact/mobile viewports.
        self._outer_lay = QHBoxLayout(self)
        if embedded:
            self._outer_lay.setContentsMargins(24, 18, 24, 14)
            self._outer_lay.setSpacing(0)
        else:
            self._outer_lay.setContentsMargins(16, 14, 16, 10)
            self._outer_lay.setSpacing(14)

        self._build_left_rail()

        self._right_host = QWidget(self)
        self._root_lay = QVBoxLayout(self._right_host)
        self._root_lay.setContentsMargins(0, 0, 0, 0)
        self._root_lay.setSpacing(10)
        self._outer_lay.addWidget(self._right_host, 1)

        self._build_top_strip()
        self._build_content()
        self.load_from(current.normalized())
        self.set_tokens(tokens)
        self._sync_nav_mode()
        self.select_category("appearance")

    def _build_left_rail(self) -> None:
        self._rail = QFrame(self)
        self._rail.setObjectName("SettingsNavRail")
        self._rail.setFixedWidth(204)
        rl = QVBoxLayout(self._rail)
        rl.setContentsMargins(10, 12, 10, 12)
        rl.setSpacing(4)

        self._rail_title = QLabel(self._t("settings_title").upper(), self._rail)
        self._rail_title.setObjectName("SettingsRailTitle")
        rf = QFont(self.font())
        rf.setPixelSize(10)
        rf.setWeight(QFont.Weight.Bold)
        self._rail_title.setFont(rf)
        rl.addWidget(self._rail_title)

        for cid, key in _CATEGORY_KEYS:
            rbtn = QPushButton(self._t(key).replace("&", "&&"), self._rail)
            rbtn.setObjectName("SettingsNavBtn")
            rbtn.setCursor(Qt.CursorShape.PointingHandCursor)
            rbtn.setMinimumHeight(34)
            rbtn.clicked.connect(lambda _c=False, c=cid: self.select_category(c))
            rl.addWidget(rbtn)
            self._rail_btns[cid] = rbtn
        rl.addStretch(1)
        self._outer_lay.addWidget(self._rail, 0)

    def _build_top_strip(self) -> None:
        self._nav_scroll = QScrollArea(self._right_host)
        self._nav_scroll.setObjectName("SettingsCatStrip")
        self._nav_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._nav_scroll.setWidgetResizable(True)
        self._nav_scroll.setFixedHeight(40)
        self._nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._nav_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        install_touch_scroll(self._nav_scroll, horizontal=True, vertical=False)

        nav_host = QWidget(self._nav_scroll)
        nav_host.setObjectName("SettingsNavInner")
        nav_lay = QHBoxLayout(nav_host)
        nav_lay.setContentsMargins(0, 2, 0, 2)
        nav_lay.setSpacing(6)

        for cid, key in _CATEGORY_KEYS:
            btn = QPushButton(self._t(key).replace("&", "&&"), nav_host)
            btn.setObjectName("SettingsCatPill")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(32)
            btn.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
            btn.clicked.connect(lambda _c=False, c=cid: self.select_category(c))
            nav_lay.addWidget(btn)
            self._nav_btns[cid] = btn
        nav_lay.addStretch(1)
        self._nav_scroll.setWidget(nav_host)
        self._root_lay.addWidget(self._nav_scroll)

    def _sync_nav_mode(self) -> None:
        show_left = (not self._embedded) and (not self._compact)
        self._rail.setVisible(show_left)
        self._rail_title.setVisible(show_left)
        self._nav_scroll.setVisible(not show_left)

    def _build_content(self) -> None:
        self.search_input = QLineEdit(self)
        self.search_input.setObjectName("SettingsSearch")
        self.search_input.setPlaceholderText(self._t("settings_search_placeholder"))
        self.search_input.setClearButtonEnabled(True)
        self.search_input.setMinimumHeight(30)
        self.search_input.textChanged.connect(self._apply_search)
        self._root_lay.addWidget(self.search_input)

        self._page_title = QLabel(self._t("settings_tab_appearance"), self)
        pf = QFont(self.font())
        pf.setPixelSize(19)
        pf.setWeight(QFont.Weight.DemiBold)
        self._page_title.setFont(pf)
        self._root_lay.addWidget(self._page_title)

        self.no_matches_lbl = QLabel(self._t("settings_no_matches"), self)
        self.no_matches_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.no_matches_lbl.setObjectName("SettingsRowHint")
        self.no_matches_lbl.setVisible(False)
        self._root_lay.addWidget(self.no_matches_lbl)

        self._stack = QStackedWidget(self)
        self._build_all_categories()
        self._root_lay.addWidget(self._stack, 1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.shortcuts_btn = QPushButton(self._t("settings_shortcuts"), self)
        self.shortcuts_btn.setObjectName("SettingsResetBtn")
        self.shortcuts_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.shortcuts_btn.clicked.connect(self.shortcutsRequested.emit)
        footer.addWidget(self.shortcuts_btn)
        self.reset_btn = QPushButton(self._t("settings_reset_defaults"), self)
        self.reset_btn.setObjectName("SettingsResetBtn")
        self.reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_btn.clicked.connect(self.restore_defaults)
        self.reset_btn.setVisible(self._embedded)
        footer.addWidget(self.reset_btn)
        footer.addStretch(1)
        self._root_lay.addLayout(footer)

    def _make_card(self, title_key: str = "") -> _SettingsCard:
        title = self._t(title_key) if title_key else ""
        card = _SettingsCard(title, title_key=title_key)
        self._all_cards.append(card)
        return card

    def _add_row(
        self,
        card: _SettingsCard,
        title_key: str,
        control: QWidget,
        *,
        hint_key: str = "",
        hint_override: str = "",
        stack_on_wide: bool = False,
    ) -> _SettingRow:
        title = self._t(title_key)
        hint = self._t(hint_key) if hint_key else hint_override
        row = _SettingRow(
            title,
            control,
            title_key=title_key,
            hint=hint,
            hint_key=hint_key,
            stack_on_wide=stack_on_wide,
        )
        card.add_row(row)
        self._all_rows.append(row)
        return row

    def _make_switch(self, label_text: str) -> MaterialSwitch:
        sw = MaterialSwitch(self._tokens, self, compact=True)
        sw.setAccessibleName(label_text)
        sw.toggled.connect(lambda _c: self._emit_if_live())
        self._switches.append(sw)
        return sw

    def _wrap_category(self, cat_id: str, cards: list[_SettingsCard]) -> QScrollArea:
        area = QScrollArea(self._stack)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget(area)
        inner.setObjectName("SettingsPageInner")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 0, 2, 12)
        lay.setSpacing(10)
        for card in cards:
            lay.addWidget(card)
        lay.addStretch(1)
        area.setWidget(inner)
        install_touch_scroll(area, horizontal=False, vertical=True)
        self._cards_by_cat[cat_id] = cards
        self._cat_scrolls[cat_id] = area
        return area

    def _style_combo(self, combo: QComboBox) -> QComboBox:
        combo.setMinimumWidth(156)
        combo.setMinimumHeight(30)
        if (view := combo.view()) is not None:
            install_touch_scroll(view, horizontal=False, vertical=True)
        return combo

    def _build_all_categories(self) -> None:
        t = self._t

        # 1. Appearance (1:1 desktop layout style: concise description per row, ComboBoxes for 3+ options, MaterialSwitch for toggles)
        c_app = self._make_card("")
        self.lang_combo = self._style_combo(QComboBox(self))
        names = language_names()
        for tag in available_tags():
            self.lang_combo.addItem(names.get(tag, tag), tag)
        self.lang_combo.currentIndexChanged.connect(lambda _i: self._emit_if_live())
        self._add_row(c_app, "language_label", self.lang_combo, hint_key="settings_language_hint")

        self.theme_combo = self._style_combo(QComboBox(self))
        self.theme_combo.addItem(t("theme_system"), "system")
        for name in THEMES:
            self.theme_combo.addItem(t(f"theme_{name}"), name)
        self.theme_combo.currentIndexChanged.connect(lambda _i: self._emit_if_live())
        self._add_row(c_app, "theme_label", self.theme_combo, hint_key="settings_theme_hint")

        self.density_combo = self._style_combo(QComboBox(self))
        for key, code in (
            ("density_compact", "compact"),
            ("density_comfortable", "comfortable"),
            ("density_spacious", "spacious"),
        ):
            self.density_combo.addItem(t(key), code)
        self.density_combo.currentIndexChanged.connect(lambda _i: self._emit_if_live())
        self._add_row(c_app, "settings_density", self.density_combo, hint_key="settings_density_hint")

        # 3-option Mobile density uses a ComboBox matching  3+-option control discipline
        self.mobile_density_combo = self._style_combo(QComboBox(self))
        for code, key in (
            ("auto", "mobile_density_auto"),
            ("compact", "mobile_density_compact"),
            ("normal", "mobile_density_normal"),
        ):
            self.mobile_density_combo.addItem(t(key), code)
        self.mobile_density_combo.currentIndexChanged.connect(lambda _i: self._emit_if_live())
        self._add_row(
            c_app,
            "settings_mobile_density",
            self.mobile_density_combo,
            hint_key="settings_mobile_density_hint",
        )

        self.chk_touch_mode = self._make_switch(t("settings_touch_mode"))
        self._add_row(
            c_app,
            "settings_touch_mode",
            self.chk_touch_mode,
            hint_key="settings_touch_mode_hint",
        )

        self.font_spin = QSpinBox(self)
        self.font_spin.setRange(8, 18)
        self.font_spin.setMinimumWidth(104)
        self.font_spin.valueChanged.connect(lambda _v: self._emit_if_live())
        self._add_row(c_app, "settings_font_size", self.font_spin, hint_key="settings_font_size_hint")

        self.col_w_spin = QSpinBox(self)
        self.col_w_spin.setRange(60, 240)
        self.col_w_spin.setSingleStep(10)
        self.col_w_spin.setMinimumWidth(104)
        self.col_w_spin.valueChanged.connect(lambda _v: self._emit_if_live())
        self._add_row(c_app, "settings_default_col_width", self.col_w_spin, hint_key="settings_default_col_width_hint")

        self.chk_grid = self._make_switch(t("settings_show_gridlines"))
        self.chk_alt = self._make_switch(t("settings_alternating_rows"))
        self.chk_zero = self._make_switch(t("settings_hide_zero_values"))
        self.chk_smooth = self._make_switch(t("settings_smooth_scroll"))
        self.chk_anim = self._make_switch(t("settings_ui_animations"))
        self.chk_theme_grid = self._make_switch(t("settings_apply_theme_to_grid"))
        self._add_row(c_app, "settings_show_gridlines", self.chk_grid, hint_key="settings_show_gridlines_hint")
        self._add_row(c_app, "settings_alternating_rows", self.chk_alt, hint_key="settings_alternating_rows_hint")
        self._add_row(c_app, "settings_hide_zero_values", self.chk_zero, hint_key="settings_hide_zero_values_hint")
        self._add_row(c_app, "settings_smooth_scroll", self.chk_smooth, hint_key="settings_smooth_scroll_hint")
        self._add_row(c_app, "settings_ui_animations", self.chk_anim, hint_key="settings_ui_animations_hint")
        self._add_row(c_app, "settings_apply_theme_to_grid", self.chk_theme_grid, hint_key="settings_apply_theme_to_grid_hint")
        self._stack.addWidget(self._wrap_category("appearance", [c_app]))

        # 2. Language & Region
        c_reg = self._make_card("")
        self.dec_combo = self._style_combo(QComboBox(self))
        for dec_key, val in (("decimal_auto", "auto"), ("decimal_dot", "dot"), ("decimal_comma", "comma")):
            self.dec_combo.addItem(t(dec_key), val)
        self.dec_combo.currentIndexChanged.connect(lambda _i: self._emit_if_live())
        self._add_row(c_reg, "settings_decimal_sep", self.dec_combo, hint_key="settings_decimal_sep_hint")

        self.dec_places_combo = self._style_combo(QComboBox(self))
        self.dec_places_combo.addItem(t("decimal_auto"), -1)
        for dp in range(0, 7):
            self.dec_places_combo.addItem(str(dp), dp)
        self.dec_places_combo.currentIndexChanged.connect(lambda _i: self._emit_if_live())
        self._add_row(c_reg, "settings_decimal_places", self.dec_places_combo, hint_key="settings_decimal_places_hint")

        self.enter_combo = self._style_combo(QComboBox(self))
        for ek, ev in (("enter_down", "down"), ("enter_right", "right"), ("enter_stay", "stay")):
            self.enter_combo.addItem(t(ek), ev)
        self.enter_combo.currentIndexChanged.connect(lambda _i: self._emit_if_live())
        self._add_row(c_reg, "settings_enter_direction", self.enter_combo, hint_key="settings_enter_direction_hint")

        self.autosave_spin = QSpinBox(self)
        self.autosave_spin.setRange(0, 30)
        self.autosave_spin.setMinimumWidth(104)
        self.autosave_spin.valueChanged.connect(lambda _v: self._emit_if_live())
        self._add_row(c_reg, "settings_autosave_minutes", self.autosave_spin, hint_key="settings_autosave_minutes_hint")
        self._stack.addWidget(self._wrap_category("region", [c_reg]))

        # 3. Performance
        c_perf = self._make_card("")
        self.chk_recalc = self._make_switch(t("settings_auto_recalc"))
        self._add_row(c_perf, "settings_auto_recalc", self.chk_recalc, hint_key="settings_auto_recalc_hint")

        self.cache_spin = QSpinBox(self)
        self.cache_spin.setRange(1024, 65536)
        self.cache_spin.setSingleStep(1024)
        self.cache_spin.setMinimumWidth(104)
        self.cache_spin.valueChanged.connect(lambda _v: self._emit_if_live())
        self._add_row(c_perf, "settings_formula_cache", self.cache_spin, hint_key="settings_formula_cache_hint")

        self.chunk_spin = QSpinBox(self)
        self.chunk_spin.setRange(250, 20000)
        self.chunk_spin.setSingleStep(250)
        self.chunk_spin.setMinimumWidth(104)
        self.chunk_spin.valueChanged.connect(lambda _v: self._emit_if_live())
        self._add_row(c_perf, "settings_stream_chunk", self.chunk_spin, hint_key="settings_stream_chunk_hint")

        self.undo_spin = QSpinBox(self)
        self.undo_spin.setRange(20, 1000)
        self.undo_spin.setSingleStep(20)
        self.undo_spin.setMinimumWidth(104)
        self.undo_spin.valueChanged.connect(lambda _v: self._emit_if_live())
        self._add_row(c_perf, "settings_undo_limit", self.undo_spin, hint_key="settings_undo_limit_hint")
        self._stack.addWidget(self._wrap_category("performance", [c_perf]))

        # 4. Charts
        c_ch = self._make_card("")
        self.chart_sort_combo = self._style_combo(QComboBox(self))
        for skey, sval in (("chart_sort_none", "none"), ("chart_sort_asc", "asc"), ("chart_sort_desc", "desc")):
            self.chart_sort_combo.addItem(t(skey), sval)
        self.chart_sort_combo.currentIndexChanged.connect(lambda _i: self._emit_if_live())
        self._add_row(c_ch, "settings_chart_sort", self.chart_sort_combo, hint_key="settings_chart_sort_hint")

        self.chart_hist_spin = QSpinBox(self)
        self.chart_hist_spin.setRange(5, 50)
        self.chart_hist_spin.setMinimumWidth(104)
        self.chart_hist_spin.valueChanged.connect(lambda _v: self._emit_if_live())
        self._add_row(c_ch, "settings_chart_history", self.chart_hist_spin, hint_key="settings_chart_history_hint")

        self.chart_h_spin = QSpinBox(self)
        self.chart_h_spin.setRange(180, 380)
        self.chart_h_spin.setSingleStep(20)
        self.chart_h_spin.setMinimumWidth(104)
        self.chart_h_spin.valueChanged.connect(lambda _v: self._emit_if_live())
        self._add_row(c_ch, "settings_chart_height", self.chart_h_spin, hint_key="settings_chart_height_hint")

        self.chart_lw_spin = QSpinBox(self)
        self.chart_lw_spin.setRange(1, 5)
        self.chart_lw_spin.setMinimumWidth(104)
        self.chart_lw_spin.valueChanged.connect(lambda _v: self._emit_if_live())
        self._add_row(c_ch, "settings_chart_line_width", self.chart_lw_spin, hint_key="settings_chart_line_width_hint")

        self.chk_chart_pts = self._make_switch(t("settings_chart_points"))
        self.chk_chart_range = self._make_switch(t("settings_chart_autorange"))
        self._add_row(c_ch, "settings_chart_points", self.chk_chart_pts, hint_key="settings_chart_points_hint")
        self._add_row(c_ch, "settings_chart_autorange", self.chk_chart_range, hint_key="settings_chart_autorange_hint")
        self._stack.addWidget(self._wrap_category("charts", [c_ch]))

        # 5. Meshranium (layout-consistent 2-card Connect + Mobile)
        c_mesh_conn = self._make_card("mesh_connect_card")
        mesh_ctrl_wrap = QWidget(self)
        mesh_ctrl_lay = QHBoxLayout(mesh_ctrl_wrap)
        mesh_ctrl_lay.setContentsMargins(0, 0, 0, 0)
        mesh_ctrl_lay.setSpacing(8)
        self.mesh_state_pill = QLabel(t("mesh_status_off"), mesh_ctrl_wrap)
        self.mesh_state_pill.setObjectName("MeshStatePill")
        self.chk_bridge = self._make_switch(t("bridge_toggle"))
        self.chk_bridge.toggled.connect(lambda _c: self._sync_bridge_switch_color())
        mesh_ctrl_lay.addWidget(self.mesh_state_pill)
        mesh_ctrl_lay.addWidget(self.chk_bridge)
        self._add_row(
            c_mesh_conn,
            "bridge_toggle",
            mesh_ctrl_wrap,
            hint_key="settings_meshranium_desc",
        )
        hist_wrap = QWidget(self)
        hist_lay = QHBoxLayout(hist_wrap)
        hist_lay.setContentsMargins(0, 0, 0, 0)
        hist_lay.setSpacing(8)
        self.view_hist_btn = QPushButton(t("bridge_history_title"), hist_wrap)
        if self._on_view_history is not None:
            self.view_hist_btn.clicked.connect(self._on_view_history)
        self.clear_hist_btn = QPushButton(t("settings_clear_bridge_history"), hist_wrap)
        self.clear_hist_btn.clicked.connect(self._on_clear_history)
        hist_lay.addWidget(self.view_hist_btn)
        hist_lay.addWidget(self.clear_hist_btn)
        hist_lay.addStretch(1)
        self._add_row(
            c_mesh_conn,
            "bridge_history_title",
            hist_wrap,
            hint_override=self._endpoint or "",
            stack_on_wide=True,
        )

        c_mesh_mob = self._make_card("mesh_mobile_card")
        self.chk_mesh_mobile = self._make_switch(t("mesh_mobile_toggle"))
        self._add_row(
            c_mesh_mob,
            "mesh_mobile_toggle",
            self.chk_mesh_mobile,
            hint_key="mesh_mobile_hint",
        )
        self._stack.addWidget(self._wrap_category("meshranium", [c_mesh_conn, c_mesh_mob]))

        # 6. CLI & MCP
        c_mcp = self._make_card("")
        self.chk_mcp_live = self._make_switch(t("settings_mcp_live_toggle"))
        self._add_row(
            c_mcp,
            "settings_mcp_live_toggle",
            self.chk_mcp_live,
            hint_key="settings_mcp_desc",
        )
        self.mcp_box = QPlainTextEdit(MCP_CLIENT_JSON, self)
        self.mcp_box.setReadOnly(True)
        self.mcp_box.setFixedHeight(86)
        self._add_row(c_mcp, "settings_mcp_config", self.mcp_box, stack_on_wide=True)

        mcp_btn_wrap = QWidget(self)
        mcp_btn_row = QHBoxLayout(mcp_btn_wrap)
        mcp_btn_row.setContentsMargins(0, 0, 0, 0)
        mcp_btn_row.setSpacing(8)
        self.copy_mcp_btn = QPushButton(t("settings_copy_mcp"), mcp_btn_wrap)
        self.copy_mcp_btn.clicked.connect(
            lambda: self._copy_with_feedback(self.copy_mcp_btn, MCP_CLIENT_JSON, self._t("settings_copy_mcp"))
        )
        self.copy_mcp_guide_btn = QPushButton(t("settings_copy_mcp_guide"), mcp_btn_wrap)
        self.copy_mcp_guide_btn.clicked.connect(
            lambda: self._copy_with_feedback(
                self.copy_mcp_guide_btn, build_mcp_prompt_guide(), self._t("settings_copy_mcp_guide")
            )
        )
        mcp_btn_row.addWidget(self.copy_mcp_btn)
        mcp_btn_row.addWidget(self.copy_mcp_guide_btn)
        mcp_btn_row.addStretch(1)
        self._add_row(c_mcp, "settings_copy_mcp", mcp_btn_wrap, stack_on_wide=True)

        c_cli = self._make_card("settings_cli_commands")
        self.cli_lbl = QLabel(t("settings_cli_desc"), self)
        self.cli_lbl.setWordWrap(True)
        self._add_row(c_cli, "settings_cli_commands", self.cli_lbl, stack_on_wide=True)
        self._stack.addWidget(self._wrap_category("mcp", [c_mcp, c_cli]))

    def _sync_bridge_switch_color(self) -> None:
        if not self.chk_bridge.isChecked():
            self.chk_bridge.set_on_color(None)
            self.mesh_state_pill.setText(self._t("mesh_status_off"))
            self.mesh_state_pill.setProperty("state", "off")
        elif self._bridge_listening:
            self.chk_bridge.set_on_color(self._tokens.success)
            self.mesh_state_pill.setText(self._t("mesh_status_on"))
            self.mesh_state_pill.setProperty("state", "on")
        else:
            self.chk_bridge.set_on_color(self._tokens.danger)
            self.mesh_state_pill.setText(self._t("mesh_status_error"))
            self.mesh_state_pill.setProperty("state", "error")
        self.mesh_state_pill.style().unpolish(self.mesh_state_pill)
        self.mesh_state_pill.style().polish(self.mesh_state_pill)

    def set_bridge_listening(self, listening: bool) -> None:
        self._bridge_listening = bool(listening)
        self._sync_bridge_switch_color()

    def set_tokens(self, tokens: ThemeTokens) -> None:
        self._tokens = tokens
        for sw in self._switches:
            sw.set_tokens(tokens)
        self._sync_bridge_switch_color()

    def set_compact(self, compact: bool) -> None:
        self._compact = bool(compact)
        if compact:
            self._outer_lay.setContentsMargins(12, 12, 12, 12)
            self._nav_scroll.setFixedHeight(44)
        elif self._embedded:
            self._outer_lay.setContentsMargins(24, 18, 24, 14)
            self._nav_scroll.setFixedHeight(40)
        else:
            self._outer_lay.setContentsMargins(16, 14, 16, 10)
            self._nav_scroll.setFixedHeight(40)
        self._sync_nav_mode()

    def select_category(self, cat_id: str) -> None:
        if cat_id not in self._cat_scrolls:
            return
        self._active_cat = cat_id
        self._stack.setCurrentWidget(self._cat_scrolls[cat_id])
        for cid, key in _CATEGORY_KEYS:
            for btn in (self._nav_btns[cid], self._rail_btns[cid]):
                btn.setProperty("active", cid == cat_id)
                btn.style().unpolish(btn)
                btn.style().polish(btn)
            if cid == cat_id:
                self._page_title.setText(self._t(key))
        self._apply_search(self.search_input.text())

    def _apply_search(self, raw_query: str) -> None:
        query = raw_query.strip().casefold()
        total_visible = 0
        first_match_cat: str | None = None
        for cid, cards in self._cards_by_cat.items():
            cat_visible = 0
            for card in cards:
                cat_visible += card.filter_rows(query)
            self._nav_btns[cid].setEnabled(cat_visible > 0 or not query)
            self._rail_btns[cid].setEnabled(cat_visible > 0 or not query)
            if cat_visible > 0 and first_match_cat is None:
                first_match_cat = cid
            total_visible += cat_visible
        if query and first_match_cat is not None and self._cards_by_cat.get(self._active_cat):
            active_vis = sum(1 for c in self._cards_by_cat[self._active_cat] if c.isVisible())
            if active_vis == 0:
                self._active_cat = first_match_cat
                self._stack.setCurrentWidget(self._cat_scrolls[first_match_cat])
        self.no_matches_lbl.setVisible(bool(query) and total_visible == 0)

    def _emit_if_live(self) -> None:
        if self._live_apply and not self._loading:
            self.settingsChanged.emit(self.to_settings())

    def load_from(self, s: AppSettings) -> None:
        self._loading = True
        try:
            self.theme_combo.setCurrentIndex(max(0, self.theme_combo.findData(s.theme)))
            self.density_combo.setCurrentIndex(max(0, self.density_combo.findData(s.density)))
            self.mobile_density_combo.setCurrentIndex(
                max(0, self.mobile_density_combo.findData(s.mobile_density))
            )
            self.chk_touch_mode.setChecked(s.touch_mode)
            self.font_spin.setValue(s.font_size)
            self.col_w_spin.setValue(s.default_col_width)
            self.chk_grid.setChecked(s.show_gridlines)
            self.chk_alt.setChecked(s.alternating_rows)
            self.chk_zero.setChecked(s.hide_zero_values)
            self.chk_smooth.setChecked(s.smooth_scroll)
            self.chk_anim.setChecked(s.ui_animations)
            self.chk_theme_grid.setChecked(s.apply_theme_to_grid)
            self.lang_combo.setCurrentIndex(max(0, self.lang_combo.findData(s.language)))
            self.dec_combo.setCurrentIndex(max(0, self.dec_combo.findData(s.decimal_separator)))
            self.dec_places_combo.setCurrentIndex(max(0, self.dec_places_combo.findData(s.decimal_places)))
            self.enter_combo.setCurrentIndex(max(0, self.enter_combo.findData(s.enter_move_direction)))
            self.autosave_spin.setValue(s.autosave_minutes)
            self.chk_recalc.setChecked(s.auto_recalculate)
            self.cache_spin.setValue(s.formula_cache_size)
            self.chunk_spin.setValue(s.stream_chunk_size)
            self.undo_spin.setValue(s.max_undo_steps)
            self.chart_sort_combo.setCurrentIndex(max(0, self.chart_sort_combo.findData(s.default_chart_sort)))
            self.chart_hist_spin.setValue(s.max_chart_history)
            self.chart_h_spin.setValue(s.chart_height)
            self.chart_lw_spin.setValue(s.chart_line_width)
            self.chk_chart_pts.setChecked(s.chart_show_points)
            self.chk_chart_range.setChecked(s.chart_auto_range)
            self.chk_bridge.setChecked(s.meshranium_enabled)
            self.chk_mcp_live.setChecked(s.mcp_live_enabled)
        finally:
            self._loading = False
        self._sync_bridge_switch_color()

    def to_settings(self) -> AppSettings:
        return AppSettings(
            theme=str(self.theme_combo.currentData()),
            language=str(self.lang_combo.currentData()),
            density=str(self.density_combo.currentData()),  # type: ignore[arg-type]
            mobile_density=str(self.mobile_density_combo.currentData()),  # type: ignore[arg-type]
            touch_mode=self.chk_touch_mode.isChecked(),
            font_size=self.font_spin.value(),
            default_col_width=self.col_w_spin.value(),
            show_gridlines=self.chk_grid.isChecked(),
            alternating_rows=self.chk_alt.isChecked(),
            hide_zero_values=self.chk_zero.isChecked(),
            smooth_scroll=self.chk_smooth.isChecked(),
            ui_animations=self.chk_anim.isChecked(),
            apply_theme_to_grid=self.chk_theme_grid.isChecked(),
            decimal_separator=str(self.dec_combo.currentData()),  # type: ignore[arg-type]
            decimal_places=int(self.dec_places_combo.currentData()),
            enter_move_direction=str(self.enter_combo.currentData()),  # type: ignore[arg-type]
            autosave_minutes=self.autosave_spin.value(),
            auto_recalculate=self.chk_recalc.isChecked(),
            formula_cache_size=self.cache_spin.value(),
            stream_chunk_size=self.chunk_spin.value(),
            max_undo_steps=self.undo_spin.value(),
            default_chart_sort=str(self.chart_sort_combo.currentData()),  # type: ignore[arg-type]
            max_chart_history=self.chart_hist_spin.value(),
            chart_height=self.chart_h_spin.value(),
            chart_line_width=self.chart_lw_spin.value(),
            chart_show_points=self.chk_chart_pts.isChecked(),
            chart_auto_range=self.chk_chart_range.isChecked(),
            meshranium_enabled=self.chk_bridge.isChecked(),
            mcp_live_enabled=self.chk_mcp_live.isChecked(),
        ).normalized()

    def restore_defaults(self) -> None:
        self.load_from(AppSettings())
        self._emit_if_live()

    def _repopulate_combo(self, combo: QComboBox, pairs: tuple[tuple[str, object], ...]) -> None:
        cur = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        for key, val in pairs:
            combo.addItem(self._t(key), val)
        combo.setCurrentIndex(max(0, combo.findData(cur)))
        combo.blockSignals(False)

    def retranslate(self, translator: Callable[[str], str]) -> None:
        """Update 100% of visible Settings strings, combos, hints, and search_text live."""
        self._t = translator
        self._rail_title.setText(translator("settings_title").upper())
        self.search_input.setPlaceholderText(translator("settings_search_placeholder"))
        self.no_matches_lbl.setText(translator("settings_no_matches"))
        self.shortcuts_btn.setText(translator("settings_shortcuts"))
        self.reset_btn.setText(translator("settings_reset_defaults"))
        self._repopulate_combo(
            self.mobile_density_combo,
            (
                ("mobile_density_auto", "auto"),
                ("mobile_density_compact", "compact"),
                ("mobile_density_normal", "normal"),
            ),
        )
        for cid, key in _CATEGORY_KEYS:
            label = translator(key).replace("&", "&&")
            self._nav_btns[cid].setText(label)
            self._rail_btns[cid].setText(label)
            if cid == self._active_cat:
                self._page_title.setText(translator(key))
        for card in self._all_cards:
            if card.title_key:
                card.set_title(translator(card.title_key))
        for row in self._all_rows:
            if row.title_key:
                hint = translator(row.hint_key) if row.hint_key else None
                row.set_text(translator(row.title_key), hint)
        self._repopulate_combo(
            self.theme_combo,
            (("theme_system", "system"), *((f"theme_{n}", n) for n in THEMES)),
        )
        self._repopulate_combo(
            self.density_combo,
            (("density_compact", "compact"), ("density_comfortable", "comfortable"), ("density_spacious", "spacious")),
        )
        self._repopulate_combo(
            self.dec_combo,
            (("decimal_auto", "auto"), ("decimal_dot", "dot"), ("decimal_comma", "comma")),
        )
        self.dec_places_combo.setItemText(0, translator("decimal_auto"))
        self._repopulate_combo(
            self.enter_combo,
            (("enter_down", "down"), ("enter_right", "right"), ("enter_stay", "stay")),
        )
        self._repopulate_combo(
            self.chart_sort_combo,
            (("chart_sort_none", "none"), ("chart_sort_asc", "asc"), ("chart_sort_desc", "desc")),
        )
        self.view_hist_btn.setText(translator("bridge_history_title"))
        self.clear_hist_btn.setText(translator("settings_clear_bridge_history"))
        self.copy_mcp_btn.setText(translator("settings_copy_mcp"))
        self.copy_mcp_guide_btn.setText(translator("settings_copy_mcp_guide"))
        self.cli_lbl.setText(translator("settings_cli_desc"))
        self._sync_bridge_switch_color()
        self._apply_search(self.search_input.text())

    def _copy_with_feedback(self, btn: QPushButton, payload: str, label: str) -> None:
        if (cb := QApplication.clipboard()) is not None:
            cb.setText(payload)
        btn.setText(self._t("copied_feedback"))
        QTimer.singleShot(1400, lambda: btn.setText(label))
