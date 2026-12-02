"""Other names callers use for an argument, accepted next to the name the schema shows.

The tools of this server grew in three rounds and name the same thing differently: the
document is ``filename`` on most tools, ``document_name_or_id`` on the two original comment
tools and ``source_filename`` on ``copy_document``; the replacement text is ``replace_text``
on ``search_and_replace`` and ``replace_with`` on ``replace_text``.  Benchmark runs lost calls
to exactly these differences (``document_id`` where ``filename`` was wanted, ``replace_text``
where ``replace_with`` was wanted, a numeric id where a string was wanted).

This middleware runs before a tool's arguments are validated and

* renames an argument given under another known name to the name the tool declares
  (``tools/list`` keeps showing one name per argument; nothing is renamed or removed there);
* turns a number given for a document or comment id into its text, because those arguments
  are declared as strings ("12" or a title) and callers pass the id as the number they read.

Only arguments the tool does not declare are renamed, and only when the declared argument is
absent from the call, so a call that was valid before is passed on untouched.  An alias that
disagrees with the declared argument given in the same call is rejected instead of guessed.
"""

from __future__ import annotations

import logging
from typing import Any, Iterable, Mapping

from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import Middleware, MiddlewareContext

logger = logging.getLogger(__name__)

# Other names for "which document", tried in this order.
DOCUMENT_ALIASES: tuple[str, ...] = (
    "document_id", "document_name_or_id", "filename", "document", "doc_id", "document_name", "doc", "file_name",
)
# The argument that names an existing document, by the order of preference per tool.
_DOCUMENT_ARGUMENTS: tuple[str, ...] = ("filename", "document_name_or_id", "source_filename")
# Tools whose ``filename`` is not an existing document (create_document: the new title).
_NO_DOCUMENT_ARGUMENT: frozenset[str] = frozenset({"create_document"})

# Per tool: declared argument -> other names accepted for it.
TOOL_ALIASES: dict[str, dict[str, tuple[str, ...]]] = {
    # the two replace tools take each other's names, and the old/new pair callers guessed
    "replace_text": {
        "find_text": ("old_text", "search_text", "text_to_find", "find", "search"),
        "replace_with": ("replace_text", "new_text", "replacement_text", "replacement", "replace"),
    },
    "search_and_replace": {
        "find_text": ("old_text", "search_text", "text_to_find", "find", "search"),
        "replace_text": ("replace_with", "new_text", "replacement_text", "replacement", "replace"),
    },
    "find_text_in_document": {"text_to_find": ("find_text", "search_text", "text", "query")},
    "format_all_occurrences": {"text_to_format": ("text", "find_text")},
    # the comment text is ``newComment`` on the original tools, ``comment`` / ``new_content`` on the later ones
    "create_comment": {"newComment": ("comment", "content", "text", "new_comment")},
    "reply_to_comment": {"newComment": ("comment", "content", "text", "reply", "new_comment")},
    "add_comment_on_text": {
        "comment": ("newComment", "content", "comment_text", "new_comment"),
        "selected_text": ("anchor_text", "target_text", "passage", "quote"),
    },
    "edit_comment": {"new_content": ("content", "newComment", "comment", "text")},
    # titles
    "create_new_document": {"title": ("filename", "name", "document_name")},
    "rename_document": {"new_title": ("title", "new_name", "new_filename")},
    "duplicate_document": {"new_title": ("title", "destination_filename", "new_name")},
    "copy_document": {"destination_filename": ("new_title", "title", "destination", "new_name")},
    # siblings that name the same thing differently
    "insert_header_near_text": {"header_title": ("text", "title", "heading"), "header_style": ("style",)},
    "insert_line_or_paragraph_near_text": {"line_text": ("text", "paragraph_text"), "line_style": ("style",)},
    "insert_numbered_list_near_text": {"list_items": ("items",), "bullet_type": ("list_type",)},
    "add_list": {"target_paragraph_index": ("paragraph_index",)},
    "get_document_version": {"version_number": ("version",)},
}

# String arguments that hold an id: a number given for them is taken as its text.
_ID_TEXT_ARGUMENTS: frozenset[str] = frozenset({*_DOCUMENT_ARGUMENTS, "comment_id"})


def _same(a: Any, b: Any) -> bool:
    return a == b or str(a).strip() == str(b).strip()


