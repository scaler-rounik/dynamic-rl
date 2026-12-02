"""Input schemas without ``$ref`` / ``$defs``.

FastMCP describes a parameter that is a list of line models (journal lines, invoice
lines, addresses ...) as ``{"$ref": "#/$defs/JournalLine"}`` with the model under
``$defs``. Some model APIs (Gemini's function declarations) reject references, so
the listed schema carries each model inline instead, at the place it is used.

This rewrites only how the schema is written down. It accepts exactly the same
arguments as before, and argument validation does not use it (FastMCP validates a
call against the tool's Pydantic argument model). A schema that cannot be inlined -
a model that refers to itself, or a reference that is not ``#/$defs/<name>`` - is
left exactly as it was.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

_PREFIX = "#/$defs/"


class _CannotInline(Exception):
    pass


def inline_refs(schema: dict[str, Any]) -> dict[str, Any]:
    """``schema`` with every ``#/$defs/<name>`` reference replaced by a copy of its definition."""
    defs = schema.get("$defs")
    if not isinstance(defs, dict) or not defs:
        return schema

    def resolve(node: Any, open_refs: tuple[str, ...]) -> Any:
        if isinstance(node, list):
            return [resolve(item, open_refs) for item in node]
        if not isinstance(node, dict):
            return node
        ref = node.get("$ref")
        if ref is None:
            return {key: resolve(value, open_refs) for key, value in node.items()}
        name = ref[len(_PREFIX):] if isinstance(ref, str) and ref.startswith(_PREFIX) else None
        if name is None or name not in defs or name in open_refs:
            raise _CannotInline(str(ref))
        target = resolve(defs[name], (*open_refs, name))
        if not isinstance(target, dict):
            raise _CannotInline(str(ref))
        # Keywords written next to the reference (a description, a default) describe this use of the model.
        siblings = {key: resolve(value, open_refs) for key, value in node.items() if key != "$ref"}
        return {**target, **siblings}

    try:
        return {key: resolve(value, ()) for key, value in schema.items() if key != "$defs"}
    except _CannotInline:
        return schema


def inline_all(mcp: FastMCP) -> None:
    """Inline the references in every registered tool's input schema. Call once, after every tool is registered."""
    for tool in mcp._tool_manager.list_tools():
        tool.parameters = inline_refs(tool.parameters)
