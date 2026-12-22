# Contributing to SolidSheets

Thank you for contributing to SolidSheets!

## Setup & Quality Gates

SolidSheets uses `uv`, Python 3.12+, `ruff`, and `pytest`.

```bash
uv sync --extra dev
uv run ruff check src tests tools
QT_QPA_PLATFORM=offscreen uv run pytest
```

Every pull request must keep `ruff` clean and all tests passing.

## Coding Standards

- Add type hints to all public functions and methods; avoid `Any` except at JSON/ctypes boundaries (with a comment).
- Keep modules focused and under 400 lines (`ui/main_window.py` is composition-only).
- Never import Qt inside `src/solidsheets/core/`.
- Never hardcode hex colour literals outside `src/solidsheets/ui/theme.py`.
- Never hardcode user-facing English strings inside `src/solidsheets/ui/`; use `t("key")`.
- Perform file IO through `IoTask` background workers so the GUI thread stays responsive.

## Adding a Locale

1. Copy `src/solidsheets/locales/en.json` to `src/solidsheets/locales/<tag>.json` and translate every key.
2. Add `<tag>` and its native display name to `src/solidsheets/locales/_languages.json`.
3. Add the Windows LCID mapping in `src/solidsheets/locales/__init__.py` (`TAG_TO_LCID`), and add `<tag>` to `is_rtl()` if right-to-left.
4. Run `uv run pytest tests/test_locales.py tests/test_i18n_coverage.py` to verify zero missing or empty keys.

## Adding a Formula Function

1. Register the function in `src/solidsheets/core/formula/functions.py` using `@register_function("NAME", min_args=..., max_args=...)`.
2. Use `numeric_items`, `to_number`, or `to_bool` for consistent spreadsheet coercion and error propagation.
3. Add unit tests in `tests/test_formula_functions.py` and `tests/test_formula_evaluator.py`.
