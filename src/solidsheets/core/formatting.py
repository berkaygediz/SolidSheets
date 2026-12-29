"""Cell formatting model and value display formatters."""

from __future__ import annotations

import datetime
from dataclasses import dataclass, replace
from typing import Literal

NumberFormat = Literal["general", "integer", "decimal2", "percent", "currency", "date"]
TextAlign = Literal["auto", "left", "center", "right"]
VerticalAlign = Literal["top", "center", "bottom"]
BorderStyle = Literal["thin", "medium", "thick", "dashed", "dotted", "double"]

VALID_NUMBER_FORMATS: tuple[NumberFormat, ...] = (
    "general",
    "integer",
    "decimal2",
    "percent",
    "currency",
    "date",
)

_SERIAL_EPOCH_1899 = datetime.date(1899, 12, 30)


@dataclass(frozen=True, slots=True)
class CellFormat:
    """Immutable formatting attributes for a spreadsheet cell."""

    number_format: NumberFormat = "general"
    align: TextAlign = "auto"
    bold: bool = False
    italic: bool = False
    underline: bool = False
    fg_color: str | None = None
    bg_color: str | None = None
    font_family: str | None = None
    font_size: float | None = None
    strikethrough: bool = False
    v_align: VerticalAlign = "center"
    wrap_text: bool = False
    border_top: str | None = None
    border_right: str | None = None
    border_bottom: str | None = None
    border_left: str | None = None
    custom_num_fmt: str | None = None

    def is_default(self) -> bool:
        """Return True when every attribute matches the default style."""
        return self == DEFAULT_FORMAT

    def has_borders(self) -> bool:
        """Return True when any cell edge carries an explicit border style."""
        return bool(
            self.border_top or self.border_right or self.border_bottom or self.border_left
        )

    def merged(self, **changes: object) -> CellFormat:
        """Return a new CellFormat with the given field overrides applied."""
        return replace(self, **changes)  # type: ignore[arg-type]


DEFAULT_FORMAT = CellFormat()


def _as_float(value: object) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        s = value.strip().replace(",", "")
        if not s:
            return None
        try:
            return float(s)
        except ValueError:
            return None
    return None


def format_value(value: object, fmt: CellFormat = DEFAULT_FORMAT) -> str:
    """Format a computed cell value according to its number format."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"

    if fmt.custom_num_fmt:
        num = _as_float(value)
        if num is not None:
            custom = fmt.custom_num_fmt
            if custom.startswith("#,##0.") and set(custom[6:]) == {"0"}:
                places = len(custom) - 6
                return f"{num:,.{places}f}"
            if custom == "#,##0":
                return f"{round(num):,}"
            try:
                from unified_libs.numfmt import format_value as _ul_custom_fmt

                return _ul_custom_fmt(num, custom)
            except Exception:
                pass

    nf = fmt.number_format
    if nf == "general":
        if isinstance(value, float):
            if value.is_integer():
                return str(int(value))
            return f"{value:.10g}"
        return str(value)

    num = _as_float(value)
    if num is None:
        return str(value)

    if nf == "integer":
        return f"{round(num):,}"
    if nf == "decimal2":
        return f"{num:,.2f}"
    if nf == "percent":
        return f"{num * 100.0:.1f}%"
    if nf == "currency":
        if num < 0:
            return f"-${abs(num):,.2f}"
        return f"${num:,.2f}"
    if nf == "date":
        if isinstance(value, str) and "-" in value:
            return value
        days = int(round(num))
        if 0 <= days <= 100_000:
            return (_SERIAL_EPOCH_1899 + datetime.timedelta(days=days)).isoformat()
        return str(value)

    try:
        from unified_libs.numfmt import format_value as _ul_format_value

        return _ul_format_value(num, nf)
    except Exception:
        return str(value)


def resolve_alignment(
    value: object,
    fmt: CellFormat = DEFAULT_FORMAT,
) -> Literal["left", "center", "right"]:
    """Resolve effective horizontal alignment for a cell value and format."""
    if fmt.align != "auto":
        return fmt.align
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return "right"
    if isinstance(value, bool):
        return "center"
    return "left"
