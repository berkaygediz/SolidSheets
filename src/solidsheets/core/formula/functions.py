"""Function registry with arity and type checks for SolidSheets formulas."""

from __future__ import annotations

import math
import statistics
from collections.abc import Callable
from dataclasses import dataclass

from solidsheets.core.cell import CellValue
from solidsheets.core.formula.errors import ERROR_DIV0, ERROR_GENERIC, ERROR_NAME, FormulaError


def to_number(val: CellValue) -> float:
    """Coerce a scalar CellValue to float or raise FormulaError."""
    if isinstance(val, bool):
        return 1.0 if val else 0.0
    if isinstance(val, (int, float)):
        return float(val)
    if val is None:
        return 0.0
    s = str(val).strip()
    if not s:
        return 0.0
    if s.startswith("#"):
        raise FormulaError(s)
    try:
        return float(s)
    except ValueError as exc:
        raise FormulaError(ERROR_GENERIC) from exc


def to_bool(val: CellValue) -> bool:
    """Coerce a scalar CellValue to boolean."""
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val != 0.0
    if val is None:
        return False
    s = str(val).strip().lower()
    return s not in ("", "0", "false", "no")


def numeric_items(values: list[CellValue]) -> list[float]:
    """Extract numeric items from flattened function arguments, propagating errors."""
    out: list[float] = []
    for v in values:
        if v is None or isinstance(v, bool):
            continue
        if isinstance(v, (int, float)):
            out.append(float(v))
        elif isinstance(v, str):
            s = v.strip()
            if s.startswith("#"):
                raise FormulaError(s)
            if not s:
                continue
            try:
                out.append(float(s))
            except ValueError:
                pass
    return out


@dataclass(frozen=True, slots=True)
class FunctionSpec:
    """Registry descriptor for one spreadsheet function."""

    name: str
    min_args: int
    max_args: int | None
    fn: Callable[[list[CellValue]], CellValue]


FUNCTIONS: dict[str, FunctionSpec] = {}


def register_function(
    name: str,
    min_args: int = 0,
    max_args: int | None = None,
    aliases: tuple[str, ...] = (),
) -> Callable[[Callable[[list[CellValue]], CellValue]], Callable[[list[CellValue]], CellValue]]:
    """Decorator registering a formula function and optional aliases."""

    def decorator(
        fn: Callable[[list[CellValue]], CellValue],
    ) -> Callable[[list[CellValue]], CellValue]:
        spec = FunctionSpec(name.upper(), min_args, max_args, fn)
        FUNCTIONS[spec.name] = spec
        for alias in aliases:
            FUNCTIONS[alias.upper()] = spec
        return fn

    return decorator


@register_function("SUM", min_args=1)
def _fn_sum(args: list[CellValue]) -> float:
    return sum(numeric_items(args))


@register_function("AVERAGE", min_args=1, aliases=("AVG",))
def _fn_average(args: list[CellValue]) -> float:
    nums = numeric_items(args)
    if not nums:
        raise FormulaError(ERROR_DIV0)
    return sum(nums) / len(nums)


@register_function("COUNT", min_args=1)
def _fn_count(args: list[CellValue]) -> int:
    return len(numeric_items(args))


@register_function("COUNTA", min_args=1)
def _fn_counta(args: list[CellValue]) -> int:
    return sum(1 for a in args if a is not None and str(a).strip() != "")


@register_function("MIN", min_args=1)
def _fn_min(args: list[CellValue]) -> float:
    nums = numeric_items(args)
    if not nums:
        raise FormulaError(ERROR_GENERIC)
    return min(nums)


@register_function("MAX", min_args=1)
def _fn_max(args: list[CellValue]) -> float:
    nums = numeric_items(args)
    if not nums:
        raise FormulaError(ERROR_GENERIC)
    return max(nums)


@register_function("MEDIAN", min_args=1)
def _fn_median(args: list[CellValue]) -> float:
    nums = numeric_items(args)
    if not nums:
        raise FormulaError(ERROR_GENERIC)
    return float(statistics.median(nums))


@register_function("STDEV", min_args=1)
def _fn_stdev(args: list[CellValue]) -> float:
    nums = numeric_items(args)
    if len(nums) < 2:
        raise FormulaError(ERROR_DIV0)
    return float(statistics.stdev(nums))


@register_function("PRODUCT", min_args=1)
def _fn_product(args: list[CellValue]) -> float:
    nums = numeric_items(args)
    if not nums:
        raise FormulaError(ERROR_GENERIC)
    return math.prod(nums)


@register_function("ABS", min_args=1, max_args=1)
def _fn_abs(args: list[CellValue]) -> float:
    return abs(to_number(args[0]))


@register_function("SQRT", min_args=1, max_args=1)
def _fn_sqrt(args: list[CellValue]) -> float:
    x = to_number(args[0])
    if x < 0:
        raise FormulaError(ERROR_GENERIC)
    return math.sqrt(x)


