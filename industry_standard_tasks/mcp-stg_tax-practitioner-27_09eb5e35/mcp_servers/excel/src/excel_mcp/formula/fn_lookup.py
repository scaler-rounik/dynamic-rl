"""Conditional aggregates, lookups, statistics and date functions."""

from __future__ import annotations

import fnmatch
import math
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from excel_mcp.formula.engine import EvalContext, FormulaError, compare, scalar
from excel_mcp.formula.fn_helpers import (
    DIV0,
    NA,
    NUM,
    REF,
    VALUE,
    _as_range,
    _criteria,
    _first_error,
    _from_serial,
    _int_arg,
    _num,
    _numbers,
    _parse_date,
    _serial,
    _text,
    _truthy,
)


def f_sumif(kind: str) -> Callable[[list[Any], EvalContext], Any]:
    def run(a: list[Any], _c: EvalContext) -> Any:
        crit_range = _as_range(a[0]).flat()
        test = _criteria(a[1])
        values = _as_range(a[2]).flat() if len(a) > 2 and a[2] is not None else crit_range
        picked: list[float] = []
        count = 0
        for idx, cell in enumerate(crit_range):
            if not test(cell):
                continue
            count += 1
            value = values[idx] if idx < len(values) else None
            if isinstance(value, FormulaError):
                return value
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                picked.append(float(value))
        if kind == "count":
            return float(count)
        if kind == "sum":
            return float(math.fsum(picked))
        return DIV0 if not picked else math.fsum(picked) / len(picked)
    return run


def f_ifs(kind: str) -> Callable[[list[Any], EvalContext], Any]:
    def run(a: list[Any], _c: EvalContext) -> Any:
        offset = 0 if kind == "count" else 1
        values = _as_range(a[0]).flat() if offset else []
        pairs = a[offset:]
        if len(pairs) % 2:
            return VALUE
        ranges = [_as_range(pairs[i]).flat() for i in range(0, len(pairs), 2)]
        tests = [_criteria(pairs[i]) for i in range(1, len(pairs), 2)]
        size = len(ranges[0]) if ranges else 0
        picked: list[float] = []
        count = 0
        for idx in range(size):
            if all(idx < len(rng) and test(rng[idx]) for rng, test in zip(ranges, tests)):
                count += 1
                if offset and idx < len(values):
                    value = values[idx]
                    if isinstance(value, FormulaError):
                        return value
                    if isinstance(value, (int, float)) and not isinstance(value, bool):
                        picked.append(float(value))
        if kind == "count":
            return float(count)
        if kind == "sum":
            return float(math.fsum(picked))
        if kind == "avg":
            return DIV0 if not picked else math.fsum(picked) / len(picked)
        if not picked:
            return 0.0
        return max(picked) if kind == "max" else min(picked)
    return run


def f_sumproduct(a: list[Any], _c: EvalContext) -> Any:
    arrays = [_as_range(arg).flat() for arg in a]
    if len({len(arr) for arr in arrays}) != 1:
        return VALUE
    total = 0.0
    for row in zip(*arrays):
        product = 1.0
        for value in row:
            if isinstance(value, FormulaError):
                return value
            product *= float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0
        total += product
    return total


def _match_index(needle: Any, values: list[Any], mode: int) -> int | None:
    needle = scalar(needle)
    if mode == 0:
        wildcard = isinstance(needle, str) and ("*" in needle or "?" in needle)
        for idx, value in enumerate(values):
            if isinstance(value, FormulaError) or value is None:
                continue
            if wildcard and isinstance(value, str):
                if fnmatch.fnmatchcase(value.lower(), str(needle).lower()):
                    return idx
            elif type(value) is bool or type(needle) is bool:
                if value is needle:
                    return idx
            elif isinstance(value, str) == isinstance(needle, str) and compare(value, needle) == 0:
                return idx
        return None
    best: int | None = None
    for idx, value in enumerate(values):
        if value is None or isinstance(value, FormulaError) or isinstance(value, str) != isinstance(needle, str):
            continue
        order = compare(value, needle)
        if mode == 1 and order <= 0:
            best = idx
        elif mode == -1 and order >= 0:
            best = idx
    return best


def f_lookup(vertical: bool) -> Callable[[list[Any], EvalContext], Any]:
    def run(a: list[Any], _c: EvalContext) -> Any:
        table = _as_range(a[1])
        index = _int_arg(a[2])
        if isinstance(index, FormulaError):
            return index
        approx = True
        if len(a) > 3 and a[3] is not None:
            flag = _truthy(a[3])
            if isinstance(flag, FormulaError):
                return flag
            approx = flag
        needle = scalar(a[0])
        if isinstance(needle, FormulaError):
            return needle
        keys = [row[0] for row in table.rows] if vertical else (table.rows[0] if table.rows else [])
        limit = table.width if vertical else table.height
        if index < 1:
            return VALUE
        if index > limit:
            return REF
        pos = _match_index(needle, keys, 1 if approx else 0)
        if pos is None:
            return NA
        return table.rows[pos][index - 1] if vertical else table.rows[index - 1][pos]
    return run


def f_match(a: list[Any], _c: EvalContext) -> Any:
    mode = _int_arg(a[2] if len(a) > 2 else None, 1)
    if isinstance(mode, FormulaError):
        return mode
    pos = _match_index(a[0], _as_range(a[1]).flat(), mode)
    return NA if pos is None else float(pos + 1)


