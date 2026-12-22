"""Core Cell value object and scalar coercion helpers."""

from __future__ import annotations

from dataclasses import dataclass

from solidsheets.core.formatting import DEFAULT_FORMAT, CellFormat, format_value

CellValue = float | int | str | bool | None


def coerce_scalar(raw: str, decimal_mode: str = "auto") -> CellValue:
    """Coerce a raw non-formula string into a typed scalar when unambiguous."""
    if raw == "":
        return None
    stripped = raw.strip()
    if stripped == "":
        return raw
    if stripped.startswith("="):
        return raw

    # Preserve leading-zero strings such as postal codes ("00123") as text.
    if len(stripped) > 1 and stripped[0] == "0" and stripped[1].isdigit():
        return raw
    if len(stripped) > 2 and stripped[:2] == "-0" and stripped[2].isdigit():
        return raw

    candidate = stripped
    if decimal_mode == "comma" and "," in candidate and "." not in candidate:
        candidate = candidate.replace(",", ".")

    try:
        if "." not in candidate and "e" not in candidate.lower():
            return int(candidate)
        num = float(candidate)
        if num == num:  # reject NaN literal strings if any
            return num
    except ValueError:
        pass
    return raw


@dataclass(frozen=True, slots=True)
class Cell:
    """Immutable snapshot of a single spreadsheet cell."""

    raw: str = ""
    value: CellValue = None
    error: str | None = None
    fmt: CellFormat = DEFAULT_FORMAT

    @property
    def is_formula(self) -> bool:
        return self.raw.startswith("=")

    @property
    def is_empty(self) -> bool:
        return self.raw == "" and self.error is None and self.fmt.is_default()

    @property
    def display_text(self) -> str:
        """Return the string rendered on screen for this cell."""
        if self.error is not None:
            return self.error
        if self.raw == "":
            return ""
        if self.value is None:
            return self.raw
        return format_value(self.value, self.fmt)


EMPTY_CELL = Cell()


def cell_from_raw(raw: str, fmt: CellFormat = DEFAULT_FORMAT) -> Cell:
    """Construct a Cell from user-entered raw text."""
    if raw == "" and fmt.is_default():
        return EMPTY_CELL
    if raw.startswith("="):
        return Cell(raw=raw, value=None, error=None, fmt=fmt)
    return Cell(raw=raw, value=coerce_scalar(raw), error=None, fmt=fmt)
