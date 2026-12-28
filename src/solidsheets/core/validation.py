"""Spreadsheet cell Data Validation rules and evaluator."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

__all__ = ["ValidationRule", "validate_cell_raw"]

ValidationKind = Literal["any", "whole", "decimal", "list", "text_length"]
ValidationOperator = Literal[
    "between",
    "not_between",
    "equal",
    "not_equal",
    "greater",
    "less",
    "greater_or_equal",
    "less_or_equal",
]
ErrorStyle = Literal["stop", "warning", "information"]


@dataclass(frozen=True, slots=True)
class ValidationRule:
    """Data validation constraint applied to one cell or range."""

    kind: ValidationKind = "any"
    operator: ValidationOperator = "between"
    value1: str = ""
    value2: str = ""
    list_items: tuple[str, ...] = ()
    ignore_blank: bool = True
    input_title: str = ""
    input_message: str = ""
    error_style: ErrorStyle = "stop"
    error_title: str = "Invalid Value"
    error_message: str = "The entered value violates this cell's validation rule."


def _compare_numeric(op: ValidationOperator, x: float, a: float, b: float) -> bool:
    if op == "between":
        return min(a, b) <= x <= max(a, b)
    if op == "not_between":
        return not (min(a, b) <= x <= max(a, b))
    if op == "equal":
        return x == a
    if op == "not_equal":
        return x != a
    if op == "greater":
        return x > a
    if op == "less":
        return x < a
    if op == "greater_or_equal":
        return x >= a
    return x <= a


def validate_cell_raw(rule: ValidationRule, raw: str) -> tuple[bool, str]:
    """Validate raw user input against `rule`, returning `(is_valid, message)`."""
    text = raw.strip()
    if not text:
        return (True, "") if rule.ignore_blank else (False, rule.error_message)
    if rule.kind == "any":
        return True, ""
    if rule.kind == "list":
        allowed = {item.strip() for item in rule.list_items if item.strip()}
        if not allowed and rule.value1:
            allowed = {part.strip() for part in rule.value1.split(",") if part.strip()}
        return (text in allowed, "" if text in allowed else rule.error_message)
    if rule.kind in ("whole", "decimal"):
        try:
            num = float(text)
        except ValueError:
            return False, rule.error_message
        if rule.kind == "whole" and not num.is_integer():
            return False, rule.error_message
        try:
            a = float(rule.value1) if rule.value1.strip() else 0.0
            b = float(rule.value2) if rule.value2.strip() else a
        except ValueError:
            return True, ""
        ok = _compare_numeric(rule.operator, num, a, b)
        return (ok, "" if ok else rule.error_message)
    if rule.kind == "text_length":
        length = float(len(text))
        try:
            a = float(rule.value1) if rule.value1.strip() else 0.0
            b = float(rule.value2) if rule.value2.strip() else a
        except ValueError:
            return True, ""
        ok = _compare_numeric(rule.operator, length, a, b)
        return (ok, "" if ok else rule.error_message)
    return True, ""
