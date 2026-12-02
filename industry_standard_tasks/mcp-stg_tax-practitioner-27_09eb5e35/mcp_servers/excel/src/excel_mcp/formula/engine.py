"""Tokenizer, parser and evaluator for Excel-style formulas."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable

MAX_ROW: int = 1_048_575
MAX_COL: int = 16_383

Scalar = float | int | str | bool | None


class FormulaSyntaxError(Exception):
    """The formula text could not be parsed."""


class UnsupportedFormula(Exception):
    """The formula uses a function this evaluator does not implement."""

    def __init__(self, name: str) -> None:
        self.name: str = name
        super().__init__(name)


@dataclass(frozen=True)
class FormulaError:
    """An Excel error value such as ``#DIV/0!``; stored in a cell as its code string."""

    code: str

    def __str__(self) -> str:
        return self.code


@dataclass
class RangeValue:
    """A rectangular block of scalars produced by a range reference or array constant."""

    rows: list[list[Any]]

    def flat(self) -> list[Any]:
        return [value for row in self.rows for value in row]

    @property
    def height(self) -> int:
        return len(self.rows)

    @property
    def width(self) -> int:
        return len(self.rows[0]) if self.rows else 0


CellGetter = Callable[[str | None, int, int], Any]
ExtentGetter = Callable[[str | None], tuple[int, int]]


@dataclass
class EvalContext:
    """Everything a formula needs from its surroundings."""

    get_cell: CellGetter
    get_extent: ExtentGetter = lambda _sheet: (0, 0)
    now: Callable[[], datetime] = datetime.utcnow
    row_offset: int = 0
    col_offset: int = 0
    current: tuple[int, int] | None = None
    sheet_exists: Callable[[str], bool] = lambda _name: True
    extras: dict[str, Any] = field(default_factory=dict)


# --------------------------------------------------------------------------- tokenizer

# The two builds of the app parse two corner cases differently (``lib/formula/parser.ts``):
# the pinned build drops the OOXML namespaces of newer functions (``_xlfn.XLOOKUP`` is
# XLOOKUP), the build in the 2026-10-04 image keeps a deleted reference's error behind a sheet
# name (``Sheet2!#REF!`` is #REF!). Set by ``model.apply_build_rules`` for the build served.
NEWER_PARSER: bool = False
_NAMESPACES = re.compile(r"^(?:_XLFN\.|_XLWS\.)+")

_TOKEN_RE = re.compile(
    r"""
    (?P<ws>\s+)
  | (?P<str>"(?:[^"]|"")*")
  | (?P<err>\#(?:DIV/0!|N/A|NAME\?|NULL!|NUM!|REF!|VALUE!|SPILL!|CALC!))
  | (?P<sheet>(?:'(?:[^']|'')+'|[A-Za-z_][A-Za-z0-9_.]*)!)
  | (?P<cell>\$?[A-Za-z]{1,3}\$?[0-9]+(?![A-Za-z0-9_(.]))
  | (?P<num>(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)
  | (?P<ident>\$?[A-Za-z_][A-Za-z0-9_.]*)
  | (?P<op><>|<=|>=|[-+*/^&=<>%(),:;{}])
    """,
    re.VERBOSE,
)


@dataclass(frozen=True)
class Token:
    kind: str
    text: str
    pos: int


def tokenize(body: str) -> list[Token]:
    tokens: list[Token] = []
    pos: int = 0
    while pos < len(body):
        match = _TOKEN_RE.match(body, pos)
        if not match:
            raise FormulaSyntaxError(f"unexpected character {body[pos]!r} at position {pos + 1}")
        kind: str = match.lastgroup or ""
        if kind != "ws":
            tokens.append(Token(kind, match.group(), pos))
        pos = match.end()
    return tokens


# ------------------------------------------------------------------------------ parser

