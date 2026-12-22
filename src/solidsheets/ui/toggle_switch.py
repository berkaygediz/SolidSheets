"""Material 3 expressive pill toggle switch and SVG checkmark styling for SolidSheets."""

from __future__ import annotations

import tempfile
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QRectF,
    QSignalBlocker,
    QSize,
    Qt,
    QVariantAnimation,
)
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QAbstractButton, QApplication, QSizePolicy, QWidget

from solidsheets.ui.theme import LIGHT, ThemeTokens

__all__ = [
    "MaterialSwitch",
    "checkbox_indicator_qss",
    "checkmark_svg_path",
]


def _contrast_ink(bg: QColor) -> QColor:
    lum = (0.299 * bg.red() + 0.587 * bg.green() + 0.114 * bg.blue()) / 255.0
    return QColor(17, 24, 39) if lum > 0.58 else QColor(255, 255, 255)


@lru_cache(maxsize=16)
def checkmark_svg_path(stroke_hex: str) -> str:
    """Write a crisp 16x16 SVG checkmark file for Qt QSS ``image: url(...)``."""
    safe = "".join(ch for ch in stroke_hex.lower() if ch in "0123456789abcdef") or "ffffff"
    cache_dir = Path(tempfile.gettempdir()) / "solidsheets_ui_icons"
    cache_dir.mkdir(parents=True, exist_ok=True)
    svg_path = cache_dir / f"check_{safe}.svg"
    content = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none">'
        f'<path d="M3.2 8.4L6.4 11.6L12.8 4.8" stroke="#{safe}" '
        'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>'
        "</svg>"
    )
    try:
        if not svg_path.is_file() or svg_path.read_text(encoding="utf-8") != content:
            svg_path.write_text(content, encoding="utf-8")
    except OSError:
        pass
    return svg_path.as_posix()


def checkbox_indicator_qss(
    tokens: ThemeTokens,
    *,
    scope: str = "",
    size: int = 15,
    radius: int = 3,
) -> str:
    """Return QSS rules giving ``QCheckBox`` indicators a crisp checkmark."""
    prefix = f"{scope} " if scope else ""
    check_url = checkmark_svg_path(_contrast_ink(QColor(tokens.accent)).name())
    return (
        f"{prefix}QCheckBox::indicator {{ width: {size}px; height: {size}px; "
        f"border: 1.5px solid {tokens.border}; border-radius: {radius}px; "
        f"background: {tokens.base}; }}"
        f"{prefix}QCheckBox::indicator:hover {{ border-color: {tokens.accent}; }}"
        f"{prefix}QCheckBox::indicator:checked {{ background: {tokens.accent}; "
        f"border-color: {tokens.accent}; image: url({check_url}); }}"
        f"{prefix}QCheckBox::indicator:disabled {{ "
        f"background: {tokens.header_bg}; border-color: {tokens.border}; }}"
    )


