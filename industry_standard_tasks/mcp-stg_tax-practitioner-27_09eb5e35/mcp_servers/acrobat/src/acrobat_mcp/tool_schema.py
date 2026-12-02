"""Advertised input schemas without ``$ref`` / ``$defs``.

Pydantic describes a nested model (a recipient, a placed field, a rectangle) once under
``$defs`` and points at it with ``$ref``. Some model APIs do not accept references in a
function's parameter schema, so each tool's schema is written out in full before it is
listed. The written-out schema accepts exactly the same arguments: nothing about a tool's
inputs changes, only how they are spelled in ``tools/list``.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

_LOCAL = "#/$defs/"
# Values under these keys are data, not schema: never rewritten.
_DATA_KEYS = frozenset({"default", "enum", "const", "examples"})


class _NotInlinable(Exception):
    """A reference that cannot be written out (unknown target, or a definition that contains itself)."""


def inline_refs(schema: dict[str, Any]) -> dict[str, Any]:
    """Return ``schema`` with every ``$ref`` replaced by its definition and ``$defs`` removed.

    Keys written beside a ``$ref`` (a description, a default) are kept and win over the
    definition's own. A schema that cannot be written out in full is returned unchanged.
    """
    defs = schema.get("$defs")
    if not isinstance(defs, dict) or not defs:
        return schema

    def resolve(node: Any, trail: tuple[str, ...]) -> Any:
        if isinstance(node, list):
            return [resolve(item, trail) for item in node]
        if not isinstance(node, dict):
            return node
        ref = node.get("$ref")
        if isinstance(ref, str):
            key = ref[len(_LOCAL):]
            if not ref.startswith(_LOCAL) or key not in defs or key in trail:
                raise _NotInlinable(ref)
            merged = dict(resolve(defs[key], (*trail, key)))
            merged.update({k: v if k in _DATA_KEYS else resolve(v, trail) for k, v in node.items() if k != "$ref"})
            return merged
        return {k: v if k in _DATA_KEYS else resolve(v, trail) for k, v in node.items() if k != "$defs"}

    try:
        return resolve(schema, ())
    except _NotInlinable:
        return schema


def inline_tool_schema_refs(mcp: FastMCP) -> None:
    """Write out the input schema of every registered tool (see :func:`inline_refs`)."""
    for tool in mcp._tool_manager.list_tools():  # noqa: SLF001
        tool.parameters = inline_refs(tool.parameters)
