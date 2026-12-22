"""Responsive viewport controller adapting menubar, toolbars, formula bar, and chart drawer."""

from __future__ import annotations

from typing import Literal

ViewportMode = Literal["mobile", "tablet", "desktop"]

MOBILE_BREAKPOINT = 640
TABLET_BREAKPOINT = 1024


def mode_for_width(width: int) -> ViewportMode:
    """Classify a window width into `mobile`, `tablet`, or `desktop`."""
    if width < MOBILE_BREAKPOINT:
        return "mobile"
    if width < TABLET_BREAKPOINT:
        return "tablet"
    return "desktop"


class ResponsiveController:
    """Applies non-destructive layout adaptations across mobile, tablet, and desktop widths."""

    def __init__(self, win) -> None:
        self._win = win
        self.mode: ViewportMode | None = None

    def update_for_width(self, width: int) -> ViewportMode:
        """Adapt menubar, toolbars, formula bar, and chart drawer placement for `width`."""
        win = self._win
        new_mode = mode_for_width(width)
        in_start = getattr(win, "is_start_screen_active", lambda: False)()
        win.sheet_tabs.status_label.setVisible(width >= 760)
        win.status_stats.setVisible(width >= 480)
        win.sheet_tabs.zoom_slider.setVisible(width >= 560)
        win.sheet_tabs.zoom_label.setVisible(width >= 560)

        if hasattr(win, "start_screen"):
            win.start_screen.set_compact(new_mode == "mobile")

        if in_start:
            self.mode = new_mode
            win.menuBar().setVisible(False)
            win.main_toolbar.setVisible(False)
            win.fmt_toolbar.setVisible(False)
            if hasattr(win, "ribbon"):
                win.ribbon.setVisible(False)
            return new_mode

        # Ribbon-first chrome across desktop, tablet, and mobile
        win.menuBar().setVisible(False)
        win.main_toolbar.setVisible(False)
        win.fmt_toolbar.setVisible(False)
        is_mobile = new_mode == "mobile"
        touch_on = is_mobile or bool(getattr(win.app_settings, "touch_mode", False))
        mob_density = str(getattr(win.app_settings, "mobile_density", "auto"))
        if hasattr(win, "ribbon"):
            win.ribbon.setVisible(True)
            win.ribbon.set_touch_and_density(
                mobile=is_mobile,
                touch=touch_on,
                density=mob_density,
            )

        if is_mobile:
            win.main_toolbar.set_responsive_mode("mobile")
            win.formula_bar.name_box.setFixedWidth(58)
            if hasattr(win.formula_bar, "set_mobile_mode"):
                win.formula_bar.set_mobile_mode(True)
            win.sheet_tabs.set_mobile_mode(True)
            win.grid.set_touch_mode(True, win.app_settings.row_height, density=mob_density)
            win.graph_dock.set_placement("bottom")
        elif new_mode == "tablet":
            win.main_toolbar.set_responsive_mode("tablet")
            win.formula_bar.name_box.setFixedWidth(70)
            if hasattr(win.formula_bar, "set_mobile_mode"):
                win.formula_bar.set_mobile_mode(touch_on)
            win.sheet_tabs.set_mobile_mode(touch_on)
            win.grid.set_touch_mode(touch_on, win.app_settings.row_height, density=mob_density)
            win.graph_dock.set_placement("bottom" if width < 780 else "right")
        else:
            win.main_toolbar.set_responsive_mode("desktop")
            win.formula_bar.name_box.setFixedWidth(84)
            if hasattr(win.formula_bar, "set_mobile_mode"):
                win.formula_bar.set_mobile_mode(touch_on)
            win.sheet_tabs.set_mobile_mode(touch_on)
            win.grid.set_touch_mode(touch_on, win.app_settings.row_height, density=mob_density)
            win.graph_dock.set_placement("right")

        self.mode = new_mode
        return new_mode
