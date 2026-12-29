# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and SolidSheets contributors
"""WYSIWYG font family picker with Theme Fonts, typeface preview, script samples, and resize grip."""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache
from typing import Any

from PySide6.QtCore import QEvent, QModelIndex, QPoint, QRect, QSize, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetrics,
    QMouseEvent,
    QPainter,
    QPen,
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFrame,
    QListView,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)

from solidsheets.ui.theme import LIGHT, ThemeTokens

__all__ = ["WysiwygFontComboBox", "script_sample_for_family"]

ROLE_KIND = Qt.ItemDataRole.UserRole + 41
ROLE_FAMILY = Qt.ItemDataRole.UserRole + 42
ROLE_BADGE = Qt.ItemDataRole.UserRole + 43
ROLE_SCRIPT = Qt.ItemDataRole.UserRole + 44


_METRIC_PREVIEW_ALIASES: dict[str, tuple[str, ...]] = {
    "calibri": ("Carlito", "Liberation Sans", "Roboto"),
    "carlito": ("Carlito", "Liberation Sans", "Noto Sans", "Roboto"),
    "cambria": ("Caladea", "Liberation Serif", "Noto Serif", "Droid Serif"),
    "georgia": ("Gelasio", "Liberation Serif", "Noto Serif", "Droid Serif"),
    "arial": ("Arimo", "Liberation Sans", "DejaVu Sans", "Roboto"),
    "times new roman": ("Tinos", "Liberation Serif", "Noto Serif", "Droid Serif"),
    "times": ("Tinos", "Liberation Serif", "Noto Serif", "Droid Serif"),
    "verdana": ("DejaVu Sans", "Arimo", "Liberation Sans"),
    "consolas": ("Cousine", "Liberation Mono", "DejaVu Sans Mono", "Droid Sans Mono", "Noto Sans Mono"),
    "courier new": ("Cousine", "Liberation Mono", "DejaVu Sans Mono", "Droid Sans Mono", "Noto Sans Mono"),
    "courier": ("Cousine", "Liberation Mono", "DejaVu Sans Mono", "Droid Sans Mono", "Noto Sans Mono"),
    "segoe ui": ("Carlito", "Noto Sans", "Arimo", "Roboto"),
    "tahoma": ("Arimo", "DejaVu Sans", "Roboto"),
    "trebuchet ms": ("Arimo", "DejaVu Sans", "Roboto"),
}


def _resolve_preview_family(raw_family: str) -> str:
    """Resolve a font name or stack to an installed QFont family with metric-compatible fallback."""
    if not raw_family:
        return ""
    try:
        installed = {f.lower(): f for f in QFontDatabase.families()}
    except Exception:
        installed = {}
    parts = [p.strip().strip("'\"") for p in raw_family.split(",")]
    generics = {"sans-serif", "serif", "monospace", "cursive", "fantasy"}
    for cand in parts:
        if not cand or cand.lower() in generics:
            continue
        match = installed.get(cand.lower())
        if match:
            return match
        for alias in _METRIC_PREVIEW_ALIASES.get(cand.lower(), ()):
            alias_match = installed.get(alias.lower())
            if alias_match:
                return alias_match
    for cand in parts:
        if cand and cand.lower() not in generics:
            return cand
    return parts[0] if parts else raw_family


