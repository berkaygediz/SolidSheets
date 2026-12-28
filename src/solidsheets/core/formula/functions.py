"""Function registry with arity and type checks for SolidSheets formulas."""

from __future__ import annotations

import calendar
import datetime
import math
import statistics
from collections.abc import Callable
from dataclasses import dataclass

from unified_libs.numfmt import format_value as _numfmt_format
from unified_libs.sheet import datetime_to_serial, serial_to_datetime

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


@register_function("CONCAT", min_args=1, aliases=("CONCATENATE",))
def _fn_concat(args: list[CellValue]) -> str:
    return "".join("" if a is None else str(a) for a in args)


@register_function("ROUNDUP", min_args=1, max_args=2)
def _fn_roundup(args: list[CellValue]) -> float:
    x = to_number(args[0])
    d = int(to_number(args[1])) if len(args) == 2 else 0
    factor = 10.0**d
    return (math.ceil(abs(x) * factor) / factor) * (-1.0 if x < 0 else 1.0)


@register_function("ROUNDDOWN", min_args=1, max_args=2)
def _fn_rounddown(args: list[CellValue]) -> float:
    x = to_number(args[0])
    d = int(to_number(args[1])) if len(args) == 2 else 0
    factor = 10.0**d
    return (math.floor(abs(x) * factor) / factor) * (-1.0 if x < 0 else 1.0)


@register_function("INT", min_args=1, max_args=1)
def _fn_int(args: list[CellValue]) -> int:
    return math.floor(to_number(args[0]))


@register_function("TRUNC", min_args=1, max_args=2)
def _fn_trunc(args: list[CellValue]) -> float:
    x = to_number(args[0])
    d = int(to_number(args[1])) if len(args) == 2 else 0
    factor = 10.0**d
    return math.trunc(x * factor) / factor


@register_function("SIGN", min_args=1, max_args=1)
def _fn_sign(args: list[CellValue]) -> int:
    x = to_number(args[0])
    return 1 if x > 0 else (-1 if x < 0 else 0)


@register_function("EXP", min_args=1, max_args=1)
def _fn_exp(args: list[CellValue]) -> float:
    return math.exp(to_number(args[0]))


@register_function("LN", min_args=1, max_args=1)
def _fn_ln(args: list[CellValue]) -> float:
    x = to_number(args[0])
    if x <= 0:
        raise FormulaError("#NUM!")
    return math.log(x)


@register_function("LOG", min_args=1, max_args=2)
def _fn_log(args: list[CellValue]) -> float:
    x = to_number(args[0])
    base = to_number(args[1]) if len(args) == 2 else 10.0
    if x <= 0 or base <= 0 or base == 1.0:
        raise FormulaError("#NUM!")
    return math.log(x, base)


@register_function("LOG10", min_args=1, max_args=1)
def _fn_log10(args: list[CellValue]) -> float:
    x = to_number(args[0])
    if x <= 0:
        raise FormulaError("#NUM!")
    return math.log10(x)


@register_function("SIN", min_args=1, max_args=1)
def _fn_sin(args: list[CellValue]) -> float:
    return math.sin(to_number(args[0]))


@register_function("COS", min_args=1, max_args=1)
def _fn_cos(args: list[CellValue]) -> float:
    return math.cos(to_number(args[0]))


@register_function("TAN", min_args=1, max_args=1)
def _fn_tan(args: list[CellValue]) -> float:
    return math.tan(to_number(args[0]))


@register_function("DEGREES", min_args=1, max_args=1)
def _fn_degrees(args: list[CellValue]) -> float:
    return math.degrees(to_number(args[0]))


@register_function("RADIANS", min_args=1, max_args=1)
def _fn_radians(args: list[CellValue]) -> float:
    return math.radians(to_number(args[0]))


@register_function("FACT", min_args=1, max_args=1)
def _fn_fact(args: list[CellValue]) -> int:
    n = int(to_number(args[0]))
    if n < 0 or n > 170:
        raise FormulaError("#NUM!")
    return math.factorial(n)


