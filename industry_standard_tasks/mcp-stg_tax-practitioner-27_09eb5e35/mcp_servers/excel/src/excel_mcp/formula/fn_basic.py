"""Math, logical, information and text functions."""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from excel_mcp.formula.engine import EvalContext, FormulaError, RangeValue, scalar, to_number, to_text
from excel_mcp.formula.fn_helpers import (
    DIV0,
    NUM,
    VALUE,
    _as_range,
    _first_error,
    _flatten,
    _int_arg,
    _num,
    _numbers,
    _round_half_away,
    _text,
    _truthy,
)


def f_sum(a: list[Any], _c: EvalContext) -> Any:
    nums = _numbers(a)
    return nums if isinstance(nums, FormulaError) else float(math.fsum(nums))


def f_average(a: list[Any], _c: EvalContext) -> Any:
    nums = _numbers(a)
    if isinstance(nums, FormulaError):
        return nums
    return DIV0 if not nums else math.fsum(nums) / len(nums)


def _agg(fn: Callable[[list[float]], float], empty: Any = 0.0) -> Callable[[list[Any], EvalContext], Any]:
    def run(a: list[Any], _c: EvalContext) -> Any:
        nums = _numbers(a)
        if isinstance(nums, FormulaError):
            return nums
        return empty if not nums else float(fn(nums))
    return run


def f_count(a: list[Any], _c: EvalContext) -> Any:
    total = 0
    for arg in a:
        values = arg.flat() if isinstance(arg, RangeValue) else [arg]
        for value in values:
            if isinstance(value, bool) or value is None or isinstance(value, FormulaError):
                continue
            if isinstance(value, (int, float)):
                total += 1
            elif not isinstance(arg, RangeValue) and not isinstance(to_number(value), FormulaError):
                total += 1
    return float(total)


def f_counta(a: list[Any], _c: EvalContext) -> Any:
    return float(sum(1 for v in _flatten(a) if v is not None and v != ""))


def f_countblank(a: list[Any], _c: EvalContext) -> Any:
    return float(sum(1 for v in _flatten(a) if v is None or v == ""))


def f_round(mode: str) -> Callable[[list[Any], EvalContext], Any]:
    def run(a: list[Any], _c: EvalContext) -> Any:
        number, digits = _num(a[0]), _int_arg(a[1] if len(a) > 1 else 0.0)
        if isinstance(number, FormulaError):
            return number
        if isinstance(digits, FormulaError):
            return digits
        factor = 10.0 ** digits
        if mode == "round":
            return _round_half_away(number, digits)
        scaled = abs(number) * factor
        value = math.ceil(scaled - 1e-9) if mode == "up" else math.floor(scaled + 1e-9)
        return math.copysign(value / factor, number) if value else 0.0
    return run


def f_math1(fn: Callable[[float], float]) -> Callable[[list[Any], EvalContext], Any]:
    def run(a: list[Any], _c: EvalContext) -> Any:
        number = _num(a[0])
        if isinstance(number, FormulaError):
            return number
        try:
            return float(fn(number))
        except (ValueError, OverflowError):
            return NUM
    return run


def f_mod(a: list[Any], _c: EvalContext) -> Any:
    n, d = _num(a[0]), _num(a[1])
    err = _first_error([n, d])
    if err:
        return err
    return DIV0 if d == 0 else n - d * math.floor(n / d)  # type: ignore[operator]


def f_power(a: list[Any], _c: EvalContext) -> Any:
    n, p = _num(a[0]), _num(a[1])
    err = _first_error([n, p])
    if err:
        return err
    try:
        result = n ** p  # type: ignore[operator]
    except (OverflowError, ZeroDivisionError):
        return NUM
    return NUM if isinstance(result, complex) else float(result)


def f_ceiling_floor(up: bool) -> Callable[[list[Any], EvalContext], Any]:
    def run(a: list[Any], _c: EvalContext) -> Any:
        n = _num(a[0])
        s = _num(a[1]) if len(a) > 1 else 1.0
        err = _first_error([n, s])
        if err:
            return err
        if s == 0:
            return 0.0
        q = n / s  # type: ignore[operator]
        return float((math.ceil(q - 1e-9) if up else math.floor(q + 1e-9)) * s)  # type: ignore[operator]
    return run


