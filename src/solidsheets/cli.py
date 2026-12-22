"""Unified SolidSheets CLI entrypoint supporting headless analytics, conversion, MCP, and GUI."""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from dataclasses import asdict
from pathlib import Path

from solidsheets import __version__
from solidsheets.core.formula import FormulaEngine
from solidsheets.core.selection import Rect, parse_a1
from solidsheets.core.stats import describe_selection
from solidsheets.io.dispatch import read_document, write_document
from solidsheets.mcp.server import run_stdio_server

_SUBCOMMANDS = frozenset({"info", "convert", "stats", "eval", "query", "mcp"})


def _resolve_sheet(doc, name: str | None):
    if not name:
        return doc.active_sheet
    found = doc.sheet_by_name(name)
    if found is None:
        raise ValueError(f"Unknown sheet: {name}")
    return found


def _cmd_info(args: argparse.Namespace) -> int:
    doc = read_document(args.file, passphrase=args.passphrase)
    FormulaEngine.for_document(doc).recalculate_document()
    sheets_info = []
    for s in doc.sheets:
        ur, uc = s.used_bounds()
        headers = [s.display_at(0, c) for c in range(min(uc, 20))] if ur > 0 else []
        sheets_info.append(
            {
                "name": s.name,
                "used_rows": ur,
                "used_cols": uc,
                "non_empty_cells": sum(1 for _ in s.iter_populated()),
                "headers": headers,
            }
        )
    if args.json:
        print(json.dumps({"file": args.file, "sheets": sheets_info}, indent=2, ensure_ascii=False))
    else:
        print(f"File: {args.file} ({len(sheets_info)} sheet(s))")
        for info in sheets_info:
            print(
                f"  - {info['name']}: {info['used_rows']}x{info['used_cols']} "
                f"({info['non_empty_cells']} cells)"
            )
    return 0


def _cmd_convert(args: argparse.Namespace) -> int:
    doc = read_document(args.input, passphrase=args.passphrase)
    FormulaEngine.for_document(doc).recalculate_document()
    if Path(args.output).suffix.lower() == ".pdf":
        from PySide6.QtWidgets import QApplication

        from solidsheets.io.pdf_export import export_pdf
        from solidsheets.ui.theme import LIGHT

        _ = QApplication.instance() or QApplication([])
        export_pdf(args.output, doc.active_sheet, tokens=LIGHT, title=Path(args.input).name)
    else:
        write_document(args.output, doc, passphrase=args.passphrase)
    print(f"Converted {args.input} -> {args.output}")
    return 0


def _cmd_stats(args: argparse.Namespace) -> int:
    doc = read_document(args.file, passphrase=args.passphrase)
    FormulaEngine.for_document(doc).recalculate_document()
    sheet = _resolve_sheet(doc, args.sheet)
    ur, uc = sheet.used_bounds()
    cols = describe_selection(sheet, Rect(0, 0, max(0, ur - 1), max(0, uc - 1)))
    if args.json:
        print(json.dumps([asdict(c) for c in cols], indent=2, ensure_ascii=False))
    else:
        for c in cols:
            print(
                f"{c.name}: n={c.count} missing={c.missing} mean={c.mean:.4g} "
                f"median={c.median:.4g} std={c.std:.4g} min={c.minimum:g} max={c.maximum:g}"
            )
    return 0


def _cmd_eval(args: argparse.Namespace) -> int:
    doc = read_document(args.file, passphrase=args.passphrase)
    engine = FormulaEngine.for_document(doc)
    engine.recalculate_document()
    sheet = _resolve_sheet(doc, args.sheet)
    expr = args.expr_or_cell.strip()
    if expr.startswith("="):
        val = engine.evaluate_expression(expr, sheet.name)
        print(engine.format_result(val))
    else:
        coord = parse_a1(expr)
        if coord is None:
            raise ValueError(f"Expected '=FORMULA' or A1 cell reference, got: {expr}")
        val = sheet.value_at(coord[0], coord[1])
        if val is None:
            print(sheet.display_at(coord[0], coord[1]))
        else:
            print(engine.format_result(val))
    return 0


