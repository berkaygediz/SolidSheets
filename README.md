# SolidSheets

![SolidSheets Banner](assets/brand/solidsheets_banner.png)

![Version](https://img.shields.io/badge/version-2026.12%20(2.0.0)-0F766E)
![License](https://img.shields.io/badge/license-Apache%202.0-16A34A)
![Python](https://img.shields.io/badge/python-3.14%20%7C%203.12%2B-3776AB)

SolidSheets is a desktop and mobile (Android) spreadsheet editor and CLI/MCP tool for CSV, SSFS, SSFS64, XLSX, and XLS files. It runs on Python 3.14, PySide6 6.12, NumPy, and pyqtgraph 0.14.

## What it includes

- Virtualised grid (`QTableView` over sparse cell storage) built to stay responsive on sheets with 50,000+ rows.
- Multi-sheet tabs (`add`, `rename`, `duplicate`, `reorder`, `delete`) with cross-sheet formulas like `=SUM(Sheet1!A1:A10)`.
- AST formula evaluator supporting `SUM`, `AVERAGE`, `COUNT`, `COUNTA`, `MIN`, `MAX`, `MEDIAN`, `STDEV`, `PRODUCT`, `ABS`, `SQRT`, `ROUND`, `FLOOR`, `CEIL`, `MOD`, `POW`, `IF`, `IFERROR`, `AND`, `OR`, `NOT`, `LEN`, `UPPER`, `LOWER`, `TRIM`, `LEFT`, `RIGHT`, `CONCAT`, `VLOOKUP`, and `PI`, plus an `fx` popup with live result previews.
- 200-step undo/redo across edits, pastes, formatting, sorting, and sheet changes.
- 30 built-in workbook templates for budgets, invoices, payroll, cash flow, inventory, loans, timesheets, trackers, gradebooks, and more, each with formatted cells, live formulas, and a thumbnail preview in the Start screen.
- Cell formatting (bold, italic, underline, colors, alignment, number/date formats, autofit, freeze panes) and single-row bottom tab/zoom bar.
- Background file loading and saving for CSV (with encoding/delimiter preview), SSFS, encrypted SSFS64 (`SSFS2:`), streaming XLSX, and read-only XLS, plus JSON, Markdown, non-blocking PDF export, built-in print preview (`Ctrl+P`), and auto-recovery drafts.
- Slide-over Charts drawer (line, scatter, bar, pie, histogram, linear regression) with series decimation above 5,000 points, mobile touch scrolling, and PNG/SVG export.
- Descriptive statistics dialog (`Ctrl+Alt+S`) with frequency tables, Pearson correlations, and one-click sheet export.
- Responsive layout across desktop, tablet, and phone, unified Backstage Start Screen, dynamic Command Palette, 7 built-in themes (`light`, `dark`, `high_contrast`, `frutiger_aero`, `win98`, `luna`, `aqua`), and 15 languages with RTL support for Arabic and Hebrew.
- Optional MCP server (`solidsheets mcp`), headless CLI (`info`, `convert`, `stats`, `eval`, `query`), and Meshranium Connect v1/v2 local pipe listener (all disabled by default in GUI settings).

## Requirements

- Python 3.12+ (tested on 3.14.6)
- [uv](https://docs.astral.sh/uv/)

## Quick start

```bash
uv sync
uv run solidsheets                   # Launch GUI
uv run solidsheets path/to/file.csv  # Open file in GUI
uv run solidsheets info data.xlsx    # Inspect via CLI
uv run solidsheets stats data.xlsx   # Summary stats via CLI
uv run solidsheets mcp               # Start MCP server over stdio
```

See [docs/CLI.md](docs/CLI.md) and [docs/MCP.md](docs/MCP.md) for commands and tool schemas.

## Development and tests

```bash
uv sync --extra dev
uv run ruff check src tests tools
uv run pytest -m "not slow"
uv run pytest                 # includes performance benchmarks
uv run python tools/bench.py  # timing and RSS measurements
```

## Packaging

Desktop (PyInstaller or Nuitka):

```bash
uv run python tools/native_package.py --builder pyinstaller
uv run python tools/native_package.py --builder nuitka
```

Android APK (`arm64-v8a` via `PySide6-Android-Native`):

```powershell
.\packaging\android\build_windows_android.ps1 -Install -Launch
```


## Layout

```text
docs/                CLI, MCP, Meshranium bridge, and performance notes
packaging/           Desktop and Android packaging scripts
tools/               Benchmark runner (bench.py)
tests/               pytest + pytest-qt test suite
src/solidsheets/
  cli.py             CLI entrypoint and GUI launcher
  core/              Sparse Sheet, Document, Cell, Commands, Stats, Settings, Crypto, Formula AST
  mcp/               Stdio JSON-RPC 2.0 MCP server and prompt guide
  model/             QAbstractTableModel and sort/filter proxy
  io/                CSV, SSFS/SSFS64, XLSX, XLS, JSON, Markdown, PDF, background workers
  charts/            Data extractor, pyqtgraph chart builders, PNG/SVG exporters
  bridge/            Meshranium v1 framing, history, and pipe listener
  locales/           15 locale JSON files and RTL loader
  ui/                MainWindow, Toolbar, FormulaBar, FxPopup, SheetView, GraphDock, Dialogs, Themes
```

## Docs

- [CLI Reference](docs/CLI.md)
- [MCP Server Guide](docs/MCP.md)
- [Meshranium Bridge](docs/MESHRANIUM_BRIDGE.md)
- [Performance](docs/PERFORMANCE.md)
- [Contributing](CONTRIBUTING.md)
- [Security](SECURITY.md)
- [Support](SUPPORT.md)
- [Code of Conduct](CODE_OF_CONDUCT.md)

## License

Apache License 2.0. Copyright 2026 Berkay Gediz and SolidSheets contributors. See [LICENSE](LICENSE), [NOTICE](NOTICE), [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), [the Qt/PySide6 LGPL source offer](QT_LGPL_SOURCE_OFFER.md), and [SUPPORT.md](SUPPORT.md).
