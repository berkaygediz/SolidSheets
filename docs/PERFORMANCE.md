# Performance

This document summarizes isolated-process benchmark measurements for SolidSheets 2.0.0 (`2026.12`) across formula recalculation, multi-million-cell CSV/XLSX/SSFS I/O, and real OS Peak Working Set memory (`PeakWorkingSetSize`).

## Measurement Rules

- Every case runs in a fresh, isolated subprocess so OS RAM and caches are reclaimed between runs.
- Memory is measured as real OS `PeakWorkingSetSize` (`MiB`) via platform process counters, not heap-only estimators.
- Formula accuracy is verified against Reference Spreadsheet A (`16.0.17932`) using IEEE-754 numeric values.
- Reference Spreadsheet B (`26.8.3`) runs in headless mode with an isolated per-run `UserInstallation` directory.

## Comparative Spreadsheet Benchmark (2.0.0)

### Formula Workload & Exact Parity (`10,000` rows × `14` cols, `50,003` live formulas)

Deterministic `.xlsx` workbook containing row arithmetic, conditional `IF` tiers, and full-column `SUM`/`AVERAGE` rollups:

| Engine | Load | Full Recalc | Save XLSX | Peak OS RSS | Parity vs Reference Spreadsheet A |
| --- | ---: | ---: | ---: | ---: | --- |
| **SolidSheets 2.0.0** | `1,080.4 ms` | `1,388.1 ms` | `128.4 ms` | **`160.5 MiB`** | **Bit-exact** (`17538685.625` / `1753.8685625` / `17868558.75`) |
| **Reference Spreadsheet A** | `464.9 ms` | `15.2 ms` | `119.8 ms` | `164.9 MiB` | Baseline |
| **Reference Spreadsheet B** | `3,834.9 ms` *(CLI convert)* | *(included)* | *(included)* | `301.0 MiB` | Verified |

### Large & Extreme-Scale Table I/O (`100k` → `1,000,000` rows, up to `5M` cells)

| Workload | SolidSheets 2.0.0 (Load / Save / Steady RSS / Peak RSS) | Reference Spreadsheet A | Reference Spreadsheet B (CLI Convert / Peak RSS) |
| --- | --- | --- | --- |
| `100k × 10` XLSX (`1M` cells, `5.24 MB`) | `6,709.7 ms` / **`1,009.2 ms`** / `250.7 MiB` / **`327.1 MiB`** | `773.1 ms` / `394.4 ms` / `166.2 MiB` | `5,436.8 ms` / `432.7 MiB` |
| `100k × 10` CSV (`1M` cells, `5.67 MB`) | **`999.7 ms`** / **`399.8 ms`** / `210.7 MiB` / `404.0 MiB` *(Native `.ssfs`: `948.1 ms` load)* | `459.2 ms`* / `65.2 ms` / `164.2 MiB` | `4,101.6 ms` / `272.7 MiB` |
| `500k × 10` CSV (`5M` cells, `23.65 MB`) | `9,207.7 ms` / `1,891.6 ms` / **`799.0 MiB`** / **`799.0 MiB`** | `1,358.3 ms`* / `236.4 ms` / `241.9 MiB` | `8,528.0 ms` / `424.2 MiB` |
| `1M × 5` CSV (`5M` cells, `24.75 MB`) | `29,599.7 ms` / `2,212.4 ms` / `781.1 MiB` / **`781.2 MiB`** | `2,484.5 ms`* / `364.7 ms` / `287.8 MiB` | `7,767.3 ms` / `415.1 MiB` |

*\*Reference Spreadsheet A COM opens comma-delimited CSV files as single-column raw text on semicolon-separator locales; multi-column spreadsheet performance is represented by the `.xlsx` rows above.*

## Architecture Notes

- **Sparse Packed Storage:** `Sheet` packs `(row, col)` into a single integer key (`(row << 20) | col`), keeping `1M`-cell `.xlsx` workbooks at `327.1 MiB` Peak RSS (`24%` less than Reference Spreadsheet B).
- **Fast Streaming XLSX Export:** `write_xlsx_fast` writes 1,000,010 cells in `1.01 s` (`5.4×` faster than Reference Spreadsheet B).
- **Streaming CSV Export:** `write_csv` streams rows from key-ordered packed storage instead of materialising the full grid, cutting `5M`-cell CSV Peak RSS to `781.2`-`799.0 MiB` (about `512 MiB` lower than the materialised path) while keeping save time below the previous baseline; out-of-order edits fall back to the materialised grid for identical output.
- **Reproducible Local Suite:** Run `uv run python tools/bench.py` for repeatable local timing and RSS checks.