@lru_cache(maxsize=2048)
def script_sample_for_family(family: str) -> str:
    """Return a short native-script preview badge for non-Latin script fonts."""
    family = _resolve_preview_family(family)
    if not family:
        return ""
    try:
        systems = QFontDatabase.writingSystems(family)
    except Exception:
        return ""
    has_latin = QFontDatabase.WritingSystem.Latin in systems
    lo = family.lower()
    if QFontDatabase.WritingSystem.Hebrew in systems and (
        not has_latin or "hebrew" in lo or lo in {"alef", "david", "frank ruhl", "miriam", "aharoni", "gisha", "rod"}
    ):
        return "\u05d0\u05d1\u05d2\u05d3 \u05d4\u05d5\u05d6"
    if QFontDatabase.WritingSystem.Arabic in systems and (
        not has_latin
        or any(
            k in lo
            for k in ("arab", "amiri", "naskh", "kufi", "andalus", "aldhabi", "scheherazade", "sakkal", "traditional", "simplified", "quran", "tajawal", "cairo")
        )
    ):
        return "\u0623\u0628\u062c\u062f \u0647\u0648\u0632"
    if not has_latin:
        if QFontDatabase.WritingSystem.SimplifiedChinese in systems or QFontDatabase.WritingSystem.TraditionalChinese in systems:
            return "\u4e2d\u6587\u793a\u4f8b"
        if QFontDatabase.WritingSystem.Japanese in systems:
            return "\u65e5\u672c\u8a9e"
        if QFontDatabase.WritingSystem.Korean in systems:
            return "\ud55c\uae00"
    return ""


class _WysiwygFontDelegate(QStyledItemDelegate):
    """Paints section headers, separators, and real-typeface font rows using ThemeTokens."""

    def __init__(self, tokens: ThemeTokens = LIGHT, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._tokens = tokens
        self._touch_mode: bool = False
        self._font_cache: dict[str, QFont] = {}

    def set_tokens(self, tokens: ThemeTokens) -> None:
        self._tokens = tokens

    def _preview_font(self, family: str) -> QFont:
        resolved = _resolve_preview_family(family)
        cached = self._font_cache.get(resolved)
        if cached is not None:
            return cached
        f = QFont(resolved, 11)
        f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        self._font_cache[resolved] = f
        return f

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:  # noqa: N802
        kind = index.data(ROLE_KIND)
        width = max(240, option.rect.width())
        touch = bool(getattr(self, "_touch_mode", False))
        if kind == "header":
            return QSize(width, 30 if touch else 26)
        if kind == "separator":
            return QSize(width, 9)
        return QSize(width, 36 if touch else 28)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex,
    ) -> None:
        painter.save()
        rect = option.rect
        t = self._tokens
        bg = QColor(t.base)
        fg = QColor(t.text)
        muted = QColor(t.subtext)
        border = QColor(t.border)
        sel_bg = QColor(t.selection_bg)
        sel_fg = QColor(t.selection_text)
        kind = index.data(ROLE_KIND) or "font"

        if kind == "separator":
            painter.fillRect(rect, bg)
            y = rect.center().y()
            painter.setPen(QPen(border, 1))
            painter.drawLine(rect.left() + 6, y, rect.right() - 6, y)
            painter.restore()
            return

        if kind == "header":
            painter.fillRect(rect, bg)
            hdr_font = QFont(option.font)
            hdr_font.setBold(True)
            hdr_font.setPointSizeF(9.5)
            painter.setFont(hdr_font)
            painter.setPen(fg)
            painter.drawText(
                rect.adjusted(10, 2, -10, 0),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                str(index.data(Qt.ItemDataRole.DisplayRole) or ""),
            )
            painter.restore()
            return

        selected = bool(
            option.state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver)
        )
        painter.fillRect(rect, sel_bg if selected else bg)

        family = str(index.data(ROLE_FAMILY) or index.data(Qt.ItemDataRole.DisplayRole) or "")
        display = str(index.data(Qt.ItemDataRole.DisplayRole) or family)
        badge = str(index.data(ROLE_BADGE) or "")
        sample = str(index.data(ROLE_SCRIPT) or "")
        right_text = badge or sample

        right_width = 0
        if right_text:
            if badge:
                badge_font = QFont(option.font)
                badge_font.setPointSizeF(9.0)
                fm_r = QFontMetrics(badge_font)
                right_width = fm_r.horizontalAdvance(right_text) + 14
                painter.setFont(badge_font)
                painter.setPen(sel_fg if selected else muted)
            else:
                sample_font = self._preview_font(family)
                fm_r = QFontMetrics(sample_font)
                right_width = min(96, fm_r.horizontalAdvance(right_text) + 12)
                painter.setFont(sample_font)
                painter.setPen(sel_fg if selected else fg)
            r_rect = QRect(rect.right() - right_width - 6, rect.top(), right_width, rect.height())
            painter.drawText(
                r_rect,
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                right_text,
            )

        text_rect = rect.adjusted(16, 0, -(right_width + 12), 0)
        preview_font = self._preview_font(family)
        painter.setFont(preview_font)
        painter.setPen(sel_fg if selected else fg)
        fm = QFontMetrics(preview_font)
        elided = fm.elidedText(display, Qt.TextElideMode.ElideRight, max(20, text_rect.width()))
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            elided,
        )
        painter.restore()


