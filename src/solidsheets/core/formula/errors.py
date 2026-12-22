"""Standard spreadsheet formula error codes and exception type."""

from __future__ import annotations

ERROR_DIV0 = "#DIV/0!"
ERROR_CIRC = "#CIRC!"
ERROR_NAME = "#NAME?"
ERROR_REF = "#REF!"
ERROR_GENERIC = "#ERROR!"


class FormulaError(Exception):
    """Domain formula error mapped to standard spreadsheet error codes."""

    def __init__(
        self,
        code: str,
        cycle_path: tuple[tuple[str, int, int], ...] | None = None,
    ) -> None:
        super().__init__(code)
        self.code = code
        self.cycle_path = cycle_path
