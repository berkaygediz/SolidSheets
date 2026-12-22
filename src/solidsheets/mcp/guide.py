"""Formatted copyable MCP client config and plain-language AI assistant tool reference."""

from __future__ import annotations

import json

from solidsheets.mcp.live_tools import LIVE_TOOL_SCHEMAS
from solidsheets.mcp.server import _TOOL_SCHEMAS

MCP_CLIENT_JSON = json.dumps(
    {"mcpServers": {"solidsheets": {"command": "solidsheets", "args": ["mcp"]}}},
    indent=2,
)


def build_mcp_prompt_guide() -> str:
    """Build a direct, plain-language Markdown guide listing all SolidSheets MCP tools."""
    live_names = {str(item["name"]) for item in LIVE_TOOL_SCHEMAS}
    live_lines: list[str] = []
    disk_lines: list[str] = []
    for spec in _TOOL_SCHEMAS:
        name = str(spec["name"])
        desc = str(spec.get("description", "")).strip()
        props = list((spec.get("inputSchema") or {}).get("properties", {}).keys())
        args_str = ", ".join(props) if props else "none"
        entry = f"- `{name}` ({args_str}): {desc}"
        (live_lines if name in live_names else disk_lines).append(entry)

    return "\n".join(
        [
            "You are connected to SolidSheets via MCP.",
            "If the desktop window is open and Settings > MCP & CLI live access is enabled, use the `live_*` tools on the active workbook instead of editing disk files directly.",
            "",
            "Live window tools:",
            *live_lines,
            "",
            "Disk file tools:",
            *disk_lines,
            "",
            "Example requests you can run:",
            '1. "Inspect the open sheet with live_status and live_read, then add missing totals using live_write_cells."',
            '2. "Write the table into A1:E12, format headers bold and numbers as currency with live_format_cells, and plot column B using live_run_chart."',
        ]
    )