class _PopupResizeGrip(QWidget):
    """Centered dotted resize grip at the bottom of the font dropdown."""

    def __init__(self, popup: QWidget, tokens: ThemeTokens = LIGHT) -> None:
        super().__init__(popup)
        self._popup = popup
        self._dot_color = QColor(tokens.subtext)
        self._dragging = False
        self._start_global = QPoint()
        self._start_size = QSize()
        self.setFixedHeight(12)
        self.setCursor(Qt.CursorShape.SizeVerCursor)

    def set_tokens(self, tokens: ThemeTokens) -> None:
        self._dot_color = QColor(tokens.subtext)
        self.update()

    def paintEvent(self, _event: Any) -> None:  # noqa: N802
        p = QPainter(self)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._dot_color)
        cx = self.width() // 2
        cy = self.height() // 2
        for dx in (-9, -3, 3, 9):
            p.drawRect(cx + dx, cy - 1, 2, 2)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._start_global = event.globalPosition().toPoint()
            self._start_size = self._popup.size()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._dragging:
            delta = event.globalPosition().toPoint() - self._start_global
            new_w = max(250, min(520, self._start_size.width() + delta.x()))
            new_h = max(220, min(720, self._start_size.height() + delta.y()))
            self._popup.resize(new_w, new_h)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._dragging:
            self._dragging = False
            event.accept()
            return
        super().mouseReleaseEvent(event)