_CELL_PARTS = re.compile(r"^(\$?)([A-Za-z]{1,3})(\$?)([0-9]+)$")
_COL_PARTS = re.compile(r"^(\$?)([A-Za-z]{1,3})$")


def _col_index(letters: str) -> int:
    result: int = 0
    for ch in letters.upper():
        result = result * 26 + (ord(ch) - 64)
    return result - 1


def _unquote_sheet(text: str) -> str:
    name: str = text[:-1]
    if name.startswith("'") and name.endswith("'"):
        name = name[1:-1].replace("''", "'")
    return name


class _Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens: list[Token] = tokens
        self.i: int = 0

    def peek(self, offset: int = 0) -> Token | None:
        idx: int = self.i + offset
        return self.tokens[idx] if idx < len(self.tokens) else None

    def take(self) -> Token:
        token = self.peek()
        if token is None:
            raise FormulaSyntaxError("unexpected end of formula")
        self.i += 1
        return token

    def accept(self, text: str) -> bool:
        token = self.peek()
        if token is not None and token.kind == "op" and token.text == text:
            self.i += 1
            return True
        return False

    def expect(self, text: str) -> None:
        if not self.accept(text):
            token = self.peek()
            found: str = token.text if token else "end of formula"
            raise FormulaSyntaxError(f"expected '{text}' but found '{found}'")

    def parse(self) -> tuple[Any, ...]:
        node = self.comparison()
        if self.peek() is not None:
            raise FormulaSyntaxError(f"unexpected '{self.peek().text}'")  # type: ignore[union-attr]
        return node

    def comparison(self) -> tuple[Any, ...]:
        node = self.concat()
        while True:
            token = self.peek()
            if token and token.kind == "op" and token.text in ("=", "<>", "<", ">", "<=", ">="):
                self.i += 1
                node = ("binop", token.text, node, self.concat())
            else:
                return node

    def concat(self) -> tuple[Any, ...]:
        node = self.additive()
        while self.accept("&"):
            node = ("binop", "&", node, self.additive())
        return node

    def additive(self) -> tuple[Any, ...]:
        node = self.multiplicative()
        while True:
            token = self.peek()
            if token and token.kind == "op" and token.text in ("+", "-"):
                self.i += 1
                node = ("binop", token.text, node, self.multiplicative())
            else:
                return node

    def multiplicative(self) -> tuple[Any, ...]:
        node = self.power()
        while True:
            token = self.peek()
            if token and token.kind == "op" and token.text in ("*", "/"):
                self.i += 1
                node = ("binop", token.text, node, self.power())
            else:
                return node

    def power(self) -> tuple[Any, ...]:
        node = self.unary()
        while self.accept("^"):
            node = ("binop", "^", node, self.unary())
        return node

    def unary(self) -> tuple[Any, ...]:
        token = self.peek()
        if token and token.kind == "op" and token.text in ("+", "-"):
            self.i += 1
            return ("unop", token.text, self.unary())
        return self.postfix()

    def postfix(self) -> tuple[Any, ...]:
        node = self.primary()
        while self.accept("%"):
            node = ("pct", node)
        return node

    def reference(self, sheet: str | None) -> tuple[Any, ...]:
        token = self.take()
        if token.kind == "cell":
            m = _CELL_PARTS.match(token.text)
            assert m is not None
            start = (int(m.group(4)) - 1, _col_index(m.group(2)), m.group(3) == "$", m.group(1) == "$")
            nxt, nxt2 = self.peek(), self.peek(1)
            if nxt and nxt.kind == "op" and nxt.text == ":" and nxt2 and nxt2.kind == "cell":
                self.i += 2
                m2 = _CELL_PARTS.match(nxt2.text)
                assert m2 is not None
                end = (int(m2.group(4)) - 1, _col_index(m2.group(2)), m2.group(3) == "$", m2.group(1) == "$")
                return ("range", sheet, start, end)
            return ("ref", sheet, start)
        if token.kind == "ident":
            nxt, nxt2 = self.peek(), self.peek(1)
            mcol = _COL_PARTS.match(token.text)
            if mcol and nxt and nxt.kind == "op" and nxt.text == ":" and nxt2 and nxt2.kind == "ident":
                mcol2 = _COL_PARTS.match(nxt2.text)
                if mcol2:
                    self.i += 2
                    start = (0, _col_index(mcol.group(2)), True, mcol.group(1) == "$")
                    end = (MAX_ROW, _col_index(mcol2.group(2)), True, mcol2.group(1) == "$")
                    return ("range", sheet, start, end, "cols")
        if token.kind == "num":
            nxt, nxt2 = self.peek(), self.peek(1)
            if nxt and nxt.kind == "op" and nxt.text == ":" and nxt2 and nxt2.kind == "num" \
                    and token.text.isdigit() and nxt2.text.isdigit():
                self.i += 2
                start = (int(token.text) - 1, 0, False, True)
                end = (int(nxt2.text) - 1, MAX_COL, False, True)
                return ("range", sheet, start, end, "rows")
        raise FormulaSyntaxError(f"'{token.text}' is not a valid reference")

    def primary(self) -> tuple[Any, ...]:
        token = self.peek()
        if token is None:
            raise FormulaSyntaxError("unexpected end of formula")
        if token.kind == "num":
            nxt, nxt2 = self.peek(1), self.peek(2)
            if nxt and nxt.kind == "op" and nxt.text == ":" and nxt2 and nxt2.kind == "num" \
                    and token.text.isdigit() and nxt2.text.isdigit():
                return self.reference(None)
            self.i += 1
            return ("num", float(token.text))
        if token.kind == "str":
            self.i += 1
            return ("str", token.text[1:-1].replace('""', '"'))
        if token.kind == "err":
            self.i += 1
            return ("err", token.text)
        if token.kind == "sheet":
            self.i += 1
            after_sheet = self.peek()
            if not NEWER_PARSER and after_sheet is not None and after_sheet.kind == "err":
                self.i += 1
                return ("err", after_sheet.text)
            return self.reference(_unquote_sheet(token.text))
        if token.kind == "cell":
            return self.reference(None)
        if token.kind == "ident":
            nxt = self.peek(1)
            upper: str = token.text.upper()
            if nxt and nxt.kind == "op" and nxt.text == "(":
                self.i += 2
                args: list[tuple[Any, ...]] = []
                if not self.accept(")"):
                    while True:
                        after = self.peek()
                        if after and after.kind == "op" and after.text in (",", ")"):
                            args.append(("empty",))
                        else:
                            args.append(self.comparison())
                        if self.accept(")"):
                            break
                        self.expect(",")
                return ("func", _NAMESPACES.sub("", upper) if NEWER_PARSER else upper, args)
            if upper in ("TRUE", "FALSE"):
                self.i += 1
                return ("bool", upper == "TRUE")
            if nxt and nxt.kind == "op" and nxt.text == ":":
                return self.reference(None)
            self.i += 1
            return ("name", token.text)
        if token.kind == "op" and token.text == "(":
            self.i += 1
            node = self.comparison()
            self.expect(")")
            return node
        if token.kind == "op" and token.text == "{":
            self.i += 1
            rows: list[list[tuple[Any, ...]]] = [[]]
            while True:
                rows[-1].append(self.comparison())
                if self.accept("}"):
                    break
                if self.accept(";"):
                    rows.append([])
                    continue
                self.expect(",")
            return ("array", rows)
        raise FormulaSyntaxError(f"unexpected '{token.text}'")


