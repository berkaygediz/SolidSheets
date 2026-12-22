# SolidSheets CLI

Running `solidsheets` or `solidsheets file.xlsx` opens the desktop window. Passing a subcommand runs headless in the terminal (PDF export still initializes Qt's PDF writer).

## Commands

### `info`
Show sheet names, dimensions, populated cell count, and leading column headers:

```bash
solidsheets info workbook.xlsx
solidsheets info workbook.xlsx --json
```

### `convert`
Convert workbooks between CSV, SSFS, SSFS64, XLSX, JSON, Markdown, and PDF:

```bash
solidsheets convert data.csv output.xlsx
solidsheets convert data.xlsx summary.md
solidsheets convert data.xlsx payload.json
solidsheets convert data.xlsx report.pdf
```

### `stats`
Print descriptive statistics (`count`, `missing`, `mean`, `median`, `std`, `variance`, `min`, `q1`, `q3`, `iqr`, `maximum`, `skewness`) for numeric columns:

```bash
solidsheets stats sales.xlsx
solidsheets stats sales.xlsx --sheet Q4 --json
```

### `eval`
Evaluate a formula expression or read a cell value:

```bash
solidsheets eval sales.xlsx "=SUM(B2:B50)"
solidsheets eval sales.xlsx C12 --sheet Summary
```

### `query`
Filter and output rows as plain text, JSON, or CSV:

```bash
solidsheets query data.csv --where "North" --limit 25 --format json
solidsheets query data.xlsx --sheet Orders --format csv
```

### `mcp`
Run the JSON-RPC 2.0 MCP server over stdio (`docs/MCP.md`):

```bash
solidsheets mcp
```
