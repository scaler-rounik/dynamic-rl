"""Input schemas without ``$ref`` / ``$defs``.

A tool parameter typed with a model is listed by FastMCP as ``{"$ref": "#/$defs/Name"}`` plus
a ``$defs`` table. Some model APIs reject function schemas that hold references, so the
definition is written out where it is used. The schema accepts exactly what it accepted
before, and arguments are still validated by the tool's own argument model, not by this text.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

_PREFIX: str = "#/$defs/"


class _NotInlinable(Exception):
    """A reference that points nowhere or at itself; such a schema is left as it is."""


def inline_refs(schema: dict[str, Any]) -> dict[str, Any]:
    """``schema`` with every local ``$ref`` replaced by its definition and ``$defs`` dropped."""
    definitions: Any = schema.get("$defs")
    if not isinstance(definitions, dict) or not definitions:
        return schema

    def resolve(node: Any, open_refs: tuple[str, ...]) -> Any:
        if isinstance(node, list):
            return [resolve(item, open_refs) for item in node]
        if not isinstance(node, dict):
            return node
        ref: Any = node.get("$ref")
        if ref is None:
            return {key: resolve(value, open_refs) for key, value in node.items()}
        name: str = ref[len(_PREFIX):] if isinstance(ref, str) and ref.startswith(_PREFIX) else ""
        if name not in definitions or name in open_refs:
            raise _NotInlinable(str(ref))
        target: Any = resolve(definitions[name], (*open_refs, name))
        # Keywords written next to the reference (a description, a default) stay on top.
        beside: dict[str, Any] = {key: resolve(value, open_refs) for key, value in node.items() if key != "$ref"}
        return {**target, **beside} if isinstance(target, dict) else target

    try:
        inlined: Any = resolve({key: value for key, value in schema.items() if key != "$defs"}, ())
    except _NotInlinable:
        return schema
    return inlined if isinstance(inlined, dict) else schema


def inline_tool_schema_refs(mcp: FastMCP) -> list[str]:
    """Write out the references in every registered tool's input schema; returns the tools changed."""
    changed: list[str] = []
    for tool in mcp._tool_manager.list_tools():  # noqa: SLF001 - the registry behind tools/list
        inlined: dict[str, Any] = inline_refs(tool.parameters)
        if inlined is not tool.parameters:
            tool.parameters = inlined
            changed.append(tool.name)
    return changed
