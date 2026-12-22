"""Model Context Protocol (MCP) stdio JSON-RPC server for SolidSheets."""

from solidsheets.mcp.server import SolidSheetsMcpServer, run_stdio_server

__all__ = ["SolidSheetsMcpServer", "run_stdio_server"]
