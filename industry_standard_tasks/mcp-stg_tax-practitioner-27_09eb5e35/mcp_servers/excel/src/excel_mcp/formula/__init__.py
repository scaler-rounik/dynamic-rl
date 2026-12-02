"""A compact Excel-formula evaluator used to keep cached cell values in step with the UI.

The UI evaluates formulas in the browser and stores the *computed result* next to the
formula text through ``POST /api/cells/batch``. To write the same row the UI would have
written, the MCP server evaluates the formula itself. The supported function set is the
everyday subset (see ``functions.SUPPORTED``); anything else raises
``UnsupportedFormula`` so callers can refuse to guess a value.
"""

from excel_mcp.formula.engine import (
    EvalContext,
    FormulaError,
    FormulaSyntaxError,
    RangeValue,
    UnsupportedFormula,
    evaluate,
    extract_references,
    parse_formula,
    rewrite_for_insert,
)

__all__ = [
    "EvalContext",
    "FormulaError",
    "FormulaSyntaxError",
    "RangeValue",
    "UnsupportedFormula",
    "evaluate",
    "extract_references",
    "parse_formula",
    "rewrite_for_insert",
]
