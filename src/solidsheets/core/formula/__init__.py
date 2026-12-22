"""Formula engine package: tokenizer, AST parser, function registry, and evaluator."""

from solidsheets.core.formula.errors import (
    ERROR_CIRC,
    ERROR_DIV0,
    ERROR_GENERIC,
    ERROR_NAME,
    ERROR_REF,
    FormulaError,
)
from solidsheets.core.formula.evaluator import FormulaEngine
from solidsheets.core.formula.functions import FUNCTIONS, register_function
from solidsheets.core.formula.parser import parse_formula
from solidsheets.core.formula.tokenizer import Token, tokenize

__all__ = [
    "ERROR_CIRC",
    "ERROR_DIV0",
    "ERROR_GENERIC",
    "ERROR_NAME",
    "ERROR_REF",
    "FUNCTIONS",
    "FormulaEngine",
    "FormulaError",
    "Token",
    "parse_formula",
    "register_function",
    "tokenize",
]