@register_function("GCD", min_args=1)
def _fn_gcd(args: list[CellValue]) -> int:
    nums = [int(x) for x in numeric_items(args)]
    if not nums or any(n < 0 for n in nums):
        raise FormulaError("#NUM!")
    return math.gcd(*nums)


@register_function("LCM", min_args=1)
def _fn_lcm(args: list[CellValue]) -> int:
    nums = [int(x) for x in numeric_items(args)]
    if not nums or any(n < 0 for n in nums):
        raise FormulaError("#NUM!")
    return math.lcm(*nums)


@register_function("SUMSQ", min_args=1)
def _fn_sumsq(args: list[CellValue]) -> float:
    return sum(x * x for x in numeric_items(args))


@register_function("STDEVP", min_args=1, aliases=("STDEV.P",))
def _fn_stdevp(args: list[CellValue]) -> float:
    nums = numeric_items(args)
    if not nums:
        raise FormulaError(ERROR_DIV0)
    return float(statistics.pstdev(nums))


@register_function("VAR", min_args=1, aliases=("VAR.S",))
def _fn_var(args: list[CellValue]) -> float:
    nums = numeric_items(args)
    if len(nums) < 2:
        raise FormulaError(ERROR_DIV0)
    return float(statistics.variance(nums))


@register_function("VARP", min_args=1, aliases=("VAR.P",))
def _fn_varp(args: list[CellValue]) -> float:
    nums = numeric_items(args)
    if not nums:
        raise FormulaError(ERROR_DIV0)
    return float(statistics.pvariance(nums))


@register_function("GEOMEAN", min_args=1)
def _fn_geomean(args: list[CellValue]) -> float:
    nums = numeric_items(args)
    if not nums or any(x <= 0 for x in nums):
        raise FormulaError("#NUM!")
    return float(statistics.geometric_mean(nums))


@register_function("HARMEAN", min_args=1)
def _fn_harmean(args: list[CellValue]) -> float:
    nums = numeric_items(args)
    if not nums or any(x <= 0 for x in nums):
        raise FormulaError("#NUM!")
    return float(statistics.harmonic_mean(nums))


@register_function("AVEDEV", min_args=1)
def _fn_avedev(args: list[CellValue]) -> float:
    nums = numeric_items(args)
    if not nums:
        raise FormulaError("#NUM!")
    m = sum(nums) / len(nums)
    return sum(abs(x - m) for x in nums) / len(nums)


@register_function("TEXT", min_args=2, max_args=2)
def _fn_text(args: list[CellValue]) -> str:
    fmt = "" if args[1] is None else str(args[1])
    return _numfmt_format(args[0], fmt)


@register_function("MID", min_args=3, max_args=3)
def _fn_mid(args: list[CellValue]) -> str:
    text = "" if args[0] is None else str(args[0])
    start = int(to_number(args[1]))
    count = int(to_number(args[2]))
    if start < 1 or count < 0:
        raise FormulaError(ERROR_GENERIC)
    return text[start - 1 : start - 1 + count]


@register_function("FIND", min_args=2, max_args=3)
def _fn_find(args: list[CellValue]) -> int:
    needle = "" if args[0] is None else str(args[0])
    haystack = "" if args[1] is None else str(args[1])
    start = int(to_number(args[2])) if len(args) == 3 else 1
    if start < 1:
        raise FormulaError(ERROR_GENERIC)
    pos = haystack.find(needle, start - 1)
    if pos < 0:
        raise FormulaError(ERROR_GENERIC)
    return pos + 1


@register_function("SEARCH", min_args=2, max_args=3)
def _fn_search(args: list[CellValue]) -> int:
    needle = ("" if args[0] is None else str(args[0])).lower()
    haystack = ("" if args[1] is None else str(args[1])).lower()
    start = int(to_number(args[2])) if len(args) == 3 else 1
    if start < 1:
        raise FormulaError(ERROR_GENERIC)
    pos = haystack.find(needle, start - 1)
    if pos < 0:
        raise FormulaError(ERROR_GENERIC)
    return pos + 1