def parse_formula(formula: str) -> tuple[Any, ...]:
    """Parse ``=...`` formula text into an AST. Raises :class:`FormulaSyntaxError`."""
    text: str = formula.strip()
    if text.startswith("="):
        text = text[1:]
    if not text.strip():
        raise FormulaSyntaxError("the formula is empty")
    return _Parser(tokenize(text)).parse()


# --------------------------------------------------------------------------- evaluator


def _shift(ref: tuple[int, int, bool, bool], ctx: EvalContext) -> tuple[int, int]:
    row, col, abs_row, abs_col = ref
    return (row if abs_row else row + ctx.row_offset, col if abs_col else col + ctx.col_offset)


def to_number(value: Any) -> float | FormulaError:
    if isinstance(value, FormulaError):
        return value
    if value is None or value == "":
        return 0.0
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        text: str = value.strip().replace(",", "")
        try:
            if text.endswith("%"):
                return float(text[:-1]) / 100.0
            return float(text)
        except ValueError:
            return FormulaError("#VALUE!")
    return FormulaError("#VALUE!")


def to_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float):
        if value == int(value) and abs(value) < 1e15:
            return str(int(value))
        return repr(value)
    return str(value)


def scalar(value: Any) -> Any:
    """Collapse a single-cell range to its value (implicit intersection for 1x1)."""
    if isinstance(value, RangeValue):
        if value.height >= 1 and value.width >= 1:
            return value.rows[0][0]
        return None
    return value


