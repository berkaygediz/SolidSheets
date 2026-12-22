# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and SolidSheets contributors
"""Regression checks for the built-in workbook templates."""

from __future__ import annotations

from pathlib import Path

from solidsheets.core.formula import FormulaEngine
from solidsheets.ui import start_screen as start_screen_module
from solidsheets.ui.start_screen import (
    WORKBOOK_TEMPLATES,
    _template_preview_rows,
    build_template_document,
)


def test_builtin_template_catalog_has_thirty_unique_entries() -> None:
    ids = [template.id for template in WORKBOOK_TEMPLATES]
    assert len(ids) == 30
    assert len(set(ids)) == 30
    assert ids[:5] == ["blank", "budget", "expenses", "schedule", "stats"]


def test_every_builtin_template_builds_a_populated_error_free_workbook() -> None:
    for template in WORKBOOK_TEMPLATES:
        doc = build_template_document(template.id)
        sheet = doc.active_sheet
        rows, cols = sheet.used_bounds()
        if template.id == "blank":
            assert rows == 0 and cols == 0
        else:
            assert rows >= 9 and cols >= 4, (template.id, rows, cols)

        FormulaEngine.for_document(doc).recalculate_document()
        for row in range(rows):
            for col in range(cols):
                error = sheet.error_at(row, col)
                value = sheet.value_at(row, col)
                assert not error, (template.id, row, col, sheet.raw_at(row, col), error)
                if isinstance(value, str):
                    assert not value.startswith("#"), (
                        template.id,
                        row,
                        col,
                        sheet.raw_at(row, col),
                        value,
                    )


def test_every_template_preview_has_visible_cells() -> None:
    for template in WORKBOOK_TEMPLATES:
        rows = _template_preview_rows(template.id)
        assert isinstance(rows, list)
        if template.id == "blank":
            continue
        assert any(cell for row in rows for cell in row), template.id


def test_template_catalog_uses_neutral_english_sample_names() -> None:
    source = Path(start_screen_module.__file__).read_text(encoding="utf-8")
    for legacy in ("Aylin", "Emre", "Selin", "Mert", "Aydin", "Yilmaz", "Arslan"):
        assert legacy not in source, legacy
