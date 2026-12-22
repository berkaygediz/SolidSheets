"""In-app Backstage Recover Workbooks page and local auto-recovery store (layout-consistent)."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, QStandardPaths, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QBoxLayout,
    QFrame,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from solidsheets.core.document import Document
from solidsheets.io.ssfs_io import read_ssfs, write_ssfs
from solidsheets.ui.theme import LIGHT, ThemeTokens
from solidsheets.ui.touch_scroll import install_touch_scroll


@dataclass(frozen=True, slots=True)
class RecoveryDraft:
    """Metadata for a locally saved auto-recovery workbook draft."""

    draft_id: str
    title: str
    source_path: str
    updated_at: float
    ssfs_path: Path
    meta_path: Path


class WorkbookRecoveryStore:
    """Lightweight local SSFS recovery store under the user AppData directory."""

    def __init__(self, directory: Path | None = None) -> None:
        if directory is None:
            base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
            directory = Path(base or os.path.expanduser("~")) / "recovery"
        self.directory = directory

    def save_draft(self, draft_id: str, doc: Document, title: str = "") -> RecoveryDraft | None:
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            safe = "".join(ch for ch in draft_id if ch.isalnum() or ch in ("-", "_")) or "draft"
            ssfs_path = self.directory / f"{safe}.ssfs"
            meta_path = self.directory / f"{safe}.json"
            write_ssfs(str(ssfs_path), doc)
            now = time.time()
            label = title or (os.path.basename(doc.path) if doc.path else "Untitled")
            payload = {
                "draft_id": safe,
                "title": label,
                "source_path": doc.path or "",
                "updated_at": now,
            }
            meta_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            return RecoveryDraft(safe, label, doc.path or "", now, ssfs_path, meta_path)
        except OSError:
            return None

    def list_drafts(self) -> list[RecoveryDraft]:
        if not self.directory.is_dir():
            return []
        drafts: list[RecoveryDraft] = []
        for meta_path in sorted(self.directory.glob("*.json")):
            ssfs_path = meta_path.with_suffix(".ssfs")
            if not ssfs_path.is_file():
                continue
            try:
                raw = json.loads(meta_path.read_text(encoding="utf-8"))
                draft_id = str(raw.get("draft_id") or meta_path.stem)
                title = str(raw.get("title") or draft_id)
                source = str(raw.get("source_path") or "")
                updated = float(raw.get("updated_at") or ssfs_path.stat().st_mtime)
                drafts.append(RecoveryDraft(draft_id, title, source, updated, ssfs_path, meta_path))
            except (OSError, ValueError, TypeError):
                continue
        drafts.sort(key=lambda d: d.updated_at, reverse=True)
        return drafts

    def load_draft(self, draft_id: str) -> Document | None:
        ssfs_path = self.directory / f"{draft_id}.ssfs"
        if not ssfs_path.is_file():
            return None
        try:
            doc = read_ssfs(str(ssfs_path))
            doc.path = None
            doc.dirty = True
            return doc
        except Exception:
            return None

    def delete_draft(self, draft_id: str) -> None:
        for suffix in (".ssfs", ".json"):
            p = self.directory / f"{draft_id}{suffix}"
            try:
                if p.is_file():
                    p.unlink()
            except OSError:
                pass


class _DraftRowDelegate(QStyledItemDelegate):
    """Paint 2-row recovery draft rows directly in option.rect (exact desktop layout parity)."""

    def __init__(self, owner: BackstageRecoverPage) -> None:
        super().__init__(owner.list_widget)
        self._owner = owner

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        del option, index
        return QSize(0, 52)

    def paint(self, painter: QPainter, option, index) -> None:  # noqa: N802
        t = self._owner._tokens
        rect = option.rect
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if selected:
            bg = QColor(t.selection_bg)
            ink = QColor(t.selection_text)
            muted = QColor(t.selection_text)
        elif hovered:
            bg = QColor(t.button_hover)
            ink = QColor(t.text)
            muted = QColor(t.subtext)
        else:
            bg = QColor(t.base)
            ink = QColor(t.text)
            muted = QColor(t.subtext)
        painter.fillRect(rect, bg)
        painter.setPen(QPen(QColor(t.border), 1))
        painter.drawLine(rect.left(), rect.bottom(), rect.right(), rect.bottom())

        title = str(index.data(Qt.ItemDataRole.UserRole + 1) or "")
        when = str(index.data(Qt.ItemDataRole.UserRole + 2) or "")
        loc = str(index.data(Qt.ItemDataRole.UserRole + 3) or "")
        badge = str(index.data(Qt.ItemDataRole.UserRole + 4) or "SSFS").upper()

        left = rect.left() + 12
        right = rect.right() - 12

        badge_f = QFont(option.font)
        badge_f.setPixelSize(10)
        badge_f.setWeight(QFont.Weight.DemiBold)
        painter.setFont(badge_f)
        badge_w = QFontMetrics(badge_f).horizontalAdvance(badge)
        painter.setPen(muted)
        painter.drawText(
            QRectF(right - badge_w, rect.top() + 8, badge_w, 16),
            int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
            badge,
        )

        title_f = QFont(option.font)
        title_f.setPixelSize(13)
        title_f.setWeight(QFont.Weight.DemiBold if selected else QFont.Weight.Medium)
        painter.setFont(title_f)
        title_w = max(24, int(right - left - badge_w - 10))
        painter.setPen(ink)
        painter.drawText(
            QRectF(left, rect.top() + 7, title_w, 19),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            QFontMetrics(title_f).elidedText(title, Qt.TextElideMode.ElideRight, title_w),
        )

        sub_f = QFont(option.font)
        sub_f.setPixelSize(11)
        painter.setFont(sub_f)
        painter.setPen(muted)
        when_w = QFontMetrics(sub_f).horizontalAdvance(when) if when else 0
        if when:
            painter.drawText(
                QRectF(right - when_w, rect.top() + 28, when_w, 16),
                int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                when,
            )
        if loc:
            loc_w = max(24, int(right - left - (when_w + 10 if when_w else 0)))
            painter.drawText(
                QRectF(left, rect.top() + 28, loc_w, 16),
                int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                QFontMetrics(sub_f).elidedText(loc, Qt.TextElideMode.ElideMiddle, loc_w),
            )
        painter.restore()


class BackstageRecoverPage(QWidget):
    """Unified layout-consistent Recover Workbooks page mirroring Recent Workbooks 1:1."""

    restoreRequested = Signal(object)  # Document

    def __init__(
        self,
        translator: Callable[[str], str],
        tokens: ThemeTokens = LIGHT,
        store: WorkbookRecoveryStore | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("BackstageRecoverRoot")
        self._t = translator
        self._tokens = tokens
        self._compact = False
        self.store = store or WorkbookRecoveryStore()
        self._drafts: dict[str, RecoveryDraft] = {}

        self._root_lay = QVBoxLayout(self)
        self._root_lay.setContentsMargins(24, 20, 24, 20)
        self._root_lay.setSpacing(10)

        self._title_lbl = QLabel(self._t("recover_title"), self)
        tf = QFont(self.font())
        tf.setPixelSize(20)
        tf.setWeight(QFont.Weight.Bold)
        self._title_lbl.setFont(tf)
        self._root_lay.addWidget(self._title_lbl)

        self._subtitle_lbl = QLabel(self._t("recover_subtitle"), self)
        self._subtitle_lbl.setObjectName("SettingsRowHint")
        self._subtitle_lbl.setWordWrap(True)
        self._root_lay.addWidget(self._subtitle_lbl)

        self._note_lbl = QLabel(self._t("recover_note"), self)
        self._note_lbl.setWordWrap(True)
        self._root_lay.addWidget(self._note_lbl)

        # Subtle grey card mirroring Recent Workbooks / desktop layout Recover Documents
        self._card = QFrame(self)
        self._card.setObjectName("StartRecentPanel")
        c_lay = QVBoxLayout(self._card)
        c_lay.setContentsMargins(10, 10, 10, 10)
        c_lay.setSpacing(8)

        self._card_hdr = QLabel(self._t("recover_title"), self._card)
        chf = QFont(self.font())
        chf.setPixelSize(13)
        chf.setWeight(QFont.Weight.Bold)
        self._card_hdr.setFont(chf)
        c_lay.addWidget(self._card_hdr)

        self._actions_lay = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._actions_lay.setContentsMargins(0, 0, 0, 0)
        self._actions_lay.setSpacing(6)
        self.restore_btn = QPushButton(self._t("recover_restore"), self._card)
        self.restore_btn.setObjectName("StartPrimaryBtn")
        self.restore_btn.setMinimumHeight(30)
        self.restore_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.restore_btn.clicked.connect(self._restore_selected)

        self.delete_btn = QPushButton(self._t("recover_delete"), self._card)
        self.delete_btn.setObjectName("StartActionBtn")
        self.delete_btn.setMinimumHeight(30)
        self.delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_btn.clicked.connect(self._delete_selected)

        self.refresh_btn = QPushButton(self._t("recover_refresh"), self._card)
        self.refresh_btn.setObjectName("StartActionBtn")
        self.refresh_btn.setMinimumHeight(30)
        self.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_btn.clicked.connect(self.refresh)
        self._rebuild_action_order(compact=False)
        c_lay.addLayout(self._actions_lay)

        self.list_widget = QListWidget(self._card)
        self.list_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list_widget.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list_widget.setMinimumHeight(200)
        self.list_widget.setMouseTracking(True)
        self.list_widget.setItemDelegate(_DraftRowDelegate(self))
        self.list_widget.currentItemChanged.connect(lambda *_: self._sync_buttons())
        self.list_widget.itemActivated.connect(lambda *_: self._restore_selected())
        install_touch_scroll(self.list_widget, horizontal=False, vertical=True)
        c_lay.addWidget(self.list_widget, 1)

        self._status_lbl = QLabel("", self._card)
        self._status_lbl.setObjectName("SettingsRowHint")
        self._status_lbl.setWordWrap(True)
        c_lay.addWidget(self._status_lbl)

        self._root_lay.addWidget(self._card, 1)
        self.refresh()

    def _rebuild_action_order(self, *, compact: bool) -> None:
        while self._actions_lay.count():
            self._actions_lay.takeAt(0)
        if compact:
            self._actions_lay.setDirection(QBoxLayout.Direction.TopToBottom)
            self._actions_lay.addWidget(self.restore_btn)
            self._actions_lay.addWidget(self.delete_btn)
            self._actions_lay.addWidget(self.refresh_btn)
        else:
            self._actions_lay.setDirection(QBoxLayout.Direction.LeftToRight)
            self._actions_lay.addWidget(self.delete_btn)
            self._actions_lay.addWidget(self.refresh_btn)
            self._actions_lay.addStretch(1)
            self._actions_lay.addWidget(self.restore_btn)

    def refresh(self) -> None:
        self.list_widget.clear()
        self._drafts.clear()
        drafts = self.store.list_drafts()
        for draft in drafts:
            self._drafts[draft.draft_id] = draft
            date_str = datetime.fromtimestamp(draft.updated_at).strftime("%d-%m-%Y")
            loc = draft.source_path or self._t("recover_unsaved_copy")
            item = QListWidgetItem(f"{draft.title} - {date_str}")
            item.setData(Qt.ItemDataRole.UserRole, draft.draft_id)
            item.setData(Qt.ItemDataRole.UserRole + 1, draft.title)
            item.setData(Qt.ItemDataRole.UserRole + 2, date_str)
            item.setData(Qt.ItemDataRole.UserRole + 3, loc)
            item.setData(Qt.ItemDataRole.UserRole + 4, "SSFS")
            item.setToolTip(loc)
            self.list_widget.addItem(item)
        if drafts:
            self.list_widget.setCurrentRow(0)
            self._status_lbl.setText(self._t("recover_count").format(count=len(drafts)))
        else:
            self._status_lbl.setText(self._t("recover_empty"))
        self._sync_buttons()

    def _selected_draft_id(self) -> str | None:
        item = self.list_widget.currentItem()
        if item is None:
            return None
        val = item.data(Qt.ItemDataRole.UserRole)
        return val if isinstance(val, str) and val in self._drafts else None

    def _sync_buttons(self) -> None:
        has_sel = self._selected_draft_id() is not None
        self.restore_btn.setEnabled(has_sel)
        self.delete_btn.setEnabled(has_sel)

    def _restore_selected(self) -> None:
        draft_id = self._selected_draft_id()
        if not draft_id:
            return
        doc = self.store.load_draft(draft_id)
        if doc is not None:
            self.restoreRequested.emit(doc)

    def _delete_selected(self) -> None:
        draft_id = self._selected_draft_id()
        if not draft_id:
            return
        self.store.delete_draft(draft_id)
        self.refresh()

    def set_tokens(self, tokens: ThemeTokens) -> None:
        self._tokens = tokens
        self.list_widget.viewport().update()

    def set_compact(self, compact: bool) -> None:
        if self._compact == compact:
            return
        self._compact = compact
        self._rebuild_action_order(compact=compact)
        if compact:
            self._root_lay.setContentsMargins(14, 12, 14, 12)
            for b in (self.restore_btn, self.delete_btn, self.refresh_btn):
                b.setMinimumHeight(44)
                b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        else:
            self._root_lay.setContentsMargins(24, 20, 24, 20)
            for b in (self.restore_btn, self.delete_btn, self.refresh_btn):
                b.setMinimumHeight(30)
                b.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def retranslate(self, translator: Callable[[str], str]) -> None:
        self._t = translator
        self._title_lbl.setText(translator("recover_title"))
        self._card_hdr.setText(translator("recover_title"))
        self._subtitle_lbl.setText(translator("recover_subtitle"))
        self._note_lbl.setText(translator("recover_note"))
        self.restore_btn.setText(translator("recover_restore"))
        self.delete_btn.setText(translator("recover_delete"))
        self.refresh_btn.setText(translator("recover_refresh"))
        self.refresh()
