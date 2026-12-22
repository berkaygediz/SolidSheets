"""Multi-sheet Document owning sheets, dirty flag, path, recent files, and undo history."""

from __future__ import annotations

from collections.abc import Callable

from solidsheets.core.commands import Command, CommandResult
from solidsheets.core.sheet import Sheet

MAX_UNDO_STEPS = 200
MAX_RECENT_FILES = 10


class Document:
    """In-memory spreadsheet workbook managing multiple sheets and undo/redo history."""

    def __init__(
        self,
        sheets: list[Sheet] | None = None,
        path: str | None = None,
        max_undo_steps: int = MAX_UNDO_STEPS,
        auto_recalculate: bool = True,
    ) -> None:
        self.sheets: list[Sheet] = list(sheets) if sheets else [Sheet("Sheet1")]
        self.active_index: int = 0
        self.dirty: bool = False
        self.path: str | None = path
        self.recent_files: list[str] = []
        self.undo_stack: list[Command] = []
        self.redo_stack: list[Command] = []
        self.max_undo_steps: int = max(20, max_undo_steps)
        self.auto_recalculate: bool = auto_recalculate
        self._on_mutated: Callable[[Document, CommandResult], None] | None = None

    @property
    def active_sheet(self) -> Sheet:
        """Return the currently active Sheet."""
        return self.sheets[self.active_index]

    def set_active_index(self, index: int) -> None:
        if 0 <= index < len(self.sheets):
            self.active_index = index

    def set_mutation_hook(self, hook: Callable[[Document, CommandResult], None] | None) -> None:
        """Register a callback invoked after every apply/undo/redo (e.g. formula recalc)."""
        self._on_mutated = hook

    def sheet_by_name(self, name: str) -> Sheet | None:
        """Look up a sheet by exact or case-insensitive name."""
        for sheet in self.sheets:
            if sheet.name == name:
                return sheet
        low = name.casefold()
        for sheet in self.sheets:
            if sheet.name.casefold() == low:
                return sheet
        return None

    def unique_sheet_name(self, base: str) -> str:
        """Generate a unique sheet name derived from `base`."""
        existing = {s.name.casefold() for s in self.sheets}
        candidate = base.strip() or "Sheet"
        if candidate.casefold() not in existing:
            return candidate
        counter = 2
        while f"{candidate} ({counter})".casefold() in existing:
            counter += 1
        return f"{candidate} ({counter})"

    def record_recent(self, path: str) -> None:
        """Prepend `path` to recent_files, deduplicated and bounded."""
        clean = str(path)
        self.recent_files = [clean] + [p for p in self.recent_files if p != clean]
        if len(self.recent_files) > MAX_RECENT_FILES:
            self.recent_files = self.recent_files[:MAX_RECENT_FILES]

    @property
    def can_undo(self) -> bool:
        return bool(self.undo_stack)

    @property
    def can_redo(self) -> bool:
        return bool(self.redo_stack)

    def apply(self, command: Command) -> CommandResult:
        """Execute `command`, record it on the undo stack, and mark document dirty."""
        result = command.do(self)
        self.undo_stack.append(command)
        while len(self.undo_stack) > self.max_undo_steps:
            self.undo_stack.pop(0)
        self.redo_stack.clear()
        self.dirty = True
        if self.auto_recalculate and self._on_mutated is not None:
            self._on_mutated(self, result)
        return result

    def undo(self) -> CommandResult | None:
        """Revert the most recent command and move it to the redo stack."""
        if not self.undo_stack:
            return None
        command = self.undo_stack.pop()
        result = command.undo(self)
        self.redo_stack.append(command)
        self.dirty = bool(self.undo_stack) or self.dirty
        if self.auto_recalculate and self._on_mutated is not None:
            self._on_mutated(self, result)
        return result

    def redo(self) -> CommandResult | None:
        """Re-apply the most recently undone command."""
        if not self.redo_stack:
            return None
        command = self.redo_stack.pop()
        result = command.do(self)
        self.undo_stack.append(command)
        self.dirty = True
        if self.auto_recalculate and self._on_mutated is not None:
            self._on_mutated(self, result)
        return result

    def clear_history(self) -> None:
        """Discard undo/redo history (for example after loading a new file)."""
        self.undo_stack.clear()
        self.redo_stack.clear()
