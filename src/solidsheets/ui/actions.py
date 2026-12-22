"""Single localized action registry driving menus, toolbars, and Command Palette."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtGui import QAction, QKeySequence


@dataclass(slots=True)
class ActionSpec:
    """Metadata and Qt QAction wrapper for one application command."""

    action_id: str
    label_key: str
    tooltip_key: str
    category_key: str
    shortcut: QKeySequence.StandardKey | str | None
    action: QAction
    checkable: bool = False


class ActionRegistry:
    """Central registry holding all MainWindow QActions for retranslation & palette search."""

    def __init__(self, parent, translator: Callable[[str], str]) -> None:
        self._parent = parent
        self._t = translator
        self._specs: dict[str, ActionSpec] = {}

    def set_translator(self, translator: Callable[[str], str]) -> None:
        self._t = translator

    def register(
        self,
        action_id: str,
        label_key: str,
        slot: Callable[[], object],
        *,
        tooltip_key: str | None = None,
        category_key: str = "menu_tools",
        shortcut: QKeySequence.StandardKey | str | None = None,
        checkable: bool = False,
        checked: bool = False,
    ) -> QAction:
        act = QAction(self._t(label_key), self._parent)
        tip_k = tooltip_key or label_key
        act.setCheckable(checkable)
        if checkable:
            act.setChecked(checked)
        if shortcut is not None:
            seq = QKeySequence(shortcut)
            act.setShortcut(seq)
            sc_text = seq.toString(QKeySequence.SequenceFormat.NativeText)
            act.setToolTip(f"{self._t(tip_k)} ({sc_text})" if sc_text else self._t(tip_k))
        else:
            act.setToolTip(self._t(tip_k))
        act.setStatusTip(self._t(tip_k))
        act.setData(action_id)
        act.triggered.connect(lambda _checked=False: slot())
        self._specs[action_id] = ActionSpec(
            action_id=action_id,
            label_key=label_key,
            tooltip_key=tip_k,
            category_key=category_key,
            shortcut=shortcut,
            action=act,
            checkable=checkable,
        )
        return act

    def get(self, action_id: str) -> QAction:
        return self._specs[action_id].action

    def all_specs(self) -> list[ActionSpec]:
        return list(self._specs.values())

    def retranslate(self) -> None:
        for spec in self._specs.values():
            label = self._t(spec.label_key)
            tip = self._t(spec.tooltip_key)
            spec.action.setText(label)
            spec.action.setStatusTip(tip)
            sc_text = spec.action.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
            spec.action.setToolTip(f"{tip} ({sc_text})" if sc_text else tip)
