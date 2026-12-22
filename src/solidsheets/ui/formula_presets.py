"""Context-aware fx presets, function descriptions, and read-only live formula preview."""

from __future__ import annotations

from dataclasses import dataclass

from solidsheets.core.cell import CellValue
from solidsheets.core.document import Document
from solidsheets.core.formula import FormulaEngine
from solidsheets.core.selection import Rect, cell_to_a1
from solidsheets.core.sheet import Sheet


@dataclass(frozen=True, slots=True)
class FxPreset:
    """One actionable formula preset with category, syntax, description, and optional target cell."""

    name: str
    category: str  # "quick" | "math" | "stats" | "logic" | "text"
    formula: str
    description: str
    target_row: int | None = None
    target_col: int | None = None


FUNCTION_PURPOSES: dict[str, tuple[str, str]] = {
    "SUM": ("stats", "Adds all numbers in the selected range or arguments."),
    "AVERAGE": ("stats", "Arithmetic mean of numeric values."),
    "AVG": ("stats", "Alias for AVERAGE (arithmetic mean)."),
    "COUNT": ("stats", "Counts how many cells contain numbers."),
    "COUNTA": ("stats", "Counts non-empty cells (numbers or text)."),
    "MIN": ("stats", "Smallest number in the range."),
    "MAX": ("stats", "Largest number in the range."),
    "MEDIAN": ("stats", "Middle value of sorted numeric cells."),
    "STDEV": ("stats", "Sample standard deviation of numbers."),
    "PRODUCT": ("math", "Multiplies all numbers in the range."),
    "ABS": ("math", "Absolute (non-negative) value of a number."),
    "SQRT": ("math", "Square root of a non-negative number."),
    "ROUND": ("math", "Rounds a number to the specified decimal digits."),
    "FLOOR": ("math", "Rounds down to the nearest integer."),
    "CEIL": ("math", "Rounds up to the nearest integer."),
    "MOD": ("math", "Remainder after division."),
    "POW": ("math", "Raises a number to a power."),
    "PI": ("math", "Returns the constant pi (3.14159...)."),
    "IF": ("logic", "Returns one value if condition is true, another if false."),
    "IFERROR": ("logic", "Returns a fallback value when a formula errors."),
    "AND": ("logic", "TRUE only if every argument is true."),
    "OR": ("logic", "TRUE if at least one argument is true."),
    "NOT": ("logic", "Reverses a boolean value."),
    "VLOOKUP": ("logic", "Finds a value in the first column and returns another column."),
    "LEN": ("text", "Number of characters in text."),
    "UPPER": ("text", "Converts text to uppercase."),
    "LOWER": ("text", "Converts text to lowercase."),
    "TRIM": ("text", "Removes extra spaces around and inside text."),
    "LEFT": ("text", "Returns the first N characters of text."),
    "RIGHT": ("text", "Returns the last N characters of text."),
    "CONCAT": ("text", "Joins multiple text strings or cells together."),
    "TODAY": ("math", "Current local date string."),
}

FUNCTION_PURPOSES_TR: dict[str, str] = {
    "SUM": "Seçili aralıktaki veya argümanlardaki tüm sayıları toplar.",
    "AVERAGE": "Sayıların aritmetik ortalamasını alır.",
    "AVG": "AVERAGE ile aynı (aritmetik ortalama).",
    "COUNT": "Sayı içeren hücrelerin adedini sayar.",
    "COUNTA": "Boş olmayan (sayı veya metin) hücreleri sayar.",
    "MIN": "Aralıktaki en küçük sayıyı döndürür.",
    "MAX": "Aralıktaki en büyük sayıyı döndürür.",
    "MEDIAN": "Sıralı sayıların ortanca değerini bulur.",
    "STDEV": "Örneklem standart sapmasını hesaplar.",
    "PRODUCT": "Aralıktaki tüm sayıları çarpar.",
    "ABS": "Sayının mutlak değerini verir.",
    "SQRT": "Negatif olmayan sayının karekökünü alır.",
    "ROUND": "Sayıyı belirtilen ondalık basamağa yuvarlar.",
    "FLOOR": "Aşağı doğru tam sayıya yuvarlar.",
    "CEIL": "Yukarı doğru tam sayıya yuvarlar.",
    "MOD": "Bölme işleminden kalanı döndürür.",
    "POW": "Bir sayının üssünü alır.",
    "PI": "Pi sabitini (3,14159...) döndürür.",
    "IF": "Koşul doğruysa ilk değeri, değilse ikinci değeri verir.",
    "IFERROR": "Formül hata üretirse alternatif değer gösterir.",
    "AND": "Tüm koşullar doğruysa TRUE döndürür.",
    "OR": "Koşullardan en az biri doğruysa TRUE döndürür.",
    "NOT": "Mantıksal değeri tersine çevirir.",
    "VLOOKUP": "Tablonun ilk sütununda arar, eşleşen satırdan sütun getirir.",
    "LEN": "Metindeki karakter sayısını verir.",
    "UPPER": "Metni tamamen BÜYÜK HARFE çevirir.",
    "LOWER": "Metni tamamen küçük harfe çevirir.",
    "TRIM": "Başta, sonda ve aradaki fazla boşlukları temizler.",
    "LEFT": "Metnin başından N karakter alır.",
    "RIGHT": "Metnin sonundan N karakter alır.",
    "CONCAT": "Metinleri veya hücreleri birleştirir.",
    "TODAY": "Günün tarihini döndürür.",
}


