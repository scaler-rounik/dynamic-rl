"""Arguments as callers really send them: a second spelling, a number for a string.

Sibling tools of this server name the same thing differently — the Zoom-catalog tools take
``meetingId`` where every other tool takes ``meeting_id``; one list filters with ``query``,
the next with ``search``; a summary is ``summary_id`` but a recording is ``recording`` — and
the Zoom-catalog tools hand out meeting numbers as JSON numbers that the other tools want as
strings. A caller who has just used one tool guesses the other's spelling from it.

Both spellings are therefore accepted. Nothing is renamed and the advertised schema is
unchanged: it shows one name per input, and an alias is rewritten to that name before the
call is checked against it. No alias names an actor or a timestamp.
"""

from __future__ import annotations

from typing import Any

# Per tool: {alias: the input the schema shows}. Text filters first.
_BY_TOOL: dict[str, dict[str, str]] = {
    "list_summaries": {"query": "search"},
    "list_meetings": {"search": "query"},
    "search_users": {"search": "query"},
    "list_field_options": {"search": "query"},
    "list_surveys": {"query": "name", "search": "name"},
}
# For every tool that has the input on the right and not the one on the left.
_BY_INPUT: tuple[tuple[str, str], ...] = (
    ("meetingId", "meeting_id"),
    ("meeting_id", "meetingId"),
    ("recording_id", "recording"),
    ("recording_ids", "recordings"),
    ("transcript_id", "transcript"),
    ("transcript_ids", "transcripts"),
)


def aliases_for(tool_name: str, properties: dict[str, Any]) -> dict[str, str]:
    """The aliases one tool accepts, given the inputs its schema shows."""
    found = {alias: name for alias, name in _BY_TOOL.get(tool_name, {}).items() if name in properties}
    for alias, name in _BY_INPUT:
        if name in properties and alias not in properties:
            found[alias] = name
    return found


def apply_aliases(tool_name: str, properties: dict[str, Any], arguments: dict[str, Any]) -> str | None:
    """Rewrite aliases in ``arguments`` in place; return a problem text when both spellings
    of one input were passed with different values."""
    for alias, name in aliases_for(tool_name, properties).items():
        if alias not in arguments:
            continue
        value = arguments.pop(alias)
        if name in arguments and arguments[name] != value:
            return f"'{alias}' and '{name}' are the same input; pass only '{name}'"
        arguments[name] = value
    return None


def _takes_string(schema: Any) -> bool:
    """True for an input that takes a string and no number."""
    if not isinstance(schema, dict):
        return False
    if schema.get("type") == "string":
        return True
    kinds = {option.get("type") for option in schema.get("anyOf") or [] if isinstance(option, dict)}
    return "string" in kinds and not kinds & {"integer", "number"}


def _takes_strings(schema: Any) -> bool:
    if not isinstance(schema, dict):
        return False
    if schema.get("type") == "array":
        return _takes_string(schema.get("items"))
    return any(
        isinstance(option, dict) and option.get("type") == "array" and _takes_string(option.get("items"))
        for option in schema.get("anyOf") or []
    )


def _is_number(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def numbers_to_strings(properties: dict[str, Any], arguments: dict[str, Any]) -> None:
    """A whole number passed where the schema asks for a string becomes that string, in place.

    search_meetings and recordings_list return a meeting number as a JSON number; get_meeting,
    get_meeting_assets and the rest take it as a string. Passing on what was received must work.
    """
    for name, value in list(arguments.items()):
        schema = properties.get(name)
        if _is_number(value) and _takes_string(schema):
            arguments[name] = str(value)
        elif isinstance(value, list) and _takes_strings(schema):
            arguments[name] = [str(item) if _is_number(item) else item for item in value]
