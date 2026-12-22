"""File IO orchestration: unsaved-changes guard, async workers, print preview, and PDF export."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QSettings, QThreadPool
from PySide6.QtWidgets import QFileDialog, QMessageBox, QProgressBar, QPushButton, QWidget

from solidsheets.core.document import Document
from solidsheets.io import (
    FILE_FILTERS,
    CsvOptions,
    IoTask,
    read_document,
    write_document,
)
from solidsheets.ui.dialogs import CsvImportDialog
from solidsheets.ui.theme import ThemeTokens


class IoController:
    """Handles background document IO, recent files, print preview, and PDF export."""

    def __init__(
        self,
        parent: QWidget,
        settings: QSettings,
        translator: Callable[[str], str],
        progress_bar: QProgressBar,
        cancel_btn: QPushButton,
        on_status: Callable[[str, int], None],
    ) -> None:
        self._parent = parent
        self._settings = settings
        self._t = translator
        self._progress = progress_bar
        self._cancel_btn = cancel_btn
        self._on_status = on_status
        self._chunk_size = 2000
        self._active_task: IoTask | None = None
        self._cancel_btn.clicked.connect(self.cancel_active)

    def set_chunk_size(self, chunk_size: int) -> None:
        self._chunk_size = max(250, chunk_size)

    def set_translator(self, translator: Callable[[str], str]) -> None:
        self._t = translator

    def load_recent_files(self) -> list[str]:
        val = self._settings.value("recentFiles", [])
        if isinstance(val, str):
            return [val] if val else []
        return [str(p) for p in (val or []) if p]

    def save_recent_files(self, paths: list[str]) -> None:
        self._settings.setValue("recentFiles", paths)

    def confirm_discard(self, doc: Document) -> bool:
        """Ask the user before discarding unsaved changes; return True if safe to proceed."""
        if not doc.dirty:
            return True
        reply = QMessageBox.question(
            self._parent,
            self._t("unsaved_title"),
            self._t("unsaved_message"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return reply == QMessageBox.StandardButton.Yes

    def cancel_active(self) -> None:
        if self._active_task is not None:
            self._active_task.cancel()

    def _run_task(
        self,
        task: IoTask,
        on_done: Callable[[object], None],
    ) -> None:
        self.cancel_active()
        self._active_task = task
        self._progress.setValue(0)
        self._progress.setVisible(True)
        self._cancel_btn.setVisible(True)

        def _cleanup() -> None:
            self._progress.setVisible(False)
            self._cancel_btn.setVisible(False)
            if self._active_task is task:
                self._active_task = None

        task.signals.progress.connect(lambda pct, _msg: self._progress.setValue(pct))
        task.signals.finished.connect(lambda res: (_cleanup(), on_done(res)))
        task.signals.failed.connect(
            lambda _err: (_cleanup(), QMessageBox.warning(self._parent, self._t("error"), self._t("io_failed")))
        )
        task.signals.cancelled.connect(
            lambda: (_cleanup(), self._on_status(self._t("io_cancelled"), 3000))
        )
        QThreadPool.globalInstance().start(task)

    def open_dialog(self, on_loaded: Callable[[Document], None]) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self._parent, self._t("open_title"), str(Path.home()), FILE_FILTERS
        )
        if not path:
            return
        csv_opts: CsvOptions | None = None
        if os.path.splitext(path)[1].lower() in (".csv", ".xsrc"):
            dlg = CsvImportDialog(path, self._t, parent=self._parent)
            if dlg.exec() != CsvImportDialog.DialogCode.Accepted:
                return
            csv_opts = dlg.selected_options()
        self.open_path(path, on_loaded, csv_options=csv_opts)

    def open_path(
        self,
        path: str,
        on_loaded: Callable[[Document], None],
        csv_options: CsvOptions | None = None,
    ) -> None:
        if not os.path.exists(path):
            QMessageBox.warning(self._parent, self._t("error"), self._t("file_not_found"))
            return
        chunk = self._chunk_size
        task = IoTask(
            lambda cancel_ev, prog_cb: read_document(
                path,
                csv_options=csv_options,
                cancel_event=cancel_ev,
                progress_cb=prog_cb,
                chunk_size=chunk,
            )
        )
        self._run_task(task, lambda doc: on_loaded(doc))  # type: ignore[arg-type]

    def save_document(
        self,
        doc: Document,
        save_as: bool,
        on_saved: Callable[[str], None],
    ) -> None:
        path = doc.path
        if save_as or not path:
            path, _ = QFileDialog.getSaveFileName(
                self._parent,
                self._t("save_as_title"),
                str(Path.home() / "spreadsheet.ssfs"),
                FILE_FILTERS,
            )
            if not path:
                return
        target = path
        chunk = self._chunk_size
        task = IoTask(
            lambda cancel_ev, prog_cb: write_document(
                target, doc, cancel_event=cancel_ev, progress_cb=prog_cb, chunk_size=chunk
            )
        )
        self._run_task(task, lambda _res: on_saved(target))

    def export_table(self, doc: Document, kind: str) -> None:
        ext_map = {
            "csv": ".csv",
            "xlsx": ".xlsx",
            "ssfs": ".ssfs",
            "json": ".json",
            "md": ".md",
            "markdown": ".md",
        }
        suffix = ext_map.get(kind, ".csv")
        path, _ = QFileDialog.getSaveFileName(
            self._parent,
            self._t("export_title"),
            str(Path.home() / f"spreadsheet{suffix}"),
            f"*{suffix}",
        )
        if not path:
            return
        chunk = self._chunk_size
        task = IoTask(
            lambda cancel_ev, prog_cb: write_document(
                path, doc, cancel_event=cancel_ev, progress_cb=prog_cb, chunk_size=chunk
            )
        )
        self._run_task(
            task,
            lambda _res: self._on_status(
                self._t("exported_msg").format(name=os.path.basename(path)), 4000
            ),
        )

    def export_format(self, doc: Document, fmt_id: str, tokens: ThemeTokens) -> None:
        """Dispatch a Backstage Export format selection (`xlsx`, `csv`, `ssfs`, `json`, `md`, `pdf`)."""
        if fmt_id == "pdf":
            self.export_pdf_dialog(doc, tokens)
        else:
            self.export_table(doc, fmt_id)

    def export_pdf_dialog(self, doc: Document, tokens: ThemeTokens) -> None:
        self.export_pdf_with_options(doc, tokens, {})

    def export_pdf_with_options(self, doc: Document, tokens: ThemeTokens, opts: dict[str, object]) -> None:
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import (
            QApplication,
            QDialog,
            QFrame,
            QLabel,
            QProgressBar,
            QVBoxLayout,
        )

        path, _ = QFileDialog.getSaveFileName(
            self._parent,
            self._t("export_pdf"),
            str(Path.home() / "spreadsheet.pdf"),
            "PDF (*.pdf)",
        )
        if not path:
            return
        title = os.path.basename(doc.path) if doc.path else self._t("new")
        dlg = QDialog(self._parent, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        dlg.setWindowModality(Qt.WindowModality.WindowModal)
        dlg.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        w = min(360, max(240, self._parent.width() - 32)) if self._parent is not None else 320
        dlg.setFixedWidth(w)
        outer = QVBoxLayout(dlg)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame(dlg)
        card.setObjectName("CommandPaletteCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)
        lbl = QLabel(self._t("export_pdf"), card)
        lbl.setStyleSheet("font-weight: 600; font-size: 13px;")
        stage = QLabel(os.path.basename(path), card)
        stage.setStyleSheet("font-size: 12px;")
        bar = QProgressBar(card)
        bar.setTextVisible(False)
        bar.setFixedHeight(7)
        bar.setRange(0, 0)
        lay.addWidget(lbl)
        lay.addWidget(stage)
        lay.addWidget(bar)
        outer.addWidget(card)
        if self._parent is not None and self._parent.isVisible():
            dlg.show()
            QApplication.processEvents()

        def _on_page(cur: int, total: int) -> None:
            bar.setRange(0, max(1, total))
            bar.setValue(cur)
            stage.setText(f"{os.path.basename(path)} ({cur} / {total})")
            QApplication.processEvents()

        try:
            from solidsheets.io.pdf_export import export_pdf

            export_pdf(
                path,
                doc.active_sheet,
                tokens=tokens,
                title=title,
                orientation=str(opts.get("orientation", "landscape")),
                paper_size=str(opts.get("paper_size", "A4")),
                show_gridlines=bool(opts.get("show_gridlines", True)),
                show_headers=bool(opts.get("show_headers", True)),
                progress_cb=_on_page,
            )
        except Exception:  # noqa: BLE001
            dlg.close()
            dlg.deleteLater()
            QMessageBox.warning(self._parent, self._t("error"), self._t("io_failed"))
            return
        dlg.close()
        dlg.deleteLater()
        self._on_status(self._t("exported_msg").format(name=os.path.basename(path)), 4000)

    def print_direct(self, doc: Document, tokens: ThemeTokens, opts: dict[str, object]) -> None:
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter

        from solidsheets.io.pdf_export import print_sheet_to_printer

        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        dlg = QPrintDialog(printer, self._parent)
        if dlg.exec() != QPrintDialog.DialogCode.Accepted:
            return
        title = os.path.basename(doc.path) if doc.path else self._t("new")
        print_sheet_to_printer(
            printer,
            doc.active_sheet,
            tokens=tokens,
            title=title,
            orientation=str(opts.get("orientation", "landscape")),
            paper_size=str(opts.get("paper_size", "A4")),
            show_gridlines=bool(opts.get("show_gridlines", True)),
            show_headers=bool(opts.get("show_headers", True)),
        )

    def print_preview(self, doc: Document, tokens: ThemeTokens) -> None:
        from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog

        from solidsheets.io.pdf_export import print_sheet_to_printer

        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        preview = QPrintPreviewDialog(printer, self._parent)
        title = os.path.basename(doc.path) if doc.path else self._t("new")
        preview.paintRequested.connect(
            lambda p: print_sheet_to_printer(p, doc.active_sheet, tokens=tokens, title=title)
        )
        preview.exec()