@register_function("SUBSTITUTE", min_args=3, max_args=4)
def _fn_substitute(args: list[CellValue]) -> str:
    text = "" if args[0] is None else str(args[0])
    old = "" if args[1] is None else str(args[1])
    new = "" if args[2] is None else str(args[2])
    if not old:
        return text
    if len(args) == 4:
        inst = int(to_number(args[3]))
        if inst < 1:
            raise FormulaError(ERROR_GENERIC)
        parts = text.split(old)
        if inst >= len(parts):
            return text
        return old.join(parts[:inst]) + new + old.join(parts[inst:])
    return text.replace(old, new)


@register_function("REPLACE", min_args=4, max_args=4)
def _fn_replace(args: list[CellValue]) -> str:
    text = "" if args[0] is None else str(args[0])
    start = int(to_number(args[1]))
    count = int(to_number(args[2]))
    new = "" if args[3] is None else str(args[3])
    if start < 1 or count < 0:
        raise FormulaError(ERROR_GENERIC)
    return text[: start - 1] + new + text[start - 1 + count :]


@register_function("REPT", min_args=2, max_args=2)
def _fn_rept(args: list[CellValue]) -> str:
    text = "" if args[0] is None else str(args[0])
    times = int(to_number(args[1]))
    if times < 0:
        raise FormulaError(ERROR_GENERIC)
    return text * times


@register_function("PROPER", min_args=1, max_args=1)
def _fn_proper(args: list[CellValue]) -> str:
    return ("" if args[0] is None else str(args[0])).title()


@register_function("EXACT", min_args=2, max_args=2)
def _fn_exact(args: list[CellValue]) -> bool:
    return ("" if args[0] is None else str(args[0])) == (
        "" if args[1] is None else str(args[1])
    )


@register_function("VALUE", min_args=1, max_args=1)
def _fn_value(args: list[CellValue]) -> float:
    return to_number(args[0])


@register_function("TEXTJOIN", min_args=3)
def _fn_textjoin(args: list[CellValue]) -> str:
    delim = "" if args[0] is None else str(args[0])
    ignore_empty = to_bool(args[1])
    parts = [
        "" if a is None else str(a)
        for a in args[2:]
        if not (ignore_empty and (a is None or str(a) == ""))
    ]
    return delim.join(parts)


@register_function("CHAR", min_args=1, max_args=1)
def _fn_char(args: list[CellValue]) -> str:
    code = int(to_number(args[0]))
    if not 1 <= code <= 255:
        raise FormulaError(ERROR_GENERIC)
    return chr(code)


@register_function("CODE", min_args=1, max_args=1)
def _fn_code(args: list[CellValue]) -> int:
    text = "" if args[0] is None else str(args[0])
    if not text:
        raise FormulaError(ERROR_GENERIC)
    return ord(text[0])


@register_function("CLEAN", min_args=1, max_args=1)
def _fn_clean(args: list[CellValue]) -> str:
    text = "" if args[0] is None else str(args[0])
    return "".join(ch for ch in text if ord(ch) >= 32)


@register_function("DATE", min_args=3, max_args=3)
def _fn_date(args: list[CellValue]) -> float:
    y = int(to_number(args[0]))
    m = int(to_number(args[1]))
    d = int(to_number(args[2]))
    if 0 <= y < 1900:
        y += 1900
    base = datetime.date(y, 1, 1)
    total_months = (m - 1)
    ny = base.year + total_months // 12
    nm = (total_months % 12) + 1
    dt = datetime.date(ny, nm, 1) + datetime.timedelta(days=d - 1)
    return datetime_to_serial(dt)


@register_function("TODAY", min_args=0, max_args=0)
def _fn_today(_args: list[CellValue]) -> float:
    return datetime_to_serial(datetime.date.today())


@register_function("NOW", min_args=0, max_args=0)
def _fn_now(_args: list[CellValue]) -> float:
    return datetime_to_serial(datetime.datetime.now())


@register_function("YEAR", min_args=1, max_args=1)
def _fn_year(args: list[CellValue]) -> int:
    return serial_to_datetime(to_number(args[0])).year


@register_function("MONTH", min_args=1, max_args=1)
def _fn_month(args: list[CellValue]) -> int:
    return serial_to_datetime(to_number(args[0])).month