def f_and_or(is_and: bool) -> Callable[[list[Any], EvalContext], Any]:
    def run(a: list[Any], _c: EvalContext) -> Any:
        seen = False
        result = is_and
        for value in _flatten(a):
            if isinstance(value, FormulaError):
                return value
            if value is None or (isinstance(value, str) and value.strip().upper() not in ("TRUE", "FALSE")):
                continue
            flag = _truthy(value)
            if isinstance(flag, FormulaError):
                return flag
            seen = True
            result = (result and flag) if is_and else (result or flag)
        return result if seen else VALUE
    return run


def f_not(a: list[Any], _c: EvalContext) -> Any:
    flag = _truthy(a[0])
    return flag if isinstance(flag, FormulaError) else not flag


def f_is(kind: str) -> Callable[[list[Any], EvalContext], Any]:
    def run(a: list[Any], _c: EvalContext) -> Any:
        value = scalar(a[0])
        if kind == "number":
            return isinstance(value, (int, float)) and not isinstance(value, bool)
        if kind == "text":
            return isinstance(value, str) and value != ""
        if kind == "nontext":
            return not (isinstance(value, str) and value != "")
        if kind == "blank":
            return value is None or value == ""
        if kind == "error":
            return isinstance(value, FormulaError)
        if kind == "err":       # ISERR: any error except #N/A
            return isinstance(value, FormulaError) and value.code != "#N/A"
        if kind == "na":
            return isinstance(value, FormulaError) and value.code == "#N/A"
        if kind == "logical":
            return isinstance(value, bool)
        number = to_number(value)
        if isinstance(number, FormulaError):
            return number
        return (int(number) % 2 == 0) == (kind == "even")
    return run


def f_len(a: list[Any], _c: EvalContext) -> Any:
    text = _text(a[0])
    return text if isinstance(text, FormulaError) else float(len(text))


def f_left_right(left: bool) -> Callable[[list[Any], EvalContext], Any]:
    def run(a: list[Any], _c: EvalContext) -> Any:
        text = _text(a[0])
        count = _int_arg(a[1] if len(a) > 1 else None, 1)
        err = _first_error([text, count])
        if err:
            return err
        if count < 0:  # type: ignore[operator]
            return VALUE
        return text[:count] if left else (text[-count:] if count else "")  # type: ignore[index,misc]
    return run


def f_mid(a: list[Any], _c: EvalContext) -> Any:
    text, start, count = _text(a[0]), _int_arg(a[1]), _int_arg(a[2])
    err = _first_error([text, start, count])
    if err:
        return err
    if start < 1 or count < 0:  # type: ignore[operator]
        return VALUE
    return text[start - 1:start - 1 + count]  # type: ignore[index,operator]


def f_case(fn: Callable[[str], str]) -> Callable[[list[Any], EvalContext], Any]:
    def run(a: list[Any], _c: EvalContext) -> Any:
        text = _text(a[0])
        return text if isinstance(text, FormulaError) else fn(text)
    return run


def _proper(text: str) -> str:
    return re.sub(r"[A-Za-z]+", lambda m: m.group(0)[0].upper() + m.group(0)[1:].lower(), text)


def f_concat(a: list[Any], _c: EvalContext) -> Any:
    values = _flatten(a)
    err = _first_error(values)
    return err if err else "".join(to_text(v) for v in values)


def f_textjoin(a: list[Any], _c: EvalContext) -> Any:
    delim, ignore_empty = _text(a[0]), _truthy(a[1])
    values = _flatten(a[2:])
    err = _first_error([delim, ignore_empty, *values])
    if err:
        return err
    parts = [to_text(v) for v in values if not (ignore_empty and (v is None or v == ""))]
    return str(delim).join(parts)


def f_exact(a: list[Any], _c: EvalContext) -> Any:
    x, y = _text(a[0]), _text(a[1])
    err = _first_error([x, y])
    return err if err else x == y


