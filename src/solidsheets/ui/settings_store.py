"""QSettings persistence helpers mapping AppSettings fields cleanly without bloat."""

from __future__ import annotations

from PySide6.QtCore import QSettings

from solidsheets.core.settings import AppSettings
from solidsheets.locales import tag_for_lcid

_QSETTINGS_MAP: tuple[tuple[str, str, object], ...] = (
    ("theme", "appTheme", "light"),
    ("density", "appDensity", "compact"),
    ("mobile_density", "mobileDensity", "auto"),
    ("touch_mode", "touchMode", False),
    ("font_size", "appFontSize", 10),
    ("default_col_width", "defaultColWidth", 100),
    ("show_gridlines", "showGridlines", True),
    ("alternating_rows", "alternatingRows", True),
    ("hide_zero_values", "hideZeroValues", False),
    ("smooth_scroll", "smoothScroll", True),
    ("ui_animations", "uiAnimations", True),
    ("apply_theme_to_grid", "applyThemeToGrid", False),
    ("decimal_separator", "decimalSeparator", "auto"),
    ("decimal_places", "decimalPlaces", -1),
    ("enter_move_direction", "enterMoveDirection", "down"),
    ("autosave_minutes", "autosaveMinutes", 0),
    ("auto_recalculate", "autoRecalculate", True),
    ("formula_cache_size", "formulaCacheSize", 16384),
    ("stream_chunk_size", "streamChunkSize", 2000),
    ("max_undo_steps", "maxUndoSteps", 200),
    ("default_chart_sort", "defaultChartSort", "none"),
    ("max_chart_history", "maxChartHistory", 20),
    ("chart_height", "chartHeight", 260),
    ("chart_line_width", "chartLineWidth", 2),
    ("chart_show_points", "chartShowPoints", False),
    ("chart_auto_range", "chartAutoRange", True),
    ("meshranium_enabled", "meshraniumEnabled", False),
    ("mcp_live_enabled", "mcpLiveEnabled", False),
)


def load_app_settings(qs: QSettings) -> AppSettings:
    """Read persisted settings from `QSettings` and return a normalized `AppSettings`."""
    raw: dict[str, object] = {"language": tag_for_lcid(qs.value("appLanguage", "1252"))}
    for attr, key, default in _QSETTINGS_MAP:
        raw[attr] = qs.value(key, default)
    return AppSettings.from_dict(raw)


def save_app_settings(qs: QSettings, s: AppSettings) -> None:
    """Persist `AppSettings` fields into `QSettings`."""
    qs.setValue("appLanguage", s.language)
    for attr, key, _default in _QSETTINGS_MAP:
        qs.setValue(key, getattr(s, attr))