@register_function("DAY", min_args=1, max_args=1)
def _fn_day(args: list[CellValue]) -> int:
    return serial_to_datetime(to_number(args[0])).day


@register_function("HOUR", min_args=1, max_args=1)
def _fn_hour(args: list[CellValue]) -> int:
    return serial_to_datetime(to_number(args[0])).hour


@register_function("MINUTE", min_args=1, max_args=1)
def _fn_minute(args: list[CellValue]) -> int:
    return serial_to_datetime(to_number(args[0])).minute


@register_function("SECOND", min_args=1, max_args=1)
def _fn_second(args: list[CellValue]) -> int:
    return serial_to_datetime(to_number(args[0])).second


@register_function("WEEKDAY", min_args=1, max_args=2)
def _fn_weekday(args: list[CellValue]) -> int:
    dt = serial_to_datetime(to_number(args[0]))
    ret_type = int(to_number(args[1])) if len(args) == 2 else 1
    if ret_type == 2:
        return dt.weekday() + 1  # Mon=1..Sun=7
    if ret_type == 3:
        return dt.weekday()  # Mon=0..Sun=6
    return ((dt.weekday() + 1) % 7) + 1  # Sun=1..Sat=7


@register_function("EDATE", min_args=2, max_args=2)
def _fn_edate(args: list[CellValue]) -> float:
    dt = serial_to_datetime(to_number(args[0])).date()
    months = int(to_number(args[1]))
    total = (dt.year * 12 + (dt.month - 1)) + months
    ny, nm = total // 12, (total % 12) + 1
    day = min(dt.day, calendar.monthrange(ny, nm)[1])
    return datetime_to_serial(datetime.date(ny, nm, day))


@register_function("EOMONTH", min_args=2, max_args=2)
def _fn_eomonth(args: list[CellValue]) -> float:
    dt = serial_to_datetime(to_number(args[0])).date()
    months = int(to_number(args[1]))
    total = (dt.year * 12 + (dt.month - 1)) + months
    ny, nm = total // 12, (total % 12) + 1
    last_day = calendar.monthrange(ny, nm)[1]
    return datetime_to_serial(datetime.date(ny, nm, last_day))


@register_function("DAYS", min_args=2, max_args=2)
def _fn_days(args: list[CellValue]) -> float:
    return to_number(args[0]) - to_number(args[1])


@register_function("PMT", min_args=3, max_args=5)
def _fn_pmt(args: list[CellValue]) -> float:
    rate = to_number(args[0])
    nper = to_number(args[1])
    pv = to_number(args[2])
    fv = to_number(args[3]) if len(args) >= 4 else 0.0
    pmt_type = int(to_number(args[4])) if len(args) >= 5 else 0
    if nper == 0:
        raise FormulaError(ERROR_DIV0)
    if rate == 0:
        return -(pv + fv) / nper
    pvif = (1.0 + rate) ** nper
    pmt = rate / (pvif - 1.0) * -(pv * pvif + fv)
    if pmt_type == 1:
        pmt /= 1.0 + rate
    return pmt


@register_function("FV", min_args=3, max_args=5)
def _fn_fv(args: list[CellValue]) -> float:
    rate = to_number(args[0])
    nper = to_number(args[1])
    pmt = to_number(args[2])
    pv = to_number(args[3]) if len(args) >= 4 else 0.0
    pmt_type = int(to_number(args[4])) if len(args) >= 5 else 0
    if rate == 0:
        return -(pv + pmt * nper)
    factor = (1.0 + rate) ** nper
    return -(pv * factor + pmt * (1.0 + rate * pmt_type) * (factor - 1.0) / rate)


@register_function("PV", min_args=3, max_args=5)
def _fn_pv(args: list[CellValue]) -> float:
    rate = to_number(args[0])
    nper = to_number(args[1])
    pmt = to_number(args[2])
    fv = to_number(args[3]) if len(args) >= 4 else 0.0
    pmt_type = int(to_number(args[4])) if len(args) >= 5 else 0
    if rate == 0:
        return -(fv + pmt * nper)
    factor = (1.0 + rate) ** nper
    return -(fv + pmt * (1.0 + rate * pmt_type) * (factor - 1.0) / rate) / factor


