"""Reproducible performance benchmark harness for SolidSheets 2026.12."""

from __future__ import annotations

import os
import platform
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def rss_mb() -> float:
    """Return current process working set / RSS in MiB (no psutil)."""
    if platform.system() == "Windows":
        import ctypes
        from ctypes import wintypes

        class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
            wintypes.DWORD,
        ]
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        pmc = PROCESS_MEMORY_COUNTERS()
        pmc.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
        handle = kernel32.GetCurrentProcess()
        if psapi.GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb):
            return pmc.WorkingSetSize / (1024 * 1024)
        return 0.0

    import resource

    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return usage / (1024 * 1024) if platform.system() == "Darwin" else usage / 1024.0


def run_benchmarks() -> dict[str, float]:
    """Measure every Section 6 performance budget and return metrics."""
    from PySide6.QtWidgets import QApplication

    from solidsheets.charts import build_chart
    from solidsheets.core.cell import cell_from_raw
    from solidsheets.core.commands import SetCells
    from solidsheets.core.document import Document
    from solidsheets.core.formula import FormulaEngine
    from solidsheets.core.sheet import Sheet
    from solidsheets.io.csv_io import CsvOptions, read_csv
    from solidsheets.io.xlsx_io import write_xlsx
    from solidsheets.ui.main_window import MainWindow

    results: dict[str, float] = {}

    # 1. Window startup
    t0 = time.perf_counter()
    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    win.bridge.stop()
    results["startup_ms"] = (time.perf_counter() - t0) * 1000.0
    win.document.dirty = False
    win.close()
    win.deleteLater()
    app.processEvents()

    # 2. Load 50,000 x 20 CSV
    with tempfile.TemporaryDirectory() as tmp:
        csv_path = Path(tmp) / "bench.csv"
        line = ",".join(f"v{i}" for i in range(20)) + "\n"
        csv_path.write_text(line * 50_000, encoding="utf-8")

        t0 = time.perf_counter()
        loaded = read_csv(str(csv_path), CsvOptions(delimiter=",", encoding="utf-8"))
        results["csv_load_50k_x_20_ms"] = (time.perf_counter() - t0) * 1000.0

        # 3. Save 50,000 x 20 XLSX
        xlsx_path = Path(tmp) / "bench.xlsx"
        t0 = time.perf_counter()
        write_xlsx(str(xlsx_path), loaded)
        results["xlsx_save_50k_x_20_ms"] = (time.perf_counter() - t0) * 1000.0
        del loaded

    # 4. Paste 20,000 cells (single undo step)
    doc_paste = Document()
    edits = [(r, c, cell_from_raw(str(r + c))) for r in range(1000) for c in range(20)]
    t0 = time.perf_counter()
    doc_paste.apply(SetCells(0, edits))
    results["paste_20k_ms"] = (time.perf_counter() - t0) * 1000.0
    del doc_paste, edits

    # 5. Recalculate 10,000 formula cells
    import gc

    gc.collect()
    doc_calc = Document()
    engine = FormulaEngine.for_document(doc_calc)
    seed_edits = [(0, 0, cell_from_raw("1"))] + [
        (r, 0, cell_from_raw(f"=A{r}+1")) for r in range(1, 10_000)
    ]
    doc_calc.sheets[0].apply_bulk(seed_edits)
    t0 = time.perf_counter()
    engine.recalculate_document()
    results["recalc_10k_formulas_ms"] = (time.perf_counter() - t0) * 1000.0
    del doc_calc, seed_edits

    # 6. Sparse 50,000 x 20 (10% filled) memory footprint
    rss_before = rss_mb()
    sparse_sheet = Sheet(row_count=50_000, col_count=20)
    sparse_edits = [
        (r, c, cell_from_raw(f"{r}.{c}"))
        for r in range(0, 50_000, 10)
        for c in range(20)
    ]
    sparse_sheet.apply_bulk(sparse_edits)
    results["sparse_50k_x_20_rss_mb"] = rss_mb()
    results["sparse_50k_x_20_delta_mb"] = max(0.0, results["sparse_50k_x_20_rss_mb"] - rss_before)
    del sparse_sheet, sparse_edits

    # 7. Chart render from 10,000 points
    pts = [float(i % 97) for i in range(10_000)]
    t0 = time.perf_counter()
    chart = build_chart("line", pts)
    results["chart_10k_ms"] = (time.perf_counter() - t0) * 1000.0
    chart.widget.deleteLater()

    return results


def main() -> None:
    print(f"Machine: {platform.node()} | {platform.platform()} | Python {platform.python_version()}")
    for k, v in run_benchmarks().items():
        print(f"  {k}: {v:.2f}")


if __name__ == "__main__":
    main()
