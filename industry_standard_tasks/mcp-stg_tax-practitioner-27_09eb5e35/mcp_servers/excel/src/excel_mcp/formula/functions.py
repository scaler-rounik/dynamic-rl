"""Function registry and dispatch for the formula evaluator (the everyday Excel subset)."""

from __future__ import annotations

import re

import math
import statistics
from collections.abc import Callable
from typing import Any

from excel_mcp.formula.engine import EvalContext, FormulaError, UnsupportedFormula, evaluate, scalar
from excel_mcp.formula.fn_basic import (
    _agg,
    _proper,
    f_and_or,
    f_average,
    f_case,
    f_ceiling_floor,
    f_concat,
    f_count,
    f_counta,
    f_countblank,
    f_dims,
    f_exact,
    f_find,
    f_is,
    f_left_right,
    f_len,
    f_log,
    f_math1,
    f_mid,
    f_mod,
    f_mround,
    f_n,
    f_not,
    f_power,
    f_rept,
    f_round,
    f_substitute,
    f_sum,
    f_text,
    f_textjoin,
    f_value,
)
from excel_mcp.formula.fn_helpers import NA, VALUE, _int_arg, _truthy
from excel_mcp.formula.fn_lookup import (
    f_date,
    f_datepart,
    f_datevalue,
    f_days,
    f_edate,
    f_ifs,
    f_index,
    f_large_small,
    f_lookup,
    f_match,
    f_now,
    f_rank,
    f_stat,
    f_sumif,
    f_sumproduct,
    f_today,
    f_xlookup,
)

EAGER: dict[str, tuple[Callable[[list[Any], EvalContext], Any], int, int]] = {
    "SUM": (f_sum, 1, 255), "AVERAGE": (f_average, 1, 255),
    "MIN": (_agg(min), 1, 255), "MAX": (_agg(max), 1, 255),
    "PRODUCT": (_agg(lambda xs: math.prod(xs)), 1, 255),
    "COUNT": (f_count, 1, 255), "COUNTA": (f_counta, 1, 255), "COUNTBLANK": (f_countblank, 1, 1),
    "ROUND": (f_round("round"), 1, 2), "ROUNDUP": (f_round("up"), 1, 2), "ROUNDDOWN": (f_round("down"), 1, 2),
    "TRUNC": (f_round("down"), 1, 2), "INT": (f_math1(math.floor), 1, 1),
    "ABS": (f_math1(abs), 1, 1), "SQRT": (f_math1(math.sqrt), 1, 1), "EXP": (f_math1(math.exp), 1, 1),
    "LN": (f_math1(math.log), 1, 1), "LOG10": (f_math1(math.log10), 1, 1), "LOG": (f_log, 1, 2),
    "SIGN": (f_math1(lambda x: (x > 0) - (x < 0)), 1, 1),
    "MOD": (f_mod, 2, 2), "POWER": (f_power, 2, 2), "MROUND": (f_mround, 2, 2),
    "CEILING": (f_ceiling_floor(True), 1, 2), "FLOOR": (f_ceiling_floor(False), 1, 2),
    "AND": (f_and_or(True), 1, 255), "OR": (f_and_or(False), 1, 255), "NOT": (f_not, 1, 1),
    "ISNUMBER": (f_is("number"), 1, 1), "ISTEXT": (f_is("text"), 1, 1), "ISNONTEXT": (f_is("nontext"), 1, 1),
    "ISBLANK": (f_is("blank"), 1, 1), "ISERROR": (f_is("error"), 1, 1), "ISERR": (f_is("err"), 1, 1),
    "ISNA": (f_is("na"), 1, 1), "ISLOGICAL": (f_is("logical"), 1, 1),
    "ISEVEN": (f_is("even"), 1, 1), "ISODD": (f_is("odd"), 1, 1),
    "LEN": (f_len, 1, 1), "LEFT": (f_left_right(True), 1, 2), "RIGHT": (f_left_right(False), 1, 2),
    "MID": (f_mid, 3, 3), "UPPER": (f_case(str.upper), 1, 1), "LOWER": (f_case(str.lower), 1, 1),
    "PROPER": (f_case(_proper), 1, 1), "TRIM": (f_case(lambda s: re.sub(r" {2,}", " ", s.strip())), 1, 1),
    "CONCATENATE": (f_concat, 1, 255), "CONCAT": (f_concat, 1, 255), "TEXTJOIN": (f_textjoin, 3, 255),
    "EXACT": (f_exact, 2, 2), "FIND": (f_find(True), 2, 3), "SEARCH": (f_find(False), 2, 3),
    "SUBSTITUTE": (f_substitute, 3, 4), "REPT": (f_rept, 2, 2), "VALUE": (f_value, 1, 1), "TEXT": (f_text, 2, 2),
    "SUMIF": (f_sumif("sum"), 2, 3), "COUNTIF": (f_sumif("count"), 2, 2), "AVERAGEIF": (f_sumif("avg"), 2, 3),
    "SUMIFS": (f_ifs("sum"), 3, 255), "COUNTIFS": (f_ifs("count"), 2, 255), "AVERAGEIFS": (f_ifs("avg"), 3, 255),
    "MAXIFS": (f_ifs("max"), 3, 255), "MINIFS": (f_ifs("min"), 3, 255),
    "SUMPRODUCT": (f_sumproduct, 1, 255),
    "VLOOKUP": (f_lookup(True), 3, 4), "HLOOKUP": (f_lookup(False), 3, 4), "XLOOKUP": (f_xlookup, 3, 6),
    "MATCH": (f_match, 2, 3), "INDEX": (f_index, 2, 3),
    "LARGE": (f_large_small(True), 2, 2), "SMALL": (f_large_small(False), 2, 2), "RANK": (f_rank, 2, 3),
    "RANK.EQ": (f_rank, 2, 3),
    "MEDIAN": (f_stat(statistics.median, 1), 1, 255),
    "STDEV": (f_stat(statistics.stdev, 2), 1, 255), "STDEV.S": (f_stat(statistics.stdev, 2), 1, 255),
    "STDEV.P": (f_stat(statistics.pstdev, 1), 1, 255), "STDEVP": (f_stat(statistics.pstdev, 1), 1, 255),
    "VAR": (f_stat(statistics.variance, 2), 1, 255), "VAR.S": (f_stat(statistics.variance, 2), 1, 255),
    "VAR.P": (f_stat(statistics.pvariance, 1), 1, 255), "VARP": (f_stat(statistics.pvariance, 1), 1, 255),
    "TODAY": (f_today, 0, 0), "NOW": (f_now, 0, 0), "DATE": (f_date, 3, 3),
    "YEAR": (f_datepart("year"), 1, 1), "MONTH": (f_datepart("month"), 1, 1), "DAY": (f_datepart("day"), 1, 1),
    "HOUR": (f_datepart("hour"), 1, 1), "MINUTE": (f_datepart("minute"), 1, 1),
    "WEEKDAY": (f_datepart("weekday"), 1, 2),
    "EDATE": (f_edate(False), 2, 2), "EOMONTH": (f_edate(True), 2, 2), "DAYS": (f_days, 2, 2),
    "DATEVALUE": (f_datevalue, 1, 1),
    "N": (f_n, 1, 1), "T": (lambda a, _c: scalar(a[0]) if isinstance(scalar(a[0]), str) else "", 1, 1),
    "HYPERLINK": (lambda a, _c: _hyperlink(a), 1, 2),
    "ROWS": (f_dims("rows"), 1, 1), "COLUMNS": (f_dims("cols"), 1, 1),
    "PI": (lambda _a, _c: math.pi, 0, 0), "NA": (lambda _a, _c: NA, 0, 0),
    "TRUE": (lambda _a, _c: True, 0, 0), "FALSE": (lambda _a, _c: False, 0, 0),
}

