"""Background QRunnable IO worker with progress reporting and cancellation."""

from __future__ import annotations

import threading
from collections.abc import Callable

from PySide6.QtCore import QObject, QRunnable, Signal

from solidsheets.io.csv_io import CancelledError


class IoSignals(QObject):
    """Qt signals emitted by background IO tasks."""

    progress = Signal(int, str)
    finished = Signal(object)
    failed = Signal(str)
    cancelled = Signal()


class IoTask(QRunnable):
    """Runs a blocking IO callable off the GUI thread with cancel & progress hooks."""

    def __init__(self, fn: Callable[[threading.Event, Callable[[int, str], None]], object]) -> None:
        super().__init__()
        self.setAutoDelete(True)
        self._fn = fn
        self.cancel_event = threading.Event()
        self.signals = IoSignals()

    def cancel(self) -> None:
        """Request cancellation of this background IO operation."""
        self.cancel_event.set()

    def run(self) -> None:
        try:
            result = self._fn(
                self.cancel_event,
                lambda pct, msg="": self.signals.progress.emit(pct, msg),
            )
        except CancelledError:
            self.signals.cancelled.emit()
            return
        except Exception as exc:  # noqa: BLE001 - surface failure message to UI
            self.signals.failed.emit(str(exc))
            return
        self.signals.finished.emit(result)
