"""Performance budget verification tests (marked slow)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


def _load_bench():
    bench_path = Path(__file__).resolve().parents[1] / "tools" / "bench.py"
    spec = importlib.util.spec_from_file_location("solidsheets_bench", bench_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.slow
def test_performance_budgets() -> None:
    metrics = _load_bench().run_benchmarks()
    assert metrics["startup_ms"] < 700.0
    assert metrics["csv_load_50k_x_20_ms"] < 2500.0
    assert metrics["paste_20k_ms"] < 400.0
    assert metrics["recalc_10k_formulas_ms"] < 150.0
    assert metrics["sparse_50k_x_20_delta_mb"] < 150.0
    assert metrics["chart_10k_ms"] < 500.0
    assert metrics["xlsx_save_50k_x_20_ms"] < 4000.0