def _type_rank(value: Any) -> int:
    if isinstance(value, bool):
        return 3
    if isinstance(value, str):
        return 2
    return 1


def compare(left: Any, right: Any) -> int:
    """Excel ordering: numbers < text < booleans; text compares case-insensitively."""
    if left is None:
        left = "" if isinstance(right, str) else (False if isinstance(right, bool) else 0.0)
    if right is None:
        right = "" if isinstance(left, str) else (False if isinstance(left, bool) else 0.0)
    rank_l, rank_r = _type_rank(left), _type_rank(right)
    if rank_l != rank_r:
        return -1 if rank_l < rank_r else 1
    if isinstance(left, str):
        a, b = left.lower(), str(right).lower()
        return (a > b) - (a < b)
    a_num, b_num = float(left), float(right)
    return (a_num > b_num) - (a_num < b_num)


def evaluate(node: tuple[Any, ...], ctx: EvalContext) -> Any:
    """Evaluate an AST node to a scalar, :class:`RangeValue` or :class:`FormulaError`."""
    kind: str = node[0]
    if kind == "num":
        return node[1]
    if kind in ("str", "bool"):
        return node[1]
    if kind == "err":
        return FormulaError(node[1])
    if kind == "empty":
        return None
    if kind == "name":
        return FormulaError("#NAME?")
    if kind == "ref":
        sheet: str | None = node[1]
        if sheet is not None and not ctx.sheet_exists(sheet):
            return FormulaError("#REF!")
        row, col = _shift(node[2], ctx)
        if row < 0 or col < 0:
            return FormulaError("#REF!")
        return ctx.get_cell(sheet, row, col)
    if kind == "range":
        sheet = node[1]
        if sheet is not None and not ctx.sheet_exists(sheet):
            return FormulaError("#REF!")
        r1, c1 = _shift(node[2], ctx)
        r2, c2 = _shift(node[3], ctx)
        r1, r2 = min(r1, r2), max(r1, r2)
        c1, c2 = min(c1, c2), max(c1, c2)
        if len(node) > 4:
            max_row, max_col = ctx.get_extent(sheet)
            r2, c2 = min(r2, max(max_row, r1)), min(c2, max(max_col, c1))
        return RangeValue([[ctx.get_cell(sheet, r, c) for c in range(c1, c2 + 1)] for r in range(r1, r2 + 1)])
    if kind == "array":
        return RangeValue([[scalar(evaluate(item, ctx)) for item in row] for row in node[1]])
    if kind == "pct":
        operand = evaluate(node[1], ctx)
        if _is_matrix(operand):
            return RangeValue([[_percent(value) for value in row] for row in operand.rows])
        return _percent(scalar(operand))
    if kind == "unop":
        operand = evaluate(node[2], ctx)
        if _is_matrix(operand):
            return RangeValue([[_unop(node[1], value) for value in row] for row in operand.rows])
        return _unop(node[1], scalar(operand))
    if kind == "binop":
        left, right = evaluate(node[2], ctx), evaluate(node[3], ctx)
        if _is_matrix(left) or _is_matrix(right):
            return _broadcast(node[1], left, right)
        return _binop(node[1], scalar(left), scalar(right))
    if kind == "func":
        from excel_mcp.formula.functions import call_function

        return call_function(node[1], node[2], ctx)
    raise FormulaSyntaxError(f"unknown node {kind}")


