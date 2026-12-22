"""Bounded transfer history for Meshranium Connect imports."""

from __future__ import annotations

import datetime
from collections import deque
from dataclasses import dataclass

MAX_HISTORY_ITEMS = 50


@dataclass(frozen=True, slots=True)
class BridgeTransfer:
    """Metadata for a single table transfer received over the bridge."""

    title: str
    action: str
    rows: int
    columns: int
    received_at: str


class BridgeHistory:
    """Fixed-capacity ring buffer of recent Meshranium transfers."""

    def __init__(self, max_items: int = MAX_HISTORY_ITEMS) -> None:
        self._items: deque[BridgeTransfer] = deque(maxlen=max(1, max_items))

    def record(self, title: str, action: str, rows: int, columns: int) -> BridgeTransfer:
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        entry = BridgeTransfer(
            title=title,
            action=action,
            rows=rows,
            columns=columns,
            received_at=stamp,
        )
        self._items.append(entry)
        return entry

    def latest(self) -> BridgeTransfer | None:
        return self._items[-1] if self._items else None

    def recent_first(self) -> list[BridgeTransfer]:
        return list(reversed(self._items))

    def __len__(self) -> int:
        return len(self._items)

    def clear(self) -> None:
        self._items.clear()