@register_function("NPV", min_args=2)
def _fn_npv(args: list[CellValue]) -> float:
    rate = to_number(args[0])
    flows = numeric_items(args[1:])
    return sum(cf / ((1.0 + rate) ** (i + 1)) for i, cf in enumerate(flows))


@register_function("SLN", min_args=3, max_args=3)
def _fn_sln(args: list[CellValue]) -> float:
    life = to_number(args[2])
    if life == 0:
        raise FormulaError(ERROR_DIV0)
    return (to_number(args[0]) - to_number(args[1])) / life


@register_function("XOR", min_args=1)
def _fn_xor(args: list[CellValue]) -> bool:
    return (sum(1 for a in args if to_bool(a)) % 2) == 1


@register_function("ISBLANK", min_args=1, max_args=1)
def _fn_isblank(args: list[CellValue]) -> bool:
    return args[0] is None or args[0] == ""


@register_function("ISNUMBER", min_args=1, max_args=1)
def _fn_isnumber(args: list[CellValue]) -> bool:
    return isinstance(args[0], (int, float)) and not isinstance(args[0], bool)


@register_function("ISTEXT", min_args=1, max_args=1)
def _fn_istext(args: list[CellValue]) -> bool:
    return isinstance(args[0], str) and not args[0].startswith("#")


@register_function("ISERROR", min_args=1, max_args=1)
def _fn_iserror(args: list[CellValue]) -> bool:
    return isinstance(args[0], str) and args[0].startswith("#")


@register_function("ISNA", min_args=1, max_args=1)
def _fn_isna(args: list[CellValue]) -> bool:
    return args[0] == "#N/A"


@register_function("ISLOGICAL", min_args=1, max_args=1)
def _fn_islogical(args: list[CellValue]) -> bool:
    return isinstance(args[0], bool)


@register_function("ISEVEN", min_args=1, max_args=1)
def _fn_iseven(args: list[CellValue]) -> bool:
    return (int(math.trunc(to_number(args[0]))) % 2) == 0


@register_function("ISODD", min_args=1, max_args=1)
def _fn_isodd(args: list[CellValue]) -> bool:
    return (int(math.trunc(to_number(args[0]))) % 2) != 0


@register_function("MROUND", min_args=2, max_args=2)
def _fn_mround(args: list[CellValue]) -> float:
    num = to_number(args[0])
    mult = to_number(args[1])
    if mult == 0.0:
        return 0.0
    if (num > 0 > mult) or (num < 0 < mult):
        raise FormulaError("#NUM!")
    return round(num / mult) * mult


@register_function("CEILING", min_args=2, max_args=2, aliases=("CEILING.MATH",))
def _fn_ceiling(args: list[CellValue]) -> float:
    num = to_number(args[0])
    sig = to_number(args[1])
    if sig == 0.0:
        return 0.0
    return math.ceil(num / sig) * sig


@register_function("COMBIN", min_args=2, max_args=2)
def _fn_combin(args: list[CellValue]) -> int:
    n = int(to_number(args[0]))
    k = int(to_number(args[1]))
    if n < 0 or k < 0 or k > n:
        raise FormulaError("#NUM!")
    return math.comb(n, k)


@register_function("PERMUT", min_args=2, max_args=2)
def _fn_permut(args: list[CellValue]) -> int:
    n = int(to_number(args[0]))
    k = int(to_number(args[1]))
    if n < 0 or k < 0 or k > n:
        raise FormulaError("#NUM!")
    return math.perm(n, k)


@register_function("ASIN", min_args=1, max_args=1)
def _fn_asin(args: list[CellValue]) -> float:
    x = to_number(args[0])
    if not -1.0 <= x <= 1.0:
        raise FormulaError("#NUM!")
    return math.asin(x)


@register_function("ACOS", min_args=1, max_args=1)
def _fn_acos(args: list[CellValue]) -> float:
    x = to_number(args[0])
    if not -1.0 <= x <= 1.0:
        raise FormulaError("#NUM!")
    return math.acos(x)