def _cmd_query(args: argparse.Namespace) -> int:
    doc = read_document(args.file, passphrase=args.passphrase)
    FormulaEngine.for_document(doc).recalculate_document()
    sheet = _resolve_sheet(doc, args.sheet)
    ur, uc = sheet.used_bounds()
    needle = args.where.casefold() if args.where else ""
    matched: list[list[str]] = []
    for r in range(ur):
        row = [sheet.display_at(r, c) for c in range(uc)]
        if needle and r > 0 and not any(needle in cell.casefold() for cell in row):
            continue
        matched.append(row)
        if len(matched) >= args.limit:
            break
    if args.format == "json":
        print(json.dumps(matched, indent=2, ensure_ascii=False))
    elif args.format == "csv":
        buf = io.StringIO()
        csv.writer(buf).writerows(matched)
        sys.stdout.write(buf.getvalue())
    else:
        for row in matched:
            print(" | ".join(row))
    return 0


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="solidsheets", description="SolidSheets CLI & GUI launcher")
    p.add_argument("--version", action="version", version=f"SolidSheets {__version__}")
    sub = p.add_subparsers(dest="command")

    p_info = sub.add_parser("info", help="Inspect sheets, dimensions, and headers")
    p_info.add_argument("file")
    p_info.add_argument("--json", action="store_true")
    p_info.add_argument("--passphrase", default="SolidSheets")

    p_conv = sub.add_parser("convert", help="Convert CSV/SSFS/SSFS64/XLSX/JSON/MD/PDF")
    p_conv.add_argument("input")
    p_conv.add_argument("output")
    p_conv.add_argument("--passphrase", default="SolidSheets")

    p_stats = sub.add_parser("stats", help="Descriptive statistics for numeric columns")
    p_stats.add_argument("file")
    p_stats.add_argument("--sheet")
    p_stats.add_argument("--json", action="store_true")
    p_stats.add_argument("--passphrase", default="SolidSheets")

    p_eval = sub.add_parser("eval", help="Evaluate a formula or A1 cell reference")
    p_eval.add_argument("file")
    p_eval.add_argument("expr_or_cell")
    p_eval.add_argument("--sheet")
    p_eval.add_argument("--passphrase", default="SolidSheets")

    p_query = sub.add_parser("query", help="Filter and print spreadsheet rows")
    p_query.add_argument("file")
    p_query.add_argument("--sheet")
    p_query.add_argument("--where")
    p_query.add_argument("--limit", type=int, default=50)
    p_query.add_argument("--format", choices=["table", "json", "csv"], default="table")
    p_query.add_argument("--passphrase", default="SolidSheets")

    sub.add_parser("mcp", help="Run Model Context Protocol stdio JSON-RPC server")
    return p


def main(argv: list[str] | None = None) -> int:
    """Dispatch CLI subcommands or launch the SolidSheets desktop GUI."""
    for stream in (sys.stdin, sys.stdout):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            reconf(encoding="utf-8", errors="replace")
    args_list = list(sys.argv[1:] if argv is None else argv)
    if not args_list or (args_list[0] not in _SUBCOMMANDS and not args_list[0].startswith("-")):
        from solidsheets.app import main as gui_main

        return gui_main([sys.argv[0], *args_list])

    args = _build_parser().parse_args(args_list)
    if args.command == "mcp":
        return run_stdio_server()
    if args.command == "info":
        return _cmd_info(args)
    if args.command == "convert":
        return _cmd_convert(args)
    if args.command == "stats":
        return _cmd_stats(args)
    if args.command == "eval":
        return _cmd_eval(args)
    if args.command == "query":
        return _cmd_query(args)
    return 0
