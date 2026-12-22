"""Tests for the SolidSheets CLI subcommands and headless workflows."""

from __future__ import annotations

import json
from pathlib import Path

from solidsheets.cli import main as cli_main


def _seed_csv(path: Path) -> Path:
    path.write_text("Item,Price,Qty\nAlpha,10,2\nBeta,20,3\nGamma,30,4\n", encoding="utf-8")
    return path


def test_cli_info_stats_eval_query_and_convert(tmp_path: Path, capsys) -> None:
    src = _seed_csv(tmp_path / "sales.csv")

    assert cli_main(["info", str(src), "--json"]) == 0
    info_out = json.loads(capsys.readouterr().out)
    assert info_out["sheets"][0]["used_rows"] == 4
    assert info_out["sheets"][0]["headers"] == ["Item", "Price", "Qty"]

    assert cli_main(["stats", str(src), "--json"]) == 0
    stats_out = json.loads(capsys.readouterr().out)
    assert [c["name"] for c in stats_out] == ["Price", "Qty"]
    assert stats_out[0]["mean"] == 20.0

    assert cli_main(["eval", str(src), "=SUM(B2:B4)"]) == 0
    assert capsys.readouterr().out.strip() == "60"

    assert cli_main(["query", str(src), "--where", "Beta", "--format", "json"]) == 0
    q_out = json.loads(capsys.readouterr().out)
    assert len(q_out) == 2  # header + Beta row

    out_json = tmp_path / "sales.json"
    out_md = tmp_path / "sales.md"
    out_xlsx = tmp_path / "sales.xlsx"
    assert cli_main(["convert", str(src), str(out_json)]) == 0
    assert cli_main(["convert", str(src), str(out_md)]) == 0
    assert cli_main(["convert", str(src), str(out_xlsx)]) == 0
    payload = json.loads(out_json.read_text(encoding="utf-8"))
    assert payload["sheets"][payload["active_sheet"]]["rows"][0][0] == "Alpha"
    assert "| Item | Price | Qty |" in out_md.read_text(encoding="utf-8")
    assert out_xlsx.exists()