def f_index(a: list[Any], _c: EvalContext) -> Any:
    table = _as_range(a[0])
    row = _int_arg(a[1] if len(a) > 1 else None, 0)
    col = _int_arg(a[2] if len(a) > 2 else None, 0)
    err = _first_error([row, col])
    if err:
        return err
    if len(a) < 3 and table.height == 1 and table.width > 1:
        row, col = 1, row
    if row == 0 and table.height == 1:  # type: ignore[comparison-overlap]
        row = 1
    if col == 0 and table.width == 1:  # type: ignore[comparison-overlap]
        col = 1
    if row < 1 or col < 1 or row > table.height or col > table.width:  # type: ignore[operator]
        return REF
    return table.rows[row - 1][col - 1]  # type: ignore[operator,index]


def f_xlookup(a: list[Any], _c: EvalContext) -> Any:
    keys, results = _as_range(a[1]).flat(), _as_range(a[2]).flat()
    pos = _match_index(a[0], keys, 0)
    if pos is None or pos >= len(results):
        return scalar(a[3]) if len(a) > 3 and a[3] is not None else NA
    return results[pos]


def f_large_small(large: bool) -> Callable[[list[Any], EvalContext], Any]:
    def run(a: list[Any], _c: EvalContext) -> Any:
        nums = _numbers([a[0]])
        k = _int_arg(a[1])
        if isinstance(nums, FormulaError):
            return nums
        if isinstance(k, FormulaError):
            return k
        if k < 1 or k > len(nums):
            return NUM
        return sorted(nums, reverse=large)[k - 1]
    return run


def f_rank(a: list[Any], _c: EvalContext) -> Any:
    number, nums = _num(a[0]), _numbers([a[1]])
    if isinstance(number, FormulaError):
        return number
    if isinstance(nums, FormulaError):
        return nums
    ascending = bool(len(a) > 2 and a[2] is not None and _truthy(a[2]) is True)
    if number not in nums:
        return NA
    return float(1 + sum(1 for n in nums if (n < number if ascending else n > number)))


def f_stat(fn: Callable[[list[float]], float], minimum: int) -> Callable[[list[Any], EvalContext], Any]:
    def run(a: list[Any], _c: EvalContext) -> Any:
        nums = _numbers(a)
        if isinstance(nums, FormulaError):
            return nums
        if len(nums) < minimum:
            return DIV0 if minimum > 1 else NUM
        return float(fn(nums))
    return run


def f_today(_a: list[Any], c: EvalContext) -> Any:
    return _serial(c.now().date())


def f_now(_a: list[Any], c: EvalContext) -> Any:
    return _serial(c.now())


def f_date(a: list[Any], _c: EvalContext) -> Any:
    y, m, d = _int_arg(a[0]), _int_arg(a[1]), _int_arg(a[2])
    err = _first_error([y, m, d])
    if err:
        return err
    year = y + (m - 1) // 12  # type: ignore[operator]
    month = (m - 1) % 12 + 1  # type: ignore[operator]
    try:
        return _serial(date(year, month, 1) + timedelta(days=d - 1))  # type: ignore[operator]
    except (ValueError, OverflowError):
        return NUM


def f_datepart(part: str) -> Callable[[list[Any], EvalContext], Any]:
    def run(a: list[Any], _c: EvalContext) -> Any:
        moment = _from_serial(a[0])
        if isinstance(moment, FormulaError):
            return moment
        if part == "weekday":
            kind = _int_arg(a[1] if len(a) > 1 else None, 1)
            if isinstance(kind, FormulaError):
                return kind
            iso = moment.isoweekday()  # Mon=1..Sun=7
            if kind == 1:
                return float(iso % 7 + 1)
            if kind == 2:
                return float(iso)
            if kind == 3:
                return float(iso - 1)
            return NUM
        return float(getattr(moment, part))
    return run


def f_edate(end_of_month: bool) -> Callable[[list[Any], EvalContext], Any]:
    def run(a: list[Any], _c: EvalContext) -> Any:
        moment, months = _from_serial(a[0]), _int_arg(a[1])
        if isinstance(moment, FormulaError):
            return moment
        if isinstance(months, FormulaError):
            return months
        total = moment.year * 12 + (moment.month - 1) + months
        year, month = total // 12, total % 12 + 1
        first_next = date(year + (month // 12), month % 12 + 1, 1)
        last_day = (first_next - timedelta(days=1)).day
        day = last_day if end_of_month else min(moment.day, last_day)
        return _serial(date(year, month, day))
    return run


def f_days(a: list[Any], _c: EvalContext) -> Any:
    end, start = _from_serial(a[0]), _from_serial(a[1])
    err = _first_error([end, start])
    return err if err else float((end.date() - start.date()).days)  # type: ignore[union-attr]


def f_datevalue(a: list[Any], _c: EvalContext) -> Any:
    raw = scalar(a[0])
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return FormulaError("#NUM!") if raw < 0 else float(int(raw))
    text = _text(a[0])
    if isinstance(text, FormulaError):
        return text
    parsed = _parse_date(text)
    return VALUE if parsed is None else _serial(parsed)