@register_function("ROUND", min_args=1, max_args=2)
def _fn_round(args: list[CellValue]) -> float:
    digits = int(to_number(args[1])) if len(args) == 2 else 0
    return round(to_number(args[0]), digits)


@register_function("FLOOR", min_args=1, max_args=1)
def _fn_floor(args: list[CellValue]) -> int:
    return math.floor(to_number(args[0]))


@register_function("CEIL", min_args=1, max_args=1)
def _fn_ceil(args: list[CellValue]) -> int:
    return math.ceil(to_number(args[0]))


@register_function("MOD", min_args=2, max_args=2)
def _fn_mod(args: list[CellValue]) -> float:
    b = to_number(args[1])
    if b == 0.0:
        raise FormulaError(ERROR_DIV0)
    return to_number(args[0]) % b


@register_function("POW", min_args=2, max_args=2)
def _fn_pow(args: list[CellValue]) -> float:
    return math.pow(to_number(args[0]), to_number(args[1]))


@register_function("PI", min_args=0, max_args=0)
def _fn_pi(_args: list[CellValue]) -> float:
    return math.pi


@register_function("AND", min_args=1)
def _fn_and(args: list[CellValue]) -> bool:
    return all(to_bool(a) for a in args)


@register_function("OR", min_args=1)
def _fn_or(args: list[CellValue]) -> bool:
    return any(to_bool(a) for a in args)


@register_function("NOT", min_args=1, max_args=1)
def _fn_not(args: list[CellValue]) -> bool:
    return not to_bool(args[0])


@register_function("LEN", min_args=1, max_args=1)
def _fn_len(args: list[CellValue]) -> int:
    return len("" if args[0] is None else str(args[0]))


@register_function("UPPER", min_args=1, max_args=1)
def _fn_upper(args: list[CellValue]) -> str:
    return ("" if args[0] is None else str(args[0])).upper()


@register_function("LOWER", min_args=1, max_args=1)
def _fn_lower(args: list[CellValue]) -> str:
    return ("" if args[0] is None else str(args[0])).lower()


@register_function("TRIM", min_args=1, max_args=1)
def _fn_trim(args: list[CellValue]) -> str:
    return " ".join(("" if args[0] is None else str(args[0])).split())


@register_function("LEFT", min_args=1, max_args=2)
def _fn_left(args: list[CellValue]) -> str:
    text = "" if args[0] is None else str(args[0])
    count = int(to_number(args[1])) if len(args) == 2 else 1
    if count < 0:
        raise FormulaError(ERROR_GENERIC)
    return text[:count]


@register_function("RIGHT", min_args=1, max_args=2)
def _fn_right(args: list[CellValue]) -> str:
    text = "" if args[0] is None else str(args[0])
    count = int(to_number(args[1])) if len(args) == 2 else 1
    if count < 0:
        raise FormulaError(ERROR_GENERIC)
    return text[-count:] if count > 0 else ""


@register_function("CONCAT", min_args=1)
def _fn_concat(args: list[CellValue]) -> str:
    return "".join("" if a is None else str(a) for a in args)


def call_function(name: str, arg_count: int, flat_args: list[CellValue]) -> CellValue:
    """Validate arity against the function registry and invoke the handler."""
    spec = FUNCTIONS.get(name.upper())
    if spec is None:
        raise FormulaError(ERROR_NAME)
    if arg_count < spec.min_args or (spec.max_args is not None and arg_count > spec.max_args):
        raise FormulaError(ERROR_GENERIC)
    return spec.fn(flat_args)


def evaluate_legacy_command(command: str, numeric_operands: list[float]) -> float | str:
    """Evaluate a bare legacy statistical command over numeric values."""
    cmd = command.strip().lower()
    if cmd == "count":
        return len(numeric_operands)
    if not numeric_operands:
        raise FormulaError(ERROR_DIV0 if cmd in ("avg", "average") else ERROR_GENERIC)
    spec = FUNCTIONS.get(cmd.upper())
    if spec is None:
        raise FormulaError(ERROR_NAME)
    return spec.fn(list(numeric_operands))  # type: ignore[return-value]


def eval_compare(op: str, left: CellValue, right: CellValue) -> bool:
    """Compare two scalar cell values using spreadsheet numeric-first coercion."""
    try:
        a: float | str = to_number(left)
        b: float | str = to_number(right)
    except FormulaError:
        a = "" if left is None else str(left)
        b = "" if right is None else str(right)
    if op in ("=", "=="):
        return a == b
    if op == "<>":
        return a != b
    if op == "<":
        return a < b  # type: ignore[operator]
    if op == "<=":
        return a <= b  # type: ignore[operator]
    if op == ">":
        return a > b  # type: ignore[operator]
    return a >= b  # type: ignore[operator]