def _is_matrix(value: Any) -> bool:
    """A range / array of more than one cell: operators apply to it element by element."""
    return isinstance(value, RangeValue) and (value.height > 1 or value.width > 1)


def _percent(value: Any) -> Any:
    number = to_number(value)
    return number if isinstance(number, FormulaError) else number / 100.0


def _unop(op: str, value: Any) -> Any:
    number = to_number(value)
    if isinstance(number, FormulaError):
        return number
    return -number if op == "-" else number


def _broadcast(op: str, left: Any, right: Any) -> RangeValue:
    """Element-wise operator over ranges/arrays, as the app's evaluator does (e.g. ``(A1:A5="x")*B1:B5``).

    The result has the larger height and width of the two operands; a scalar applies to
    every element and positions one operand lacks are treated as empty cells.
    """
    lm: RangeValue | None = left if _is_matrix(left) else None
    rm: RangeValue | None = right if _is_matrix(right) else None
    left_scalar, right_scalar = scalar(left), scalar(right)
    height: int = max(lm.height if lm else 1, rm.height if rm else 1)
    width: int = max(lm.width if lm else 1, rm.width if rm else 1)

    def at(matrix: RangeValue, row: int, col: int) -> Any:
        return matrix.rows[row][col] if row < matrix.height and col < len(matrix.rows[row]) else None

    return RangeValue([
        [_binop(op, at(lm, r, c) if lm else left_scalar, at(rm, r, c) if rm else right_scalar)
         for c in range(width)]
        for r in range(height)
    ])


def _binop(op: str, left: Any, right: Any) -> Any:
    if isinstance(left, FormulaError):
        return left
    if isinstance(right, FormulaError):
        return right
    if op == "&":
        return to_text(left) + to_text(right)
    if op in ("=", "<>", "<", ">", "<=", ">="):
        order: int = compare(left, right)
        return {
            "=": order == 0, "<>": order != 0, "<": order < 0,
            ">": order > 0, "<=": order <= 0, ">=": order >= 0,
        }[op]
    a, b = to_number(left), to_number(right)
    if isinstance(a, FormulaError):
        return a
    if isinstance(b, FormulaError):
        return b
    try:
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op == "/":
            return FormulaError("#DIV/0!") if b == 0 else a / b
        if op == "^":
            result = a ** b
            return FormulaError("#NUM!") if isinstance(result, complex) else result
    except (OverflowError, ZeroDivisionError):
        return FormulaError("#NUM!")
    raise FormulaSyntaxError(f"unknown operator {op}")


# ----------------------------------------------------------------- reference utilities


def extract_references(node: tuple[Any, ...]) -> list[tuple[str | None, int, int, int, int]]:
    """Every ``(sheet, r1, c1, r2, c2)`` a formula reads (sheet ``None`` = its own sheet)."""
    found: list[tuple[str | None, int, int, int, int]] = []

    def walk(n: Any) -> None:
        if not isinstance(n, tuple) or not n:
            return
        if n[0] == "ref":
            found.append((n[1], n[2][0], n[2][1], n[2][0], n[2][1]))
        elif n[0] == "range":
            found.append((
                n[1], min(n[2][0], n[3][0]), min(n[2][1], n[3][1]),
                max(n[2][0], n[3][0]), max(n[2][1], n[3][1]),
            ))
        elif n[0] == "func":
            for arg in n[2]:
                walk(arg)
        elif n[0] == "array":
            for row in n[1]:
                for item in row:
                    walk(item)
        else:
            for child in n[1:]:
                walk(child)

    walk(node)
    return found