async def declared_properties(context: MiddlewareContext, name: str) -> dict[str, Any] | None:
    """The input properties tool *name* declares on this server: name -> JSON schema (``None`` if unknown).

    Read from the server's own tool definition, so it cannot drift from ``tools/list``.
    """
    server = getattr(getattr(context, "fastmcp_context", None), "fastmcp", None)
    if server is None:
        return None
    try:
        tool = await server.get_tool(name)
        properties = (getattr(tool, "parameters", None) or {}).get("properties") or {}
    except Exception:  # noqa: BLE001 - unknown tool or another FastMCP release: the caller copes without
        return None
    return dict(properties) if isinstance(properties, dict) else None


async def declared_arguments(context: MiddlewareContext, name: str) -> tuple[str, ...] | None:
    """The argument names tool *name* declares on this server, in schema order (``None`` if unknown)."""
    properties = await declared_properties(context, name)
    return None if properties is None else tuple(properties)


def _takes_text_only(schema: Any) -> bool:
    """True when an argument is declared as text (``"12"``) and not as a number."""
    if not isinstance(schema, dict):
        return False
    kinds = {schema.get("type")} | {
        option.get("type") for option in schema.get("anyOf") or [] if isinstance(option, dict)
    }
    return "string" in kinds and not kinds & {"integer", "number"}


class ArgumentAliases(Middleware):
    """Accept the other known names of an argument and numeric ids for id strings."""

    def __init__(self, tool_arguments: Mapping[str, Iterable[str]] | None = None) -> None:
        # tool name -> (the argument names it declares, those of them that hold an id as text);
        # filled lazily from the server's own tool definitions unless given (tests: every id
        # argument is then taken as text)
        self._declared: dict[str, tuple[frozenset[str], frozenset[str]]] = {
            name: (frozenset(arguments), frozenset(arguments) & _ID_TEXT_ARGUMENTS)
            for name, arguments in (tool_arguments or {}).items()
        }

    async def _declared_arguments(
        self, context: MiddlewareContext, name: str
    ) -> tuple[frozenset[str], frozenset[str]] | None:
        """The argument names tool *name* declares and its id-as-text arguments, from its definition here."""
        if name not in self._declared:
            properties = await declared_properties(context, name)
            if properties is None:
                return None
            id_text = frozenset(
                key for key in _ID_TEXT_ARGUMENTS & properties.keys() if _takes_text_only(properties[key])
            )
            self._declared[name] = (frozenset(properties), id_text)
        return self._declared[name]

    def rewrite(
        self, name: str, arguments: dict[str, Any], declared: frozenset[str], id_text: frozenset[str] | None = None
    ) -> dict[str, Any]:
        """*arguments* with aliases renamed and numeric ids as text (a new dict)."""
        out = dict(arguments)
        if id_text is None:
            id_text = _ID_TEXT_ARGUMENTS & declared
        aliases: dict[str, tuple[str, ...]] = dict(TOOL_ALIASES.get(name, {}))
        if name not in _NO_DOCUMENT_ARGUMENT:
            target = next((arg for arg in _DOCUMENT_ARGUMENTS if arg in declared), None)
            if target is not None:
                aliases[target] = tuple(a for a in DOCUMENT_ALIASES if a != target) + aliases.get(target, ())
        for target, others in aliases.items():
            if target not in declared:
                continue
            for other in others:
                if other not in out or other in declared:
                    continue  # not given, or an argument of its own on this tool
                value = out.pop(other)
                if target in out:
                    if not _same(out[target], value):
                        raise ToolError(
                            f"Invalid arguments for {name}: '{other}' is another name for '{target}', and the call "
                            f"gives both with different values ({value!r} and {out[target]!r}). Pass '{target}' only."
                        )
                    continue
                out[target] = value
        for key in id_text & out.keys():
            value = out[key]
            if isinstance(value, bool):
                continue
            if isinstance(value, int) or (isinstance(value, float) and value.is_integer()):
                out[key] = str(int(value))
        return out

    async def on_call_tool(self, context: MiddlewareContext, call_next: Any) -> Any:
        message = context.message
        name = getattr(message, "name", None)
        arguments = getattr(message, "arguments", None)
        if not isinstance(name, str) or not isinstance(arguments, dict) or not arguments:
            return await call_next(context)
        known = await self._declared_arguments(context, name)
        if not known or not known[0]:
            return await call_next(context)
        rewritten = self.rewrite(name, arguments, *known)
        if rewritten == arguments:
            return await call_next(context)
        try:
            context = context.copy(message=message.model_copy(update={"arguments": rewritten}))
        except Exception:  # noqa: BLE001 - a message type that cannot be copied: pass the call on as it came
            logger.debug("could not rewrite the arguments of %s", name, exc_info=True)
        return await call_next(context)