class WysiwygFontComboBox(QComboBox):
    """Editable QComboBox with Theme Fonts + All Fonts WYSIWYG preview and resize grip."""

    def __init__(
        self,
        tokens: ThemeTokens = LIGHT,
        translator: Callable[[str], str] | None = None,
        parent: QWidget | None = None,
        *,
        heading_font: str = "Carlito",
        body_font: str = "Carlito",
    ) -> None:
        super().__init__(parent)
        self._tokens = tokens
        self._t = translator or (lambda k: k)
        self._heading_font = heading_font
        self._body_font = body_font
        self._popup_size = QSize(304, 540)
        self._touch_mode: bool = False
        self._touch_press_pos: QPoint | None = None

        self._model = QStandardItemModel(self)
        self.setModel(self._model)

        self._list_view = QListView(self)
        self._list_view.setMouseTracking(True)
        self._list_view.setUniformItemSizes(False)
        self._list_view.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._list_view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list_view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self._delegate = _WysiwygFontDelegate(tokens, self._list_view)
        self._list_view.setItemDelegate(self._delegate)
        self.setView(self._list_view)

        self.setEditable(True)
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.setMaxVisibleItems(18)

        self._grip: _PopupResizeGrip | None = None
        self._install_popup_grip()

        line = self.lineEdit()
        if line is not None:
            line.textEdited.connect(self._on_filter_typed)

        self.populate_fonts()
        self.apply_theme(tokens)

    def _install_popup_grip(self) -> None:
        popup = self._list_view.parentWidget()
        if popup is None:
            return
        layout = popup.layout()
        if layout is None:
            layout = QVBoxLayout(popup)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)
        self._grip = _PopupResizeGrip(popup, self._tokens)
        layout.addWidget(self._grip)
        popup.installEventFilter(self)

    def _toggle_popup_deferred(self) -> None:
        popup = self._list_view.parentWidget()
        if popup is not None and popup.isVisible():
            self.hidePopup()
        else:
            QTimer.singleShot(0, self.showPopup)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._touch_mode and event.button() == Qt.MouseButton.LeftButton:
            self._touch_press_pos = event.globalPosition().toPoint()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._touch_mode and event.button() == Qt.MouseButton.LeftButton:
            start = self._touch_press_pos
            self._touch_press_pos = None
            if start is None or (event.globalPosition().toPoint() - start).manhattanLength() < 24:
                self._toggle_popup_deferred()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def eventFilter(self, obj: Any, event: QEvent) -> bool:  # noqa: N802
        if obj is self._list_view.parentWidget() and event.type() == QEvent.Type.Resize:
            self._popup_size = obj.size()
        elif self._touch_mode and obj is self.lineEdit():
            et = event.type()
            if et == QEvent.Type.MouseButtonPress and isinstance(event, QMouseEvent):
                self._touch_press_pos = event.globalPosition().toPoint()
                return True
            if et == QEvent.Type.MouseButtonRelease and isinstance(event, QMouseEvent):
                start = self._touch_press_pos
                self._touch_press_pos = None
                if start is None or (event.globalPosition().toPoint() - start).manhattanLength() < 24:
                    self._toggle_popup_deferred()
                return True
        return super().eventFilter(obj, event)

    def _label(self, key: str, fallback: str) -> str:
        val = self._t(key)
        return fallback if (not val or val == key) else val

    def populate_fonts(
        self,
        *,
        heading_font: str | None = None,
        body_font: str | None = None,
    ) -> None:
        cur_text = self.currentText()
        if heading_font:
            self._heading_font = heading_font
        if body_font:
            self._body_font = body_font

        presets = ["Carlito", "Calibri", "Liberation Sans", "Segoe UI", "Arial", "Consolas", "Times New Roman", "Georgia"]
        try:
            sys_families = [f for f in QFontDatabase.families() if f and not f.startswith("@")]
        except Exception:
            sys_families = []
        merged: dict[str, str] = {}
        for fam in [*presets, *sys_families]:
            k = fam.strip()
            if k and k.lower() not in merged:
                merged[k.lower()] = k
        all_sorted = sorted(merged.values(), key=str.casefold)

        self.blockSignals(True)
        self._model.clear()
        hdr_theme = self._t("font_theme_fonts")
        hdr_all = self._t("font_all_fonts")
        bdg_head = self._t("font_headings_badge")
        bdg_body = self._t("font_body_badge")
        self._append_header(hdr_theme if hdr_theme and hdr_theme != "font_theme_fonts" else "Theme Fonts")
        self._append_font_item(
            self._heading_font,
            self._heading_font,
            badge=bdg_head if bdg_head and bdg_head != "font_headings_badge" else "(Headings)",
        )
        self._append_font_item(
            self._body_font,
            self._body_font,
            badge=bdg_body if bdg_body and bdg_body != "font_body_badge" else "(Body)",
        )
        self._append_separator()
        self._append_header(hdr_all if hdr_all and hdr_all != "font_all_fonts" else "All Fonts")

        for fam in all_sorted:
            self._append_font_item(fam, fam, badge="")

        target = cur_text or self._body_font
        idx = self.find_font_index(target)
        if idx >= 0:
            self.setCurrentIndex(idx)
        elif self.lineEdit() is not None:
            self.lineEdit().setText(target)
        self.blockSignals(False)

    def _append_header(self, title: str) -> None:
        item = QStandardItem(title)
        item.setFlags(Qt.ItemFlag.ItemIsEnabled)
        item.setSelectable(False)
        item.setData("header", ROLE_KIND)
        self._model.appendRow(item)

    def _append_separator(self) -> None:
        item = QStandardItem("")
        item.setFlags(Qt.ItemFlag.NoItemFlags)
        item.setSelectable(False)
        item.setData("separator", ROLE_KIND)
        self._model.appendRow(item)

    def _append_font_item(self, value: str, label: str, *, badge: str = "") -> None:
        item = QStandardItem(label)
        item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        item.setData(value, Qt.ItemDataRole.UserRole)
        item.setData("font", ROLE_KIND)
        item.setData(value, ROLE_FAMILY)
        item.setData(badge, ROLE_BADGE)
        if not badge:
            item.setData(script_sample_for_family(value), ROLE_SCRIPT)
        self._model.appendRow(item)

    def find_font_index(self, family: str) -> int:
        wanted = (family or "").strip().lower()
        if not wanted:
            return -1
        for row in range(self._model.rowCount()):
            item = self._model.item(row)
            if item is None or item.data(ROLE_KIND) != "font":
                continue
            if str(item.data(ROLE_FAMILY) or "").strip().lower() == wanted:
                return row
        return -1

    def _on_filter_typed(self, text: str) -> None:
        query = text.strip().lower()
        for row in range(self._model.rowCount()):
            item = self._model.item(row)
            if item is None:
                continue
            kind = item.data(ROLE_KIND)
            if not query:
                self._list_view.setRowHidden(row, False)
            elif kind in ("header", "separator"):
                self._list_view.setRowHidden(row, True)
            else:
                val = str(item.data(ROLE_FAMILY) or "").lower()
                self._list_view.setRowHidden(row, query not in val)

    def set_touch_mode(self, touch: bool) -> None:
        """On touch/mobile screens open the font list directly on tap instead of keyboard."""
        self._touch_mode = bool(touch)
        self._delegate._touch_mode = self._touch_mode
        le = self.lineEdit()
        if le is not None:
            le.setReadOnly(self._touch_mode)
            le.removeEventFilter(self)
            if self._touch_mode:
                le.installEventFilter(self)

    def showPopup(self) -> None:  # noqa: N802
        for row in range(self._model.rowCount()):
            self._list_view.setRowHidden(row, False)
        win = self.window()
        win_w = win.width() if win is not None and win.width() > 0 else 1280
        win_h = win.height() if win is not None and win.height() > 0 else 800
        mobile = win_w < 640 or self._touch_mode
        self._delegate._touch_mode = mobile
        super().showPopup()
        popup = self._list_view.parentWidget()
        if popup is not None:
            if mobile:
                w = max(240, min(330, win_w - 20))
                h = max(260, min(480, int(win_h * 0.56)))
            else:
                w = max(self.width(), self._popup_size.width(), 304)
                h = max(360, min(600, self._popup_size.height(), int(win_h * 0.74)))
            popup.resize(w, h)
            if win is not None and mobile:
                win_left = win.mapToGlobal(QPoint(10, 0)).x()
                win_right = win.mapToGlobal(QPoint(win_w - 10, 0)).x()
                px = popup.x()
                if px + w > win_right:
                    px = max(win_left, win_right - w)
                popup.move(px, popup.y())
            idx = self.currentIndex()
            if idx <= 10:
                self._list_view.scrollToTop()
            elif idx >= 0:
                self._list_view.scrollTo(
                    self._model.index(idx, 0),
                    QAbstractItemView.ScrollHint.PositionAtCenter,
                )

    def apply_theme(self, tokens: ThemeTokens) -> None:
        self._tokens = tokens
        self._delegate.set_tokens(tokens)
        if self._grip is not None:
            self._grip.set_tokens(tokens)
        popup = self._list_view.parentWidget()
        if isinstance(popup, QFrame):
            popup.setStyleSheet(
                f"QFrame {{ background: {tokens.base}; border: 1px solid {tokens.border}; border-radius: {tokens.border_radius}px; }}"
            )
        self._list_view.setStyleSheet(
            f"""
            QListView {{
                background: {tokens.base};
                color: {tokens.text};
                border: none;
                outline: none;
            }}
            QScrollBar:vertical {{
                background: {tokens.header_bg};
                width: 14px;
                margin: 0px;
                border-left: 1px solid {tokens.border};
            }}
            QScrollBar::handle:vertical {{
                background: {tokens.border_strong};
                min-height: 28px;
                border-radius: 3px;
                margin: 2px 3px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {tokens.text};
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                background: {tokens.header_bg};
                height: 12px;
                subcontrol-origin: margin;
            }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
                background: transparent;
            }}
            """
        )
        self._list_view.viewport().update()