@register_function("ATAN", min_args=1, max_args=1)
def _fn_atan(args: list[CellValue]) -> float:
    return math.atan(to_number(args[0]))


@register_function("ATAN2", min_args=2, max_args=2)
def _fn_atan2(args: list[CellValue]) -> float:
    # Spreadsheet ATAN2 takes (x_num, y_num), opposite to math.atan2(y, x).
    x = to_number(args[0])
    y = to_number(args[1])
    if x == 0.0 and y == 0.0:
        raise FormulaError(ERROR_DIV0)
    return math.atan2(y, x)


@register_function("SINH", min_args=1, max_args=1)
def _fn_sinh(args: list[CellValue]) -> float:
    return math.sinh(to_number(args[0]))


@register_function("COSH", min_args=1, max_args=1)
def _fn_cosh(args: list[CellValue]) -> float:
    return math.cosh(to_number(args[0]))


@register_function("TANH", min_args=1, max_args=1)
def _fn_tanh(args: list[CellValue]) -> float:
    return math.tanh(to_number(args[0]))


@register_function("EVEN", min_args=1, max_args=1)
def _fn_even(args: list[CellValue]) -> int:
    x = to_number(args[0])
    if x == 0:
        return 0
    up = math.ceil(abs(x))
    if up % 2 != 0:
        up += 1
    return -up if x < 0 else up


@register_function("ODD", min_args=1, max_args=1)
def _fn_odd(args: list[CellValue]) -> int:
    x = to_number(args[0])
    if x == 0:
        return 1
    up = math.ceil(abs(x))
    if up % 2 == 0:
        up += 1
    return -up if x < 0 else up


@register_function("MODE", min_args=1, aliases=("MODE.SNGL",))
def _fn_mode(args: list[CellValue]) -> float:
    nums = numeric_items(args)
    if not nums:
        raise FormulaError("#N/A")
    counts: dict[float, int] = {}
    for x in nums:
        counts[x] = counts.get(x, 0) + 1
    best_val, best_cnt = max(counts.items(), key=lambda kv: kv[1])
    if best_cnt < 2:
        raise FormulaError("#N/A")
    return best_val


@register_function("NORM.S.DIST", min_args=1, max_args=2, aliases=("NORMSDIST",))
def _fn_norm_s_dist(args: list[CellValue]) -> float:
    z = to_number(args[0])
    cumulative = to_bool(args[1]) if len(args) == 2 else True
    if cumulative:
        return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))
    return math.exp(-0.5 * z * z) / math.sqrt(2.0 * math.pi)


@register_function("NORM.DIST", min_args=4, max_args=4, aliases=("NORMDIST",))
def _fn_norm_dist(args: list[CellValue]) -> float:
    x = to_number(args[0])
    mean = to_number(args[1])
    sd = to_number(args[2])
    cumulative = to_bool(args[3])
    if sd <= 0.0:
        raise FormulaError("#NUM!")
    z = (x - mean) / sd
    if cumulative:
        return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))
    return math.exp(-0.5 * z * z) / (sd * math.sqrt(2.0 * math.pi))


@register_function("IRR", min_args=1)
def _fn_irr(args: list[CellValue]) -> float:
    # Last argument may be an explicit guess if all others are cash flows.
    flows = numeric_items(args)
    if len(flows) < 2:
        raise FormulaError("#NUM!")
    if not (any(v > 0 for v in flows) and any(v < 0 for v in flows)):
        raise FormulaError("#NUM!")
    r = 0.1
    for _ in range(100):
        npv = sum(cf / ((1.0 + r) ** i) for i, cf in enumerate(flows))
        d_npv = sum(-i * cf / ((1.0 + r) ** (i + 1)) for i, cf in enumerate(flows) if i > 0)
        if abs(d_npv) < 1e-14:
            break
        nxt = r - npv / d_npv
        if abs(nxt - r) < 1e-10:
            return nxt
        r = nxt
    return r