class MaterialSwitch(QAbstractButton):
    """Material 3 expressive pill toggle switch matching the desktop layout ecosystem."""

    def __init__(
        self,
        tokens: ThemeTokens = LIGHT,
        parent: QWidget | None = None,
        *,
        label: str = "",
        compact: bool = False,
        object_name: str = "ss-switch",
    ) -> None:
        super().__init__(parent)
        self._tokens = tokens
        self._compact = compact
        self._on_color: str | None = None
        self._pos = 0.0
        self._hovered = False
        self._anim: QVariantAnimation | None = None
        self.setObjectName(object_name)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        if label:
            self.setText(label)
        self._track_w = 36.0 if compact else 46.0
        self._track_h = 20.0 if compact else 26.0
        self.toggled.connect(self.animate_to)
        if label:
            self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
            self.setMinimumSize(self.sizeHint())
        else:
            self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            self.setFixedSize(self._fixed_dims())

    def _fixed_dims(self) -> QSize:
        return QSize(40, 24) if self._compact else QSize(50, 30)

    def sizeHint(self) -> QSize:  # noqa: N802
        base = self._fixed_dims()
        text = self.text()
        if not text:
            return base
        text_w = self.fontMetrics().horizontalAdvance(text)
        return QSize(base.width() + 8 + text_w + 4, max(base.height(), 28))

    def set_tokens(self, tokens: ThemeTokens) -> None:
        self._tokens = tokens
        self.update()

    def set_on_color(self, color_hex: str | None) -> None:
        """Override the checked track colour (e.g. semantic green/red status)."""
        if self._on_color == color_hex:
            return
        self._on_color = color_hex
        self.update()

    def on_color_hex(self) -> str | None:
        return self._on_color

    def set_checked_immediate(self, checked: bool) -> None:
        """Set toggle state immediately without running the glide animation."""
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
        with QSignalBlocker(self):
            self.setChecked(checked)
        self._pos = 1.0 if checked else 0.0
        self.update()

    def animate_to(self, checked: bool) -> None:
        """Animate the switch thumb smoothly toward ``checked``."""
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
        target = 1.0 if checked else 0.0
        if (
            not self.isVisible()
            or QApplication.platformName() == "offscreen"
            or abs(self._pos - target) < 0.01
        ):
            self._pos = target
            self.update()
            return
        anim = QVariantAnimation(self)
        anim.setStartValue(self._pos)
        anim.setEndValue(target)
        anim.setDuration(140)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.valueChanged.connect(lambda v: self._set_pos(float(v)))
        anim.finished.connect(lambda: setattr(self, "_anim", None))
        self._anim = anim
        anim.start()

    def _set_pos(self, pos: float) -> None:
        self._pos = pos
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        del event
        t = self._tokens
        p = self._pos
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        enabled = self.isEnabled()
        track_w = self._track_w
        track_h = self._track_h
        has_label = bool(self.text())
        tx = 2.0 if has_label else (self.width() - track_w) / 2.0
        ty = (self.height() - track_h) / 2.0
        track_rect = QRectF(tx, ty, track_w, track_h)
        radius = track_h / 2.0

        if self.hasFocus() and enabled:
            painter.setPen(QPen(QColor(t.accent), 2.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(
                track_rect.adjusted(-2.0, -2.0, 2.0, 2.0), radius + 2.0, radius + 2.0
            )

        if not enabled:
            track_bg = QColor(t.header_bg)
            track_border = QColor(t.border)
            thumb_color = QColor(t.subtext)
        else:
            off_bg = QColor(t.header_bg)
            on_bg = QColor(self._on_color if self._on_color else t.accent)
            track_bg = QColor(
                round(off_bg.red() + (on_bg.red() - off_bg.red()) * p),
                round(off_bg.green() + (on_bg.green() - off_bg.green()) * p),
                round(off_bg.blue() + (on_bg.blue() - off_bg.blue()) * p),
            )
            off_br = QColor(t.border_strong)
            track_border = QColor(
                round(off_br.red() + (on_bg.red() - off_br.red()) * p),
                round(off_br.green() + (on_bg.green() - off_br.green()) * p),
                round(off_br.blue() + (on_bg.blue() - off_br.blue()) * p),
            )
            off_th = QColor(t.subtext)
            on_th = _contrast_ink(on_bg)
            thumb_color = QColor(
                round(off_th.red() + (on_th.red() - off_th.red()) * p),
                round(off_th.green() + (on_th.green() - off_th.green()) * p),
                round(off_th.blue() + (on_th.blue() - off_th.blue()) * p),
            )

        painter.setBrush(track_bg)
        painter.setPen(QPen(track_border, 1.6 if p < 0.5 else 1.0))
        painter.drawRoundedRect(track_rect, radius, radius)

        min_d = 11.0 if self._compact else 15.0
        max_d = 15.0 if self._compact else 20.0
        thumb_d = min_d + (max_d - min_d) * p
        if self._hovered and enabled and p < 0.5:
            thumb_d = min_d + 2.0
        if self.isDown() and enabled:
            thumb_d = min(max_d + 2.0, thumb_d + 2.0)
        pad = track_h / 2.0
        cx = tx + pad + (track_w - 2 * pad) * p
        cy = ty + track_h / 2.0
        if self._hovered and enabled:
            halo = QColor(t.accent if p > 0.5 else t.text)
            halo.setAlpha(28)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(halo)
            painter.drawEllipse(QPointF(cx, cy), 10.5 if self._compact else 12.0, 10.5 if self._compact else 12.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(thumb_color)
        painter.drawEllipse(QPointF(cx, cy), thumb_d / 2.0, thumb_d / 2.0)

        # Crisp checkmark inside thumb when ON (exact desktop layout MaterialSwitch)
        if p > 0.65 and enabled:
            alpha = min(255, round(((p - 0.65) / 0.35) * 255))
            check_col = QColor(self._on_color if self._on_color else t.accent)
            check_col.setAlpha(alpha)
            s = thumb_d * 0.28
            cpen = QPen(check_col, 1.7 if not self._compact else 1.4)
            cpen.setCapStyle(Qt.PenCapStyle.RoundCap)
            cpen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(cpen)
            painter.drawLine(QPointF(cx - s, cy + s * 0.05), QPointF(cx - s * 0.2, cy + s * 0.85))
            painter.drawLine(QPointF(cx - s * 0.2, cy + s * 0.85), QPointF(cx + s * 1.1, cy - s * 0.75))

        if has_label:
            painter.setPen(QColor(t.text if enabled else t.subtext))
            text_x = int(tx + track_w + 8)
            painter.drawText(
                QRectF(text_x, 0.0, max(0.0, self.width() - text_x), float(self.height())),
                int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                self.text(),
            )
        painter.end()