def _col_letter(col: int) -> str:
    result: str = ""
    n: int = col + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        result = chr(65 + rem) + result
    return result


def _fmt_ref(row: int, col: int, abs_row: bool, abs_col: bool) -> str:
    return f"{'$' if abs_col else ''}{_col_letter(col)}{'$' if abs_row else ''}{row + 1}"


def _sheet_prefix(sheet: str) -> str:
    if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", sheet):
        return f"{sheet}!"
    return "'" + sheet.replace("'", "''") + "'!"


def rewrite_for_insert(
    formula: str, formula_sheet: str, target_sheet: str, axis: str, index: int, count: int,
) -> str:
    """Shift references after rows/columns are inserted on ``target_sheet``.

    Port of the frontend ``rewriteFormulaForOp`` (insert ops only), applied ``count``
    times at once: refs at or after ``index`` move by ``count``; a range that spans
    ``index`` grows by ``count``.
    """
    if not formula.startswith("="):
        return formula
    body: str = formula[1:]
    try:
        tokens = tokenize(body)
    except FormulaSyntaxError:
        return formula
    edits: list[tuple[int, int, str]] = []
    i: int = 0
    while i < len(tokens):
        start_pos: int = tokens[i].pos
        sheet: str | None = None
        j: int = i
        if tokens[j].kind == "sheet":
            sheet = _unquote_sheet(tokens[j].text)
            j += 1
        if j >= len(tokens) or tokens[j].kind != "cell":
            i += 1
            continue
        affected: bool = (sheet or formula_sheet).lower() == target_sheet.lower()
        m1 = _CELL_PARTS.match(tokens[j].text)
        assert m1 is not None
        r1, c1 = int(m1.group(4)) - 1, _col_index(m1.group(2))
        is_range: bool = (
            j + 2 < len(tokens) and tokens[j + 1].kind == "op" and tokens[j + 1].text == ":"
            and tokens[j + 2].kind == "cell"
        )
        if is_range:
            m2 = _CELL_PARTS.match(tokens[j + 2].text)
            assert m2 is not None
            r2, c2 = int(m2.group(4)) - 1, _col_index(m2.group(2))
            end_tok = tokens[j + 2]
            consumed: int = j + 3 - i
        else:
            m2, r2, c2, end_tok, consumed = None, r1, c1, tokens[j], j + 1 - i
        if affected:
            if axis == "row":
                lo, hi = min(r1, r2), max(r1, r2)
                if index <= lo:
                    r1, r2 = r1 + count, r2 + count
                elif is_range and index <= hi:
                    if r1 == hi:
                        r1 += count
                    else:
                        r2 += count
            else:
                lo, hi = min(c1, c2), max(c1, c2)
                if index <= lo:
                    c1, c2 = c1 + count, c2 + count
                elif is_range and index <= hi:
                    if c1 == hi:
                        c1 += count
                    else:
                        c2 += count
            text: str = _fmt_ref(r1, c1, m1.group(3) == "$", m1.group(1) == "$")
            if is_range and m2 is not None:
                text += ":" + _fmt_ref(r2, c2, m2.group(3) == "$", m2.group(1) == "$")
            if sheet is not None:
                text = _sheet_prefix(sheet) + text
            old: str = body[start_pos:end_tok.pos + len(end_tok.text)]
            if text != old:
                edits.append((start_pos, end_tok.pos + len(end_tok.text), text))
        i += consumed
    if not edits:
        return formula
    for start, end, text in reversed(edits):
        body = body[:start] + text + body[end:]
    return "=" + body
