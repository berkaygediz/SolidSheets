# SolidSheets

![SolidSheets Banner](assets/brand/solidsheets_banner.png)

![Version](https://img.shields.io/badge/version-2026.12%20(2.5.0)-0F766E)
![License](https://img.shields.io/badge/license-Apache%202.0-16A34A)
![Python](https://img.shields.io/badge/python-3.14%20%7C%203.12%2B-3776AB)

SolidSheets is a desktop and mobile spreadsheet editor for XLSX, XLS, ODS, CSV, SSFS, and encrypted SSFS64 workbooks, with formulas, pivot tables, charts, printing, and PDF export. It runs directly on Python 3.12+, PySide6-Essentials 6.12, and `unified-libs`.

## Features

- Virtualised sparse spreadsheet grid with smooth selection glide, interactive Fill Handle (linear, date, weekday/month, text-series, and relative formula shifting), border drag-move, marching ants, freeze panes at the active cell, and live formula point-selection with colored reference outlines.
- Multi-sheet workbooks (`add`, `rename`, `duplicate`, `reorder`, `delete`) and cross-sheet formulas such as `=SUM(Sheet1!A1:A10)`, plus Show Formulas toggle (`Ctrl+\``), Cell Notes, and Sheet Protection.
- Rich formatting ribbon with WYSIWYG font family picker (Theme Fonts & alphabetical preview), Format Painter, Strikethrough, vertical & horizontal alignment, Increase/Decrease Decimals, live-colored Cell Styles (`Normal`, `Good`, `Bad`, `Neutral`), Paste Values, and Markdown table copy.
- Formula engine supporting 120+ spreadsheet functions (math, statistics, financial `IRR`/`NPV`/`FV`/`PV`/`NPER`, conditional `SUMIFS`/`COUNTIFS`/`AVERAGEIFS`/`IFS`, lookup `XLOOKUP`/`VLOOKUP`/`INDEX`/`MATCH`, dynamic arrays `FILTER`/`SORT`/`UNIQUE`/`SEQUENCE` with `#SPILL!` detection, date/time `DATEDIF`/`NETWORKDAYS`/`ISOWEEKNUM`, text, and logical functions) plus an `fx` popup with live result previews.
- Built-in PivotTable aggregation engine, sheet-scoped conditional formatting (`DataBar`, `ColorScale`, `IconSet`, cell rules) and live-updating cell sparklines, undoable multi-level custom sorting, and data validation rules.
- Native `QPainter` chart engine supporting 10 chart types (line, scatter, bar, stacked bar, area, pie, doughnut, histogram, linear regression, radar) with PNG/SVG export and live embedded-chart editing over Meshranium Connect.
- 200-step undo/redo for edits, pastes, autofill, drag-moves, formatting, sorting, and sheet operations.
- 30 built-in workbook templates with live preview cards in the Start Screen.
- Background loading and saving for ISO/IEC 29500 SpreadsheetML (`.xlsx`), legacy binary `.xls`, OASIS OpenDocument 1.3 (`.ods`), RFC-4180 CSV, SSFS, and encrypted SSFS64 (`SSFS2:`); plus JSON, Markdown, PDF export, print preview (`Ctrl+P`), and auto-recovery drafts.
- Responsive layout for desktop, tablet, and phone, unified Backstage Start Screen, Command Palette, 7 workspace themes (`system`, `light`, `dark`, `high_contrast`, `frutiger_aero`, `win98`, `luna`, `aqua`), and 15 languages with RTL support.
- Optional MCP server (`solidsheets mcp`), headless CLI (`info`, `convert`, `stats`, `eval`, `query`), and Meshranium Connect v1/v2 local IPC listener (all opt-in).

## Requirements

- Python 3.12+ (tested on 3.14)
- `PySide6-Essentials>=6.12.1`
- `unified-libs>=2.5.0`
- [uv](https://docs.astral.sh/uv/)

## Quick start

```bash
uv sync
uv run solidsheets                   # Launch GUI
uv run solidsheets path/to/file.xlsx # Open workbook in GUI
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
  core/              Sparse Sheet, Document, Cell, Commands, Pivot, Stats, Settings, Crypto, Formula AST
  mcp/               Stdio JSON-RPC 2.0 MCP server and prompt guide
  model/             Table model and filter proxy
  io/                XLSX, XLS, ODS, CSV, SSFS/SSFS64, JSON, Markdown, PDF, background workers
  charts/            Data extractor, native QPainter chart builders, PNG/SVG exporters
  bridge/            Meshranium v1/v2 framing, history, and pipe listener
  locales/           15 locale JSON files and RTL loader
  ui/                MainWindow, Ribbon, FormulaBar, FxPopup, SheetView, GridEngine, GraphDock, Dialogs, Themes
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