def describe_function(name: str, lang_tag: str = "en") -> str:
    """Return a concise localized purpose summary for a formula function."""
    up = name.upper()
    if lang_tag.startswith("tr") and up in FUNCTION_PURPOSES_TR:
        return FUNCTION_PURPOSES_TR[up]
    pair = FUNCTION_PURPOSES.get(up)
    return pair[1] if pair is not None else ""


def _is_num(val: object) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def detect_numeric_range(
    sheet: Sheet, rect: Rect | None, cur_r: int, cur_c: int
) -> tuple[str | None, int | None, int | None]:
    """Return `(a1_range, target_row, target_col)` for selected or neighboring numeric cells."""
    if rect is not None and rect.cell_count > 1:
        norm = rect.normalized()
        has_num = any(
            _is_num(sheet.value_at(r, c))
            for r in range(norm.top, min(norm.bottom + 1, norm.top + 120))
            for c in range(norm.left, min(norm.right + 1, norm.left + 24))
        )
        if has_num:
            ref = f"{cell_to_a1(norm.top, norm.left)}:{cell_to_a1(norm.bottom, norm.right)}"
            below_r = norm.bottom + 1
            if not sheet.raw_at(below_r, norm.left):
                return ref, below_r, norm.left
            return ref, None, None

    r = cur_r - 1
    while r >= 0 and _is_num(sheet.value_at(r, cur_c)):
        r -= 1
    if r + 1 < cur_r:
        return f"{cell_to_a1(r + 1, cur_c)}:{cell_to_a1(cur_r - 1, cur_c)}", None, None

    c = cur_c - 1
    while c >= 0 and _is_num(sheet.value_at(cur_r, c)):
        c -= 1
    if c + 1 < cur_c:
        return f"{cell_to_a1(cur_r, c + 1)}:{cell_to_a1(cur_r, cur_c - 1)}", None, None

    return None, None, None


def preview_formula(
    doc: Document, sheet_index: int, formula: str, target_coord: tuple[int, int] = (0, 0)
) -> str:
    """Safely evaluate `formula` against a read-only document engine without mutating cells."""
    _ = target_coord
    if not formula.startswith("="):
        return ""
    idx = max(0, min(len(doc.sheets) - 1, sheet_index))
    engine = FormulaEngine.for_document(doc)
    val: CellValue = engine.evaluate_expression(formula, sheet_name=doc.sheets[idx].name)
    if isinstance(val, float):
        return f"{val:g}"
    if isinstance(val, bool):
        return "TRUE" if val else "FALSE"
    return "" if val is None else str(val)


def build_fx_presets(
    doc: Document,
    sheet_index: int,
    rect: Rect | None,
    cur_r: int,
    cur_c: int,
    lang_tag: str = "en",
) -> list[FxPreset]:
    """Build categorized, context-aware presets tailored to the active selection and cells."""
    sheet = doc.sheets[max(0, min(len(doc.sheets) - 1, sheet_index))]
    ref, tr_r, tr_c = detect_numeric_range(sheet, rect, cur_r, cur_c)
    range_arg = ref or "A1:A10"
    cur_ref = cell_to_a1(cur_r, cur_c)
    sample_num_ref = ref.split(":")[0] if ref else (cur_ref if _is_num(sheet.value_at(cur_r, cur_c)) else "A1")

    presets: list[FxPreset] = []
    for fn in ("SUM", "AVERAGE", "COUNT", "COUNTA", "MIN", "MAX", "MEDIAN", "STDEV", "PRODUCT"):
        presets.append(
            FxPreset(
                name=fn,
                category="quick" if fn in ("SUM", "AVERAGE", "COUNT", "MIN", "MAX", "MEDIAN") else "stats",
                formula=f"={fn}({range_arg})",
                description=describe_function(fn, lang_tag),
                target_row=tr_r if ref else None,
                target_col=tr_c if ref else None,
            )
        )

    templates = [
        ("ROUND", "math", f"=ROUND({sample_num_ref}, 2)"),
        ("ABS", "math", f"=ABS({sample_num_ref})"),
        ("SQRT", "math", f"=SQRT({sample_num_ref})"),
        ("POW", "math", f"=POW({sample_num_ref}, 2)"),
        ("IF", "logic", f'=IF({sample_num_ref}>0, "Yes", "No")'),
        ("IFERROR", "logic", f"=IFERROR({sample_num_ref}/1, 0)"),
        ("VLOOKUP", "logic", "=VLOOKUP(A1, A2:C10, 2, FALSE)"),
        ("AND", "logic", f"=AND({sample_num_ref}>0, {cur_ref}<>0)"),
        ("OR", "logic", f"=OR({sample_num_ref}>0, {cur_ref}=0)"),
        ("CONCAT", "text", '=CONCAT(A1, " ", B1)'),
        ("LEN", "text", f"=LEN({cur_ref})"),
        ("UPPER", "text", f"=UPPER({cur_ref})"),
        ("TRIM", "text", f"=TRIM({cur_ref})"),
    ]
    for fn, cat, expr in templates:
        presets.append(FxPreset(name=fn, category=cat, formula=expr, description=describe_function(fn, lang_tag)))
    return presets
