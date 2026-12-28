"""Qt-free application settings model with bounds clamping and serialization."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Literal

DensityMode = Literal["compact", "comfortable", "spacious"]
MobileDensityMode = Literal["auto", "compact", "normal"]
DecimalMode = Literal["auto", "dot", "comma"]
ChartSortMode = Literal["none", "asc", "desc"]
EnterDirection = Literal["down", "right", "stay"]

_VALID_THEMES = ("system", "light", "dark", "high_contrast", "frutiger_aero", "win98", "luna", "aqua")


@dataclass(slots=True)
class AppSettings:
    """User-configurable appearance, editing, calculation, chart, and integration preferences."""

    theme: str = "system"
    language: str = "en"
    density: DensityMode = "compact"
    mobile_density: MobileDensityMode = "auto"
    touch_mode: bool = False
    font_size: int = 10
    default_col_width: int = 100
    show_gridlines: bool = True
    alternating_rows: bool = True
    hide_zero_values: bool = False
    smooth_scroll: bool = True
    ui_animations: bool = True
    apply_theme_to_grid: bool = False
    decimal_separator: DecimalMode = "auto"
    decimal_places: int = -1
    enter_move_direction: EnterDirection = "down"
    autosave_minutes: int = 0
    auto_recalculate: bool = True
    formula_cache_size: int = 16384
    stream_chunk_size: int = 2000
    max_undo_steps: int = 200
    default_chart_sort: ChartSortMode = "none"
    max_chart_history: int = 20
    chart_height: int = 260
    chart_line_width: int = 2
    chart_show_points: bool = False
    chart_auto_range: bool = True
    meshranium_enabled: bool = False
    mcp_live_enabled: bool = False

    def normalized(self) -> AppSettings:
        """Clamp numeric fields and validate literal choices."""
        density: DensityMode = (
            self.density if self.density in ("compact", "comfortable", "spacious") else "compact"
        )
        mobile_density: MobileDensityMode = (
            self.mobile_density if self.mobile_density in ("auto", "compact", "normal") else "auto"
        )
        dec: DecimalMode = (
            self.decimal_separator if self.decimal_separator in ("auto", "dot", "comma") else "auto"
        )
        csort: ChartSortMode = (
            self.default_chart_sort
            if self.default_chart_sort in ("none", "asc", "desc")
            else "none"
        )
        enter_dir: EnterDirection = (
            self.enter_move_direction
            if self.enter_move_direction in ("down", "right", "stay")
            else "down"
        )
        return AppSettings(
            theme=self.theme if self.theme in _VALID_THEMES else "system",
            language=self.language or "en",
            density=density,
            mobile_density=mobile_density,
            touch_mode=bool(self.touch_mode),
            font_size=max(8, min(18, int(self.font_size))),
            default_col_width=max(60, min(240, int(self.default_col_width))),
            show_gridlines=bool(self.show_gridlines),
            alternating_rows=bool(self.alternating_rows),
            hide_zero_values=bool(self.hide_zero_values),
            smooth_scroll=bool(self.smooth_scroll),
            ui_animations=bool(self.ui_animations),
            apply_theme_to_grid=bool(self.apply_theme_to_grid),
            decimal_separator=dec,
            decimal_places=max(-1, min(6, int(self.decimal_places))),
            enter_move_direction=enter_dir,
            autosave_minutes=max(0, min(30, int(self.autosave_minutes))),
            auto_recalculate=bool(self.auto_recalculate),
            formula_cache_size=max(1024, min(65536, int(self.formula_cache_size))),
            stream_chunk_size=max(250, min(20000, int(self.stream_chunk_size))),
            max_undo_steps=max(20, min(1000, int(self.max_undo_steps))),
            default_chart_sort=csort,
            max_chart_history=max(5, min(50, int(self.max_chart_history))),
            chart_height=max(180, min(380, int(self.chart_height))),
            chart_line_width=max(1, min(5, int(self.chart_line_width))),
            chart_show_points=bool(self.chart_show_points),
            chart_auto_range=bool(self.chart_auto_range),
            meshranium_enabled=bool(self.meshranium_enabled),
            mcp_live_enabled=bool(self.mcp_live_enabled),
        )

    @property
    def row_height(self) -> int:
        if self.density == "spacious":
            return 30
        return 26 if self.density == "comfortable" else 22

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, object]) -> AppSettings:
        defaults = cls()
        kwargs: dict[str, object] = {}
        for key, default_val in asdict(defaults).items():
            val = raw.get(key, default_val)
            if isinstance(default_val, bool):
                if isinstance(val, str):
                    kwargs[key] = val.strip().lower() in ("1", "true", "yes", "on")
                else:
                    kwargs[key] = bool(val)
            elif isinstance(default_val, int):
                try:
                    kwargs[key] = int(val)  # type: ignore[arg-type]
                except (TypeError, ValueError):
                    kwargs[key] = default_val
            else:
                kwargs[key] = str(val) if val is not None else default_val
        return cls(**kwargs).normalized()  # type: ignore[arg-type]