def _hyperlink(args: list[Any]) -> Any:
    """``HYPERLINK(link_location, [friendly_name])``: the cell shows the friendly name, else the link.

    The app's own function is ``args[1] ?? args[0] ?? ''`` (lib/formula/functions/lookup.ts).
    """
    friendly: Any = scalar(args[1]) if len(args) > 1 else None
    if friendly is not None:
        return friendly
    link: Any = scalar(args[0])
    return "" if link is None else link


LAZY: frozenset[str] = frozenset({"IF", "IFERROR", "IFNA", "IFS", "CHOOSE", "ROW", "COLUMN"})
SUPPORTED: frozenset[str] = frozenset(EAGER) | LAZY


def call_function(name: str, args: list[tuple[Any, ...]], ctx: EvalContext) -> Any:
    """Dispatch a function call. Wrong argument counts yield ``#VALUE!``."""
    if name == "IF":
        if not 2 <= len(args) <= 3:
            return VALUE
        flag = _truthy(evaluate(args[0], ctx))
        if isinstance(flag, FormulaError):
            return flag
        if flag:
            return scalar(evaluate(args[1], ctx))
        return scalar(evaluate(args[2], ctx)) if len(args) > 2 else False
    if name in ("IFERROR", "IFNA"):
        if len(args) != 2:
            return VALUE
        value = scalar(evaluate(args[0], ctx))
        trap = isinstance(value, FormulaError) and (name == "IFERROR" or value.code == "#N/A")
        return scalar(evaluate(args[1], ctx)) if trap else value
    if name == "IFS":
        for i in range(0, len(args) - 1, 2):
            flag = _truthy(evaluate(args[i], ctx))
            if isinstance(flag, FormulaError):
                return flag
            if flag:
                return scalar(evaluate(args[i + 1], ctx))
        return NA
    if name == "CHOOSE":
        if len(args) < 2:
            return VALUE
        index = _int_arg(evaluate(args[0], ctx))
        if isinstance(index, FormulaError):
            return index
        return scalar(evaluate(args[index], ctx)) if 1 <= index < len(args) else VALUE
    if name in ("ROW", "COLUMN"):
        if args and args[0][0] in ("ref", "range"):
            pos = args[0][2]
            return float((pos[0] if name == "ROW" else pos[1]) + 1)
        if ctx.current is None:
            return VALUE
        return float((ctx.current[0] if name == "ROW" else ctx.current[1]) + 1)
    entry = EAGER.get(name)
    if entry is None:
        raise UnsupportedFormula(name)
    fn, low, high = entry
    if not low <= len(args) <= high:
        return VALUE
    values = [evaluate(arg, ctx) for arg in args]
    if name not in _ERROR_TOLERANT:
        for value in values:
            if isinstance(value, FormulaError):
                return value
    try:
        return fn(values, ctx)
    except (IndexError, TypeError, ValueError, ZeroDivisionError, OverflowError, statistics.StatisticsError):
        return VALUE


_ERROR_TOLERANT: frozenset[str] = frozenset({
    "ISERROR", "ISERR", "ISNA", "ISNUMBER", "ISTEXT", "ISNONTEXT", "ISBLANK", "ISLOGICAL",
    "COUNT", "COUNTA", "COUNTBLANK", "COUNTIF", "COUNTIFS",
})