@register_function("NPER", min_args=3, max_args=5)
def _fn_nper(args: list[CellValue]) -> float:
    rate = to_number(args[0])
    pmt = to_number(args[1])
    pv = to_number(args[2])
    fv = to_number(args[3]) if len(args) >= 4 else 0.0
    ptype = int(to_number(args[4])) if len(args) >= 5 else 0
    if rate == 0.0:
        if pmt == 0.0:
            raise FormulaError(ERROR_DIV0)
        return -(pv + fv) / pmt
    z = pmt * (1.0 + rate * ptype) / rate
    num = z - fv
    den = pv + z
    if den == 0.0 or (num / den) <= 0.0 or (1.0 + rate) <= 0.0:
        raise FormulaError("#NUM!")
    return math.log(num / den) / math.log(1.0 + rate)


@register_function("EFFECT", min_args=2, max_args=2)
def _fn_effect(args: list[CellValue]) -> float:
    nom = to_number(args[0])
    npery = int(math.trunc(to_number(args[1])))
    if nom <= 0.0 or npery < 1:
        raise FormulaError("#NUM!")
    return (1.0 + nom / npery) ** npery - 1.0


@register_function("NOMINAL", min_args=2, max_args=2)
def _fn_nominal(args: list[CellValue]) -> float:
    eff = to_number(args[0])
    npery = int(math.trunc(to_number(args[1])))
    if eff <= 0.0 or npery < 1:
        raise FormulaError("#NUM!")
    return npery * ((1.0 + eff) ** (1.0 / npery) - 1.0)


@register_function("TIME", min_args=3, max_args=3)
def _fn_time(args: list[CellValue]) -> float:
    h = to_number(args[0])
    m = to_number(args[1])
    s = to_number(args[2])
    total_sec = (h * 3600.0 + m * 60.0 + s) % 86400.0
    return total_sec / 86400.0


@register_function("DATEDIF", min_args=3, max_args=3)
def _fn_datedif(args: list[CellValue]) -> int:
    d1 = serial_to_datetime(to_number(args[0])).date()
    d2 = serial_to_datetime(to_number(args[1])).date()
    if d2 < d1:
        raise FormulaError("#NUM!")
    unit = ("" if args[2] is None else str(args[2])).strip().upper()
    if unit == "D":
        return (d2 - d1).days
    if unit == "M":
        months = (d2.year - d1.year) * 12 + (d2.month - d1.month)
        if d2.day < d1.day:
            months -= 1
        return months
    if unit == "Y":
        years = d2.year - d1.year
        if (d2.month, d2.day) < (d1.month, d1.day):
            years -= 1
        return years
    raise FormulaError("#NUM!")


@register_function("NETWORKDAYS", min_args=2, max_args=2)
def _fn_networkdays(args: list[CellValue]) -> int:
    d1 = serial_to_datetime(to_number(args[0])).date()
    d2 = serial_to_datetime(to_number(args[1])).date()
    sign = 1 if d2 >= d1 else -1
    lo, hi = (d1, d2) if d2 >= d1 else (d2, d1)
    days = (hi - lo).days + 1
    full_weeks, rem = divmod(days, 7)
    count = full_weeks * 5
    start_wd = lo.weekday()
    for i in range(rem):
        if (start_wd + i) % 7 < 5:
            count += 1
    return sign * count


@register_function("ISOWEEKNUM", min_args=1, max_args=1)
def _fn_isoweeknum(args: list[CellValue]) -> int:
    return serial_to_datetime(to_number(args[0])).date().isocalendar().week


@register_function("UNICHAR", min_args=1, max_args=1)
def _fn_unichar(args: list[CellValue]) -> str:
    cp = int(to_number(args[0]))
    if not 1 <= cp <= 0x10FFFF:
        raise FormulaError("#VALUE!")
    return chr(cp)


@register_function("UNICODE", min_args=1, max_args=1)
def _fn_unicode(args: list[CellValue]) -> int:
    txt = "" if args[0] is None else str(args[0])
    if not txt:
        raise FormulaError("#VALUE!")
    return ord(txt[0])


@register_function("CHOOSE", min_args=2)
def _fn_choose(args: list[CellValue]) -> CellValue:
    idx = int(to_number(args[0]))
    if idx < 1 or idx >= len(args):
        raise FormulaError("#VALUE!")
    return args[idx]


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
