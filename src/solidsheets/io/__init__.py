"""Document IO package: CSV, SSFS, SSFS64, XLSX, XLS, PDF export, and background workers."""

from __future__ import annotations

from solidsheets.io.csv_io import CancelledError, CsvOptions, detect_csv_options, preview_csv
from solidsheets.io.dispatch import FILE_FILTERS, read_document, write_document
from solidsheets.io.export_formats import write_json, write_markdown
from solidsheets.io.workers import IoTask

__all__ = [
    "FILE_FILTERS",
    "CancelledError",
    "CsvOptions",
    "IoTask",
    "detect_csv_options",
    "export_pdf",
    "preview_csv",
    "print_sheet_to_printer",
    "read_document",
    "write_document",
    "write_json",
    "write_markdown",
]


def __getattr__(name: str):
    if name in ("export_pdf", "print_sheet_to_printer"):
        from solidsheets.io import pdf_export

        return getattr(pdf_export, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
