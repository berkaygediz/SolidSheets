"""Embedded in-app Backstage Print page with full desktop layout feature & layout parity."""

from __future__ import annotations

import os
from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPixmap
from PySide6.QtWidgets import (
    QBoxLayout,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from solidsheets.core.document import Document
from solidsheets.io.pdf_export import render_sheet_pages_to_images
from solidsheets.ui.theme import LIGHT, ThemeTokens
from solidsheets.ui.touch_scroll import install_touch_scroll


def _parse_page_range(spec: str, total: int) -> list[int]:
    """Parse 1-based page numbers/ranges like '1, 3-5' into sorted valid indices."""
    text = spec.strip()
    if not text or total <= 0:
        return list(range(1, total + 1))
    picked: set[int] = set()
    for part in text.split(","):
        tok = part.strip()
        if not tok:
            continue
        if "-" in tok:
            bounds = tok.split("-", 1)
            try:
                lo, hi = int(bounds[0].strip()), int(bounds[1].strip())
            except ValueError:
                continue
            if lo > hi:
                lo, hi = hi, lo
            for p in range(max(1, lo), min(total, hi) + 1):
                picked.add(p)
        else:
            try:
                p = int(tok)
            except ValueError:
                continue
            if 1 <= p <= total:
                picked.add(p)
    return sorted(picked) if picked else list(range(1, total + 1))


def _list_system_printers() -> list[str]:
    """Lazily query system printers without crashing on headless/Android platforms."""
    try:
        from PySide6.QtPrintSupport import QPrinterInfo

        names = [p.printerName() for p in QPrinterInfo.availablePrinters() if p.printerName()]
        default = QPrinterInfo.defaultPrinterName()
        if default and default in names:
            names.remove(default)
            names.insert(0, default)
        return names
    except Exception:
        return []


class BackstagePrintPage(QWidget):
    """In-app paginated Print page aligned 1:1 with  Backstage Print."""

    printRequested = Signal(dict)
    savePdfRequested = Signal(dict)

    def __init__(
        self,
        translator: Callable[[str], str],
        tokens: ThemeTokens = LIGHT,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("BackstagePrintRoot")
        self._t = translator
        self._tokens = tokens
        self._compact = False
        self._document: Document | None = None
        self._all_images: list[QImage] = []
        self._pages_images: list[tuple[int, QImage]] = []
        self._printers_loaded = False
        self._zoom_pct = 100
        self._resize_timer = QTimer(self)
        self._resize_timer.setSingleShot(True)
        self._resize_timer.setInterval(60)
        self._resize_timer.timeout.connect(self._rebuild_page_widgets)

        self._split = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self._split.setContentsMargins(24, 20, 24, 20)
        self._split.setSpacing(18)

        # Left flat controls panel (matching the reference layout), vertically
        # scrollable so advanced settings keep their touch-friendly height on
        # short and compact viewports instead of being squeezed by the split.
        self._ctrl_scroll = QScrollArea(self)
        self._ctrl_scroll.setObjectName("PrintControlsScroll")
        self._ctrl_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._ctrl_scroll.setWidgetResizable(True)
        self._ctrl_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._ctrl_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._ctrl_scroll.setMinimumHeight(180)
        self._ctrl_scroll.setMaximumWidth(376)
        self._ctrl_scroll.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        self._ctrl_scroll.setStyleSheet(
            "QScrollArea#PrintControlsScroll { background: transparent; border: none; }"
            "QScrollArea#PrintControlsScroll > QWidget > QWidget { background: transparent; }"
        )
        install_touch_scroll(self._ctrl_scroll, horizontal=False, vertical=True)

        self._ctrl_host = QWidget(self._ctrl_scroll)
        self._ctrl_host.setObjectName("PrintControlsHost")
        self._ctrl_host.setMaximumWidth(360)
        self._ctrl_host.setMinimumWidth(0)
        cl = QVBoxLayout(self._ctrl_host)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(10)

        self._title_lbl = QLabel(self._t("print_action").replace("&", "").rstrip("."), self._ctrl_host)
        tf = QFont(self.font())
        tf.setPixelSize(22)
        tf.setWeight(QFont.Weight.Bold)
        self._title_lbl.setFont(tf)
        cl.addWidget(self._title_lbl)

        self._form = QFormLayout()
        self._form.setContentsMargins(0, 2, 0, 0)
        self._form.setHorizontalSpacing(12)
        self._form.setVerticalSpacing(8)
        self._form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)

        # Printer selector + Refresh row
        printer_wrap = QWidget(self._ctrl_host)
        pw_lay = QVBoxLayout(printer_wrap)
        pw_lay.setContentsMargins(0, 0, 0, 0)
        pw_lay.setSpacing(4)
        self._printer_combo = QComboBox(printer_wrap)
        self._printer_combo.setMinimumHeight(34)
        self._printer_combo.addItem(self._t("print_save_pdf"), "pdf")
        pw_lay.addWidget(self._printer_combo)
        self._refresh_printers_btn = QPushButton(self._t("recover_refresh"), printer_wrap)
        self._refresh_printers_btn.setMinimumHeight(32)
        self._refresh_printers_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._refresh_printers_btn.clicked.connect(self.refresh_printers)
        pw_lay.addWidget(self._refresh_printers_btn)
        self._printer_lbl = QLabel(self._t("print_printer"), self._ctrl_host)
        self._form.addRow(self._printer_lbl, printer_wrap)

        # Pages selection mode
        self._pages_lbl = QLabel(self._t("print_pages"), self._ctrl_host)
        self._pages_combo = QComboBox(self._ctrl_host)
        self._pages_combo.setMinimumHeight(34)
        self._pages_combo.addItem(self._t("print_pages_all"), "all")
        self._pages_combo.addItem(self._t("print_pages_current"), "current")
        self._pages_combo.addItem(self._t("print_pages_range"), "range")
        self._pages_combo.currentIndexChanged.connect(self._on_pages_mode_changed)
        self._form.addRow(self._pages_lbl, self._pages_combo)

        # Copies + Collate
        copies_wrap = QWidget(self._ctrl_host)
        cp_lay = QHBoxLayout(copies_wrap)
        cp_lay.setContentsMargins(0, 0, 0, 0)
        cp_lay.setSpacing(8)
        self._copies_spin = QSpinBox(copies_wrap)
        self._copies_spin.setMinimumHeight(34)
        self._copies_spin.setRange(1, 99)
        self._copies_spin.setValue(1)
        self._collate_chk = QCheckBox(self._t("print_collate"), copies_wrap)
        self._collate_chk.setMinimumHeight(28)
        self._collate_chk.setChecked(True)
        cp_lay.addWidget(self._copies_spin, 1)
        cp_lay.addWidget(self._collate_chk, 0)
        self._copies_lbl = QLabel(self._t("print_copies"), self._ctrl_host)
        self._form.addRow(self._copies_lbl, copies_wrap)
        cl.addLayout(self._form)

        # Collapsible advanced print settings on compact/mobile viewports
        self._more_btn = QPushButton(self._t("print_more_settings"), self._ctrl_host)
        self._more_btn.setCheckable(True)
        self._more_btn.setMinimumHeight(32)
        self._more_btn.setChecked(True)
        self._more_btn.setVisible(False)
        self._more_btn.toggled.connect(lambda on: self._extra_box.setVisible(on))
        cl.addWidget(self._more_btn)

        self._extra_box = QWidget(self._ctrl_host)
        adv_form = QFormLayout(self._extra_box)
        self._adv_form = adv_form
        adv_form.setContentsMargins(0, 2, 0, 0)
        adv_form.setHorizontalSpacing(12)
        adv_form.setVerticalSpacing(8)
        adv_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)

        self._range_lbl = QLabel(self._t("print_range"), self._extra_box)
        self._range_edit = QLineEdit(self._extra_box)
        self._range_edit.setMinimumHeight(34)
        self._range_edit.setPlaceholderText("1, 3-5")
        self._range_edit.setEnabled(False)
        self._range_edit.textChanged.connect(lambda _t: self._apply_page_filter())
        adv_form.addRow(self._range_lbl, self._range_edit)

        self._orient_lbl = QLabel(self._t("print_orientation"), self._extra_box)
        self._orient_combo = QComboBox(self._extra_box)
        self._orient_combo.setMinimumHeight(34)
        self._orient_combo.addItem(self._t("print_landscape"), "landscape")
        self._orient_combo.addItem(self._t("print_portrait"), "portrait")
        self._orient_combo.currentIndexChanged.connect(lambda _i: self.refresh_preview())
        adv_form.addRow(self._orient_lbl, self._orient_combo)

        self._paper_lbl = QLabel(self._t("print_paper_size"), self._extra_box)
        self._paper_combo = QComboBox(self._extra_box)
        self._paper_combo.setMinimumHeight(34)
        self._paper_combo.addItem("A4", "A4")
        self._paper_combo.addItem("Letter", "Letter")
        self._paper_combo.currentIndexChanged.connect(lambda _i: self.refresh_preview())
        adv_form.addRow(self._paper_lbl, self._paper_combo)

        self._scale_lbl = QLabel(self._t("print_scale"), self._extra_box)
        self._scale_combo = QComboBox(self._extra_box)
        self._scale_combo.setMinimumHeight(34)
        self._scale_combo.addItem(self._t("print_scale_fit_cols"), "fit_cols")
        self._scale_combo.addItem(self._t("print_scale_actual"), "actual")
        self._scale_combo.addItem(self._t("print_scale_fit_page"), "fit_page")
        self._scale_combo.currentIndexChanged.connect(lambda _i: self.refresh_preview())
        adv_form.addRow(self._scale_lbl, self._scale_combo)

        # Zoom row: - | [100%] | + | Fit
        zoom_wrap = QWidget(self._extra_box)
        zoom_row = QHBoxLayout(zoom_wrap)
        zoom_row.setContentsMargins(0, 0, 0, 0)
        zoom_row.setSpacing(4)
        b_out = QPushButton("\u2212", zoom_wrap)
        b_out.setFixedSize(34, 34)
        b_out.clicked.connect(lambda: self._set_zoom(self._zoom_pct - 20))
        self._zoom_spin = QSpinBox(zoom_wrap)
        self._zoom_spin.setMinimumHeight(34)
        self._zoom_spin.setRange(40, 160)
        self._zoom_spin.setSingleStep(10)
        self._zoom_spin.setSuffix("%")
        self._zoom_spin.setValue(100)
        self._zoom_spin.valueChanged.connect(self._on_zoom_spin)
        b_in = QPushButton("+", zoom_wrap)
        b_in.setFixedSize(34, 34)
        b_in.clicked.connect(lambda: self._set_zoom(self._zoom_pct + 20))
        self._fit_btn = QPushButton(self._t("print_fit"), zoom_wrap)
        self._fit_btn.setMinimumHeight(34)
        self._fit_btn.clicked.connect(lambda: self._set_zoom(100))
        zoom_row.addWidget(b_out)
        zoom_row.addWidget(self._zoom_spin, 1)
        zoom_row.addWidget(b_in)
        zoom_row.addWidget(self._fit_btn)
        self._zoom_lbl = QLabel(self._t("zoom_slider_name"), self._extra_box)
        adv_form.addRow(self._zoom_lbl, zoom_wrap)

        # Compact options checkboxes row (Gridlines, Headers, Grayscale)
        opts_wrap = QWidget(self._extra_box)
        opts_lay = QVBoxLayout(opts_wrap)
        opts_lay.setContentsMargins(0, 2, 0, 0)
        opts_lay.setSpacing(4)
        row_a = QHBoxLayout()
        row_a.setSpacing(12)
        self._grid_chk = QCheckBox(self._t("print_gridlines"), opts_wrap)
        self._grid_chk.setMinimumHeight(28)
        self._grid_chk.setChecked(True)
        self._grid_chk.toggled.connect(lambda _c: self.refresh_preview())
        self._gray_chk = QCheckBox(self._t("print_grayscale"), opts_wrap)
        self._gray_chk.setMinimumHeight(28)
        self._gray_chk.toggled.connect(lambda _c: self._rebuild_page_widgets())
        row_a.addWidget(self._grid_chk)
        row_a.addWidget(self._gray_chk)
        row_a.addStretch(1)
        self._hdr_chk = QCheckBox(self._t("print_headers"), opts_wrap)
        self._hdr_chk.setMinimumHeight(28)
        self._hdr_chk.setChecked(True)
        self._hdr_chk.toggled.connect(lambda _c: self.refresh_preview())
        opts_lay.addLayout(row_a)
        opts_lay.addWidget(self._hdr_chk)
        adv_form.addRow(opts_wrap)
        cl.addWidget(self._extra_box)

        self._summary_lbl = QLabel("", self._ctrl_host)
        self._summary_lbl.setObjectName("SettingsRowHint")
        cl.addWidget(self._summary_lbl)

        self.print_btn = QPushButton(self._t("print_action"), self._ctrl_host)
        self.print_btn.setObjectName("StartPrimaryBtn")
        self.print_btn.setMinimumHeight(36)
        self.print_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.print_btn.clicked.connect(lambda: self.printRequested.emit(self.current_options()))
        cl.addWidget(self.print_btn)

        self.pdf_btn = QPushButton(self._t("print_save_pdf"), self._ctrl_host)
        self.pdf_btn.setMinimumHeight(34)
        self.pdf_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pdf_btn.clicked.connect(lambda: self.savePdfRequested.emit(self.current_options()))
        cl.addWidget(self.pdf_btn)

        self.refresh_btn = QPushButton(self._t("print_refresh_preview"), self._ctrl_host)
        self.refresh_btn.setMinimumHeight(32)
        self.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_btn.clicked.connect(self.refresh_preview)
        cl.addWidget(self.refresh_btn)
        cl.addStretch(1)
        self._ctrl_scroll.setWidget(self._ctrl_host)

        # Full-height sheet preview pane (right on desktop, top on mobile, zero overshoot)
        self._preview_scroll = QScrollArea(self)
        self._preview_scroll.setObjectName("PrintPreviewScroll")
        self._preview_scroll.setWidgetResizable(True)
        self._preview_scroll.setMinimumHeight(280)
        self._preview_scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._preview_host = QWidget(self._preview_scroll)
        self._preview_host.setObjectName("PrintPreviewHost")
        self._preview_lay = QVBoxLayout(self._preview_host)
        self._preview_lay.setContentsMargins(18, 14, 18, 18)
        self._preview_lay.setSpacing(16)
        self._preview_lay.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self._preview_scroll.setWidget(self._preview_host)
        install_touch_scroll(self._preview_scroll, horizontal=True, vertical=True)

        for combo in (
            self._printer_combo,
            self._pages_combo,
            self._orient_combo,
            self._paper_combo,
            self._scale_combo,
        ):
            if (view := combo.view()) is not None:
                install_touch_scroll(view, horizontal=False, vertical=True)

        self._split.addWidget(self._ctrl_scroll, 0)
        self._split.addWidget(self._preview_scroll, 1)

    def refresh_printers(self) -> None:
        self._printers_loaded = True
        cur = self._printer_combo.currentData()
        self._printer_combo.blockSignals(True)
        self._printer_combo.clear()
        for name in _list_system_printers():
            self._printer_combo.addItem(name, name)
        self._printer_combo.addItem(self._t("print_save_pdf"), "pdf")
        idx = self._printer_combo.findData(cur)
        self._printer_combo.setCurrentIndex(max(0, idx))
        self._printer_combo.blockSignals(False)

    def current_options(self) -> dict[str, object]:
        return {
            "printer": str(self._printer_combo.currentData() or "pdf"),
            "pages_mode": str(self._pages_combo.currentData() or "all"),
            "page_range": self._range_edit.text().strip(),
            "copies": self._copies_spin.value(),
            "collate": self._collate_chk.isChecked(),
            "orientation": str(self._orient_combo.currentData() or "landscape"),
            "paper_size": str(self._paper_combo.currentData() or "A4"),
            "scale": str(self._scale_combo.currentData() or "fit_cols"),
            "show_gridlines": self._grid_chk.isChecked(),
            "show_headers": self._hdr_chk.isChecked(),
            "grayscale": self._gray_chk.isChecked(),
        }

    def set_document(self, doc: Document | None) -> None:
        self._document = doc
        if not self._printers_loaded:
            self.refresh_printers()
        self.refresh_preview()

    @property
    def page_count(self) -> int:
        return len(self._pages_images)

    def _on_pages_mode_changed(self) -> None:
        mode = str(self._pages_combo.currentData() or "all")
        self._range_edit.setEnabled(mode == "range")
        self._apply_page_filter()

    def _on_zoom_spin(self, val: int) -> None:
        self._zoom_pct = val
        self._rebuild_page_widgets()

    def _set_zoom(self, pct: int) -> None:
        clamped = max(40, min(160, pct))
        self._zoom_pct = clamped
        self._zoom_spin.blockSignals(True)
        self._zoom_spin.setValue(clamped)
        self._zoom_spin.blockSignals(False)
        self._rebuild_page_widgets()

    def _apply_page_filter(self) -> None:
        total = len(self._all_images)
        if not total:
            self._pages_images = []
            self._summary_lbl.setText("")
            self._rebuild_page_widgets()
            return
        mode = str(self._pages_combo.currentData() or "all")
        if mode == "current":
            indices = [1]
        elif mode == "range":
            indices = _parse_page_range(self._range_edit.text(), total)
        else:
            indices = list(range(1, total + 1))
        self._pages_images = [(i, self._all_images[i - 1]) for i in indices]
        self._summary_lbl.setText(
            self._t("print_page_count").format(count=len(self._pages_images))
        )
        self._rebuild_page_widgets()

    def refresh_preview(self) -> None:
        if self._document is None:
            self._all_images = []
            self._pages_images = []
            self._summary_lbl.setText("")
            self._rebuild_page_widgets()
            return
        opts = self.current_options()
        title = os.path.basename(self._document.path) if self._document.path else self._t("new")
        self._all_images = render_sheet_pages_to_images(
            self._document.active_sheet,
            orientation=str(opts["orientation"]),
            paper_size=str(opts["paper_size"]),
            show_gridlines=bool(opts["show_gridlines"]),
            show_headers=bool(opts["show_headers"]),
            title=title,
            dpi=144,
        )
        self._apply_page_filter()

    def _clear_preview_widgets(self) -> None:
        # Hide and deleteLater WITHOUT setParent(None) so widgets never flash as top-level windows.
        while self._preview_lay.count():
            item = self._preview_lay.takeAt(0)
            if (w := item.widget()) is not None:
                w.hide()
                w.deleteLater()

    def _rebuild_page_widgets(self) -> None:
        self._clear_preview_widgets()
        total = len(self._all_images)
        if not self._pages_images:
            return
        vp_w = self._preview_scroll.viewport().width()
        self_w = self.width()
        if self._compact:
            eff_w = min(vp_w, self_w) if (vp_w > 120 and self_w > 120) else (self_w if self_w > 120 else 340)
            avail_w = max(220, eff_w - 32)
        else:
            avail_w = max(560, vp_w - 48) if vp_w > 120 else 720
        gray = self._gray_chk.isChecked()
        for page_num, img in self._pages_images:
            src = img.convertToFormat(QImage.Format.Format_Grayscale8) if gray else img
            fit_w = (
                max(220, int(avail_w * 0.96))
                if self._compact
                else min(avail_w, max(480, int(avail_w * 0.94)))
            )
            target_w = max(200, round(fit_w * (self._zoom_pct / 100.0)))
            pix = QPixmap.fromImage(src).scaledToWidth(
                target_w, Qt.TransformationMode.SmoothTransformation
            )
            wrap = QWidget(self._preview_host)
            wl = QVBoxLayout(wrap)
            wl.setContentsMargins(0, 0, 0, 0)
            wl.setSpacing(6)
            cap = QLabel(f"Page {page_num}" if total == 1 else f"Page {page_num} / {total}", wrap)
            cap.setObjectName("SettingsRowHint")
            wl.addWidget(cap, 0, Qt.AlignmentFlag.AlignLeft)
            img_lbl = QLabel(wrap)
            img_lbl.setPixmap(pix)
            img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            img_lbl.setStyleSheet(
                f"border: 1px solid {self._tokens.border}; background-color: {QColor(255, 255, 255).name()};"
            )
            wl.addWidget(img_lbl)
            self._preview_lay.addWidget(wrap, 0, Qt.AlignmentFlag.AlignHCenter)
        self._preview_lay.addStretch(1)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._pages_images:
            QTimer.singleShot(0, self._rebuild_page_widgets)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self._pages_images:
            self._rebuild_page_widgets()

    def set_compact(self, compact: bool) -> None:
        if self._compact == compact:
            return
        self._compact = compact
        if compact:
            self._split.setDirection(QBoxLayout.Direction.BottomToTop)
            self._split.setContentsMargins(12, 12, 12, 12)
            self._ctrl_scroll.setMaximumWidth(16777215)
            self._ctrl_host.setMaximumWidth(16777215)
            wrap_policy = QFormLayout.RowWrapPolicy.WrapAllRows
            self._form.setRowWrapPolicy(wrap_policy)
            self._adv_form.setRowWrapPolicy(wrap_policy)
            self._more_btn.setVisible(True)
            self._more_btn.setChecked(False)
            self._extra_box.setVisible(False)
        else:
            self._split.setDirection(QBoxLayout.Direction.LeftToRight)
            self._split.setContentsMargins(24, 20, 24, 20)
            self._ctrl_scroll.setMaximumWidth(376)
            self._ctrl_host.setMaximumWidth(360)
            no_wrap = QFormLayout.RowWrapPolicy.DontWrapRows
            self._form.setRowWrapPolicy(no_wrap)
            self._adv_form.setRowWrapPolicy(no_wrap)
            self._more_btn.setVisible(False)
            self._extra_box.setVisible(True)
        if self._pages_images:
            self._rebuild_page_widgets()

    def set_tokens(self, tokens: ThemeTokens) -> None:
        self._tokens = tokens
        if self._pages_images:
            self._rebuild_page_widgets()

    def retranslate(self, translator: Callable[[str], str]) -> None:
        self._t = translator
        self._title_lbl.setText(translator("print_action").replace("&", "").rstrip("."))
        self._printer_lbl.setText(translator("print_printer"))
        self._refresh_printers_btn.setText(translator("recover_refresh"))
        self._pages_lbl.setText(translator("print_pages"))
        cur_p = self._pages_combo.currentData()
        self._pages_combo.blockSignals(True)
        self._pages_combo.clear()
        self._pages_combo.addItem(translator("print_pages_all"), "all")
        self._pages_combo.addItem(translator("print_pages_current"), "current")
        self._pages_combo.addItem(translator("print_pages_range"), "range")
        self._pages_combo.setCurrentIndex(max(0, self._pages_combo.findData(cur_p)))
        self._pages_combo.blockSignals(False)
        self._copies_lbl.setText(translator("print_copies"))
        self._collate_chk.setText(translator("print_collate"))
        self._range_lbl.setText(translator("print_range"))
        self._orient_lbl.setText(translator("print_orientation"))
        cur_o = self._orient_combo.currentData()
        self._orient_combo.blockSignals(True)
        self._orient_combo.clear()
        self._orient_combo.addItem(translator("print_landscape"), "landscape")
        self._orient_combo.addItem(translator("print_portrait"), "portrait")
        self._orient_combo.setCurrentIndex(max(0, self._orient_combo.findData(cur_o)))
        self._orient_combo.blockSignals(False)
        self._paper_lbl.setText(translator("print_paper_size"))
        self._scale_lbl.setText(translator("print_scale"))
        cur_s = self._scale_combo.currentData()
        self._scale_combo.blockSignals(True)
        self._scale_combo.clear()
        self._scale_combo.addItem(translator("print_scale_fit_cols"), "fit_cols")
        self._scale_combo.addItem(translator("print_scale_actual"), "actual")
        self._scale_combo.addItem(translator("print_scale_fit_page"), "fit_page")
        self._scale_combo.setCurrentIndex(max(0, self._scale_combo.findData(cur_s)))
        self._scale_combo.blockSignals(False)
        self._zoom_lbl.setText(translator("zoom_slider_name"))
        self._more_btn.setText(translator("print_more_settings"))
        self._grid_chk.setText(translator("print_gridlines"))
        self._hdr_chk.setText(translator("print_headers"))
        self._gray_chk.setText(translator("print_grayscale"))
        self._fit_btn.setText(translator("print_fit"))
        self.print_btn.setText(translator("print_action"))
        self.pdf_btn.setText(translator("print_save_pdf"))
        self.refresh_btn.setText(translator("print_refresh_preview"))
        if self._document is not None:
            self._summary_lbl.setText(
                translator("print_page_count").format(count=len(self._pages_images))
            )
