"""Readable argument errors.

When a tool call carries a wrong argument (missing, wrong type, unknown name) FastMCP rejects
it before the tool runs and reports pydantic's multi-line validation dump.  This middleware
rewrites that into one sentence per problem, naming the argument and what was wrong, so an
agent can correct the call.  When a call names an argument the tool does not have, the message
also lists the arguments the tool does have (read from its own definition), so the next call
need not guess.  It is applied to every tool of the server.
"""

from __future__ import annotations

import logging
from typing import Any, Iterable

from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import Middleware, MiddlewareContext
from pydantic import ValidationError

from .argument_aliases import declared_arguments

logger = logging.getLogger(__name__)

_TYPE_HINTS = {
    "int_parsing": "must be an integer",
    "int_type": "must be an integer",
    "int_from_float": "must be a whole number",
    "float_parsing": "must be a number",
    "float_type": "must be a number",
    "bool_parsing": "must be true or false",
    "bool_type": "must be true or false",
    "string_type": "must be a string",
    "list_type": "must be a list",
    "missing_argument": "is required",
    "missing": "is required",
    "unexpected_keyword_argument": "is not an argument of this tool",
    "extra_forbidden": "is not an argument of this tool",
}


def _describe(error: dict[str, Any]) -> str:
    loc = [str(part) for part in error.get("loc", ()) if not str(part).startswith(("function-", "call["))]
    # union members show up as extra location parts ("font_size", "float"); the first is the argument
    name = loc[0] if loc else "arguments"
    kind = str(error.get("type", ""))
    hint = _TYPE_HINTS.get(kind) or str(error.get("msg", "is invalid"))
    if kind in ("missing_argument", "missing", "unexpected_keyword_argument", "extra_forbidden"):
        return f"'{name}' {hint}"
    value = error.get("input")
    shown = repr(value)
    if len(shown) > 60:
        shown = shown[:57] + "..."
    return f"'{name}' {hint} (got {shown})"


_UNKNOWN_ARGUMENT = "is not an argument of this tool"


def format_validation_error(tool_name: str, exc: ValidationError, declared: Iterable[str] | None = None) -> str:
    """One sentence per problem; with *declared* (the tool's argument names) an unknown
    argument is answered with the list of the arguments the tool takes."""
    problems: list[str] = []
    seen_args: set[str] = set()
    for error in exc.errors():
        loc = error.get("loc", ())
        arg = str(loc[0]) if loc else ""
        # a union-typed argument yields one error per member; report the argument once
        if arg in seen_args and len(loc) > 1:
            continue
        seen_args.add(arg)
        if len(loc) > 1 and str(error.get("type")) not in ("missing_argument", "missing"):
            problems.append(f"'{arg}' has the wrong type (got {error.get('input')!r})")
        else:
            problems.append(_describe(error))
    message = f"Invalid arguments for {tool_name}: " + "; ".join(problems) + "."
    names = list(declared or [])
    if names and any(_UNKNOWN_ARGUMENT in problem for problem in problems):
        message += f" The arguments of {tool_name} are: {', '.join(names)}."
    return message


def _find_validation_error(exc: BaseException) -> ValidationError | None:
    """The pydantic error behind *exc*.

    FastMCP 2.x lets pydantic's ``ValidationError`` through; 3.x / 4.x wrap it in their own
    ``fastmcp.exceptions.ValidationError`` and keep the original as ``__cause__``.
    """
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        if isinstance(current, ValidationError):
            return current
        seen.add(id(current))
        current = current.__cause__ or current.__context__
    return None


class FriendlyArgumentErrors(Middleware):
    """Rewrite pydantic argument-validation dumps for the given tools into short tool errors."""

    def __init__(self, tool_names: Iterable[str]) -> None:
        self._tool_names = frozenset(tool_names)

    async def on_call_tool(self, context: MiddlewareContext, call_next: Any) -> Any:
        name = getattr(context.message, "name", None)
        if name not in self._tool_names:
            return await call_next(context)
        try:
            return await call_next(context)
        except Exception as exc:  # noqa: BLE001 - re-raised unless it is an argument error
            validation = _find_validation_error(exc)
            if validation is None:
                raise
            declared = await declared_arguments(context, str(name))
            raise ToolError(format_validation_error(str(name), validation, declared)) from None