def f_find(case_sensitive: bool) -> Callable[[list[Any], EvalContext], Any]:
    def run(a: list[Any], _c: EvalContext) -> Any:
        needle, hay = _text(a[0]), _text(a[1])
        start = _int_arg(a[2] if len(a) > 2 else None, 1)
        err = _first_error([needle, hay, start])
        if err:
            return err
        if start < 1:  # type: ignore[operator]
            return VALUE
        if case_sensitive:
            idx = hay.find(needle, start - 1)  # type: ignore[union-attr,operator,arg-type]
        else:
            pattern = "".join(
                ".*" if ch == "*" else "." if ch == "?" else re.escape(ch) for ch in str(needle).lower()
            )
            match = re.search(pattern, str(hay).lower()[start - 1:])  # type: ignore[operator]
            idx = match.start() + start - 1 if match else -1  # type: ignore[operator]
        return VALUE if idx < 0 else float(idx + 1)
    return run


def f_substitute(a: list[Any], _c: EvalContext) -> Any:
    text, old, new = _text(a[0]), _text(a[1]), _text(a[2])
    err = _first_error([text, old, new])
    if err:
        return err
    if old == "":
        return text
    if len(a) > 3 and a[3] is not None:
        nth = _int_arg(a[3])
        if isinstance(nth, FormulaError):
            return nth
        pos = -1
        for _ in range(nth):
            pos = text.find(old, pos + 1)  # type: ignore[union-attr,arg-type]
            if pos < 0:
                return text
        return text[:pos] + new + text[pos + len(old):]  # type: ignore[index,operator,arg-type]
    return text.replace(old, new)  # type: ignore[union-attr,arg-type]


def f_rept(a: list[Any], _c: EvalContext) -> Any:
    text, count = _text(a[0]), _int_arg(a[1])
    err = _first_error([text, count])
    return err if err else text * max(0, count)  # type: ignore[operator,arg-type]


def f_value(a: list[Any], _c: EvalContext) -> Any:
    value = scalar(a[0])
    if isinstance(value, str) and value.strip() == "":
        return VALUE
    return to_number(value)


def f_text(a: list[Any], _c: EvalContext) -> Any:
    value, fmt = scalar(a[0]), _text(a[1])
    if isinstance(value, FormulaError):
        return value
    if isinstance(fmt, FormulaError):
        return fmt
    number = to_number(value)
    if isinstance(number, FormulaError):
        return to_text(value)
    lowered = fmt.lower()
    if any(tok in lowered for tok in ("yy", "mm", "dd")) and "0" not in fmt and "#" not in fmt:
        moment = datetime(1899, 12, 30) + timedelta(days=number)
        out = fmt
        for token, repl in (("yyyy", "%Y"), ("yy", "%y"), ("mmmm", "%B"), ("mmm", "%b"),
                            ("mm", "%m"), ("dd", "%d")):
            out = re.sub(token, repl, out, flags=re.IGNORECASE)
        return moment.strftime(out)
    percent = fmt.endswith("%")
    if percent:
        number *= 100.0
    core = fmt.rstrip("%")
    decimals = len(core.split(".")[1]) if "." in core else 0
    decimals = len(re.sub(r"[^0#]", "", core.split(".")[1])) if "." in core else 0
    body = f"{_round_half_away(number, decimals):,.{decimals}f}" if "," in core else f"{_round_half_away(number, decimals):.{decimals}f}"
    prefix = "$" if core.startswith("$") else ""
    return f"{prefix}{body}{'%' if percent else ''}"


def f_n(a: list[Any], _c: EvalContext) -> Any:
    value = scalar(a[0])
    if isinstance(value, FormulaError):
        return value
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    return float(value) if isinstance(value, (int, float)) else 0.0


def f_dims(kind: str) -> Callable[[list[Any], EvalContext], Any]:
    def run(a: list[Any], _c: EvalContext) -> Any:
        rng = _as_range(a[0])
        return float(rng.height if kind == "rows" else rng.width)
    return run


def f_mround(a: list[Any], _c: EvalContext) -> Any:
    n, m = _num(a[0]), _num(a[1])
    err = _first_error([n, m])
    if err:
        return err
    if m == 0:
        return 0.0
    if (n < 0) != (m < 0) and n != 0:  # type: ignore[operator]
        return NUM
    return _round_half_away(n / m, 0) * m  # type: ignore[operator]


def f_log(a: list[Any], _c: EvalContext) -> Any:
    n = _num(a[0])
    base = _num(a[1]) if len(a) > 1 else 10.0
    err = _first_error([n, base])
    if err:
        return err
    if n <= 0 or base <= 0 or base == 1:  # type: ignore[operator]
        return NUM
    return math.log(n) / math.log(base)  # type: ignore[arg-type]
