"""Shared helpers for the tool modules: annotations, argument checks, result shaping."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel

from quickbooks_mcp import store


def read_only(title: str) -> ToolAnnotations:
    """Annotations for a tool that only reads."""
    return ToolAnnotations(title=title, readOnlyHint=True)


def additive(title: str) -> ToolAnnotations:
    """Annotations for a write that only creates new records."""
    return ToolAnnotations(title=title, readOnlyHint=False, destructiveHint=False, openWorldHint=False)


def destructive(title: str) -> ToolAnnotations:
    """Annotations for a write that updates, deletes or irreversibly transitions records."""
    return ToolAnnotations(title=title, readOnlyHint=False, destructiveHint=True, openWorldHint=False)


def compact(values: dict[str, Any]) -> dict[str, Any]:
    """Drop keys whose value is None (argument not supplied)."""
    return {key: value for key, value in values.items() if value is not None}


def dump(model: BaseModel | dict[str, Any] | None) -> dict[str, Any]:
    if model is None:
        return {}
    if isinstance(model, BaseModel):
        return model.model_dump(exclude_none=True)
    return compact(dict(model))


def require(condition: Any, message: str) -> None:
    if not condition:
        raise ToolError(message)


def require_text(value: str | None, arg: str) -> str:
    text = (value or "").strip()
    if not text:
        raise ToolError(f"Argument '{arg}' is required and cannot be blank.")
    return text


def one_of(value: str | None, allowed: tuple[str, ...], arg: str, *, case_insensitive: bool = True) -> str | None:
    """``value`` as the allowed spelling, or a tool error listing the allowed values; None stays None."""
    if value is None:
        return None
    for option in allowed:
        if value == option or (case_insensitive and value.strip().lower() == option.lower()):
            return option
    raise ToolError(f"Argument '{arg}' must be one of: {', '.join(repr(o) for o in allowed)} (got {value!r}).")


def nothing_to_change(changes: dict[str, Any], tool: str) -> None:
    if not changes:
        raise ToolError(f"Nothing to update: pass at least one field to change ({tool}).")


def blank_to_none(changes: dict[str, Any]) -> dict[str, Any]:
    """An empty string clears a text field: the UI sends null for an emptied input."""
    return {key: (None if isinstance(value, str) and value == "" else value) for key, value in changes.items()}


def path_text(value: str, arg: str, label: str) -> str:
    """Free text (an invoice number, ...) as one segment of a feature route's path, percent-encoded.

    The proxy in front of the backend decodes escapes (``%2f`` included) and resolves '..' before
    routing, so encoding alone would not keep ``'../../state'`` on its route: a value that is
    blank, only dots, or holds '/', '\\', '%', '?', '#' or a control character is refused before
    any request, in the words of a lookup that found nothing (the shipped invoice numbers are
    digits, and a '/' would split the route once the proxy decodes it anyway). Everything else is
    encoded with ``quote(safe="")``, so a legitimate value is sent as before.
    """
    text = str(value)
    if (not text.strip().strip(".") or any(ch in "/\\%?#" or ord(ch) < 32 or ord(ch) == 127 for ch in text)):
        shown = repr(text) if len(text) <= 60 else repr(text[:57]) + "..."
        raise ToolError(f"{label} not found: {shown} cannot be one (argument '{arg}' may not be blank or "
                        "hold '/', '\\', '%', '?', '#' or control characters).")
    return quote(text, safe="")


def money(value: Any) -> float:
    return round(float(value or 0.0) + 0.0, 2)


async def require_found(path: str, label: str, arg: str, row_id: Any) -> dict[str, Any]:
    """A record from its detail route, or a tool error naming the argument that was wrong."""
    data = await store.fetch(path, missing_ok=True)
    if not isinstance(data, dict):
        raise ToolError(f"{label} not found: no {label.lower()} with id {row_id} (argument '{arg}').")
    return data


def result(status: str, label: str, record: Any = None, **extra: Any) -> dict[str, Any]:
    out: dict[str, Any] = {"status": status, "message": f"{label} {status}."}
    if record is not None:
        out["record"] = record
    out.update(compact(extra))
    return out


def pick(row: dict[str, Any], fields: tuple[str, ...]) -> dict[str, Any]:
    return {name: row.get(name) for name in fields if name in row}
