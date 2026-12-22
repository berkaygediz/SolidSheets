"""Cell coordinates, A1 reference parsing, and rectangular selection math."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

_A1_RE = re.compile(r"^\$?([A-Za-z]{1,3})\$?([1-9][0-9]*)$")


def col_to_letters(col: int) -> str:
    """Convert a 0-based column index to spreadsheet letters (0 -> A, 26 -> AA)."""
    if col < 0:
        raise ValueError(f"Column index must be non-negative, got {col}")
    out: list[str] = []
    n = col + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        out.append(chr(ord("A") + rem))
    return "".join(reversed(out))


def letters_to_col(letters: str) -> int:
    """Convert column letters (A -> 0, Z -> 25, AA -> 26) to a 0-based index."""
    if not letters or not letters.isalpha():
        raise ValueError(f"Invalid column letters: {letters!r}")
    col = 0
    for ch in letters.upper():
        col = col * 26 + (ord(ch) - ord("A") + 1)
    return col - 1


def cell_to_a1(row: int, col: int, abs_row: bool = False, abs_col: bool = False) -> str:
    """Format 0-based `(row, col)` as an A1-style reference."""
    c_prefix = "$" if abs_col else ""
    r_prefix = "$" if abs_row else ""
    return f"{c_prefix}{col_to_letters(col)}{r_prefix}{row + 1}"


def parse_a1(ref: str) -> tuple[int, int] | None:
    """Parse an A1-style reference (optionally with `$` anchors) into `(row, col)`."""
    match = _A1_RE.match(ref.strip())
    if not match:
        return None
    col = letters_to_col(match.group(1))
    row = int(match.group(2)) - 1
    return row, col


@dataclass(frozen=True, slots=True)
class Rect:
    """Rectangular 0-based inclusive cell range."""

    top: int
    left: int
    bottom: int
    right: int

    def normalized(self) -> Rect:
        """Return a Rect with top <= bottom and left <= right."""
        return Rect(
            min(self.top, self.bottom),
            min(self.left, self.right),
            max(self.top, self.bottom),
            max(self.left, self.right),
        )

    @property
    def row_count(self) -> int:
        n = self.normalized()
        return n.bottom - n.top + 1

    @property
    def col_count(self) -> int:
        n = self.normalized()
        return n.right - n.left + 1

    @property
    def cell_count(self) -> int:
        return self.row_count * self.col_count

    def contains(self, row: int, col: int) -> bool:
        n = self.normalized()
        return n.top <= row <= n.bottom and n.left <= col <= n.right

    def iter_coords(self) -> Iterator[tuple[int, int]]:
        """Yield `(row, col)` in row-major order."""
        n = self.normalized()
        for r in range(n.top, n.bottom + 1):
            for c in range(n.left, n.right + 1):
                yield r, c

    def to_a1(self) -> str:
        n = self.normalized()
        if n.top == n.bottom and n.left == n.right:
            return cell_to_a1(n.top, n.left)
        return f"{cell_to_a1(n.top, n.left)}:{cell_to_a1(n.bottom, n.right)}"
