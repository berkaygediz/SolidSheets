# SolidSheets MCP Server

SolidSheets ships a zero-dependency Model Context Protocol (MCP) server over newline-delimited JSON-RPC 2.0 stdio (`protocolVersion: "2024-11-05"`).

## Start the Server

```bash
solidsheets mcp
```

Or with `uv`:

```bash
uv run solidsheets mcp
```

## Client Config

```json
{
  "mcpServers": {
    "solidsheets": {
      "command": "solidsheets",
      "args": ["mcp"]
    }
  }
}
```

## Disk File Tools

These tools operate directly on files on disk.

| Tool | Description |
| --- | --- |
| `list_sheets` | List sheet names, active index, and used dimensions. |
| `read_spreadsheet` | Read a paginated range (`start_row`, `start_col`, `max_rows`, `max_cols`). |
| `write_cells` | Write `{row, col, raw}` edits to a file and save. |
| `evaluate_formula` | Evaluate a `=FORMULA` expression or A1 cell reference. |
| `describe_stats` | Compute count, missing count, mean, median, std, variance, quartiles, IQR, and skew. |
| `search_spreadsheet` | Search text across sheets and return matching A1 coordinates. |
| `convert_spreadsheet` | Convert between CSV, SSFS, SSFS64, XLSX, JSON, and Markdown. |

## Live Window Tools

Live window control is off by default (`mcp_live_enabled = False`). Turn on **Allow AI assistants to control this window** in **Settings > MCP & CLI** to use these tools against an open desktop window.

| Tool | Description |
| --- | --- |
| `live_status` | Read open window path, dirty state, sheets, cursor position, and chart count. |
| `live_read` | Read evaluated cells from the open window without saving first. |
| `live_write_cells` | Write `{row, col, raw}` or `{a1, raw}` edits into the open sheet as one undo step. |
| `live_format_cells` | Set bold, italic, underline, alignment, number format, and text/fill colors on a range. |
| `live_run_chart` | Render a chart card from a cell range in the Charts drawer. |
| `live_describe_stats` | Compute summary statistics on the open sheet or range. |
| `live_manage_sheet` | Add, rename, duplicate, select, clear, or delete a sheet tab. |
| `live_clear_charts` | Remove all charts from the Charts drawer. |
| `live_save` | Save the open workbook to disk. |
