"""Superset MCP endpoint — everything the web UI can do, from the backend's HTTP routes alone.

``zoom_mcp.server`` is a declared 1:1 clone of Zoom's own MCP server: exactly 7 tools, Zoom's
schemas, Zoom's ``tools/list`` order, served at ``/mcp/zoom/streamable``, backed by SQLite. That
contract is not touched, and that module is not imported for its tools here.

This module serves a second endpoint at ``/mcp`` built for the environment the tasks run in: a
container that holds nothing but this package and ``RL_BACKEND_URL``. It has no database, no
``app.config`` and no credential; every tool, reads included, goes through the app's own
feature routes. It serves the scheduling, in-meeting, recording, transcript, summary, survey
and profile tools, plus the five Zoom-catalog tools those routes can answer (same names, Zoom's
schemas, Zoom's error codes — see ``superset_tools/zoom_compat_tools.py``).

Run:
    RL_BACKEND_URL=http://127.0.0.1:8000 \
      python -m zoom_mcp.superset_server --transport streamable-http --host 0.0.0.0 --port 8002

* path ``/mcp`` and default port ``8002``;
* every tool carries a human ``title`` annotation;
* the tools report failures as readable tool errors (the five Zoom-catalog tools keep Zoom's
  ``-32603 Call handle error`` for a missing or mistyped argument);
* reachable behind a reverse proxy with any ``Host`` header (DNS-rebinding check disabled);
* ``MCP_TOOL_PROFILE=tasks`` serves only the tools listed in ``profiles/tasks.json`` and refuses
  calls to the others (``_apply_tool_profile``); unset, empty or ``full`` serves every tool;
* ``initialize`` returns ``INSTRUCTIONS``: which application this is, the eight of the
  workspace, where the workspace's own current date is read, and how to find things here;
* an input may also be passed under its sibling tools' spelling, and a whole number where a
  string is asked for (``superset_tools/_arguments.py``); the schemas show one name each.
"""

from __future__ import annotations

import argparse
import copy
from typing import Any

import mcp.types as mcp_types
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import ValidationError

from zoom_mcp import config
from zoom_mcp import server as clone_server
from zoom_mcp.superset_tools import _arguments as arguments_as_sent

STREAMABLE_HTTP_PATH = "/mcp"
DEFAULT_PORT = 8002

# Returned at ``initialize``. It names reading tools only, which every tool profile serves.
INSTRUCTIONS = (
    "This is the practice's Zoom; the practice workspace has eight applications, each with its "
    "own server: QuickBooks, TaxJar, Excel, WhatsApp, Zoom, Word, Acrobat, Outlook. The "
    "workspace has its own current date, which is not the terminal's clock: "
    "check_backend_status returns it as backend_time (list_meetings repeats it as "
    "current_time).\n\n"
    "Every tool acts as the signed-in user (get_my_profile) and reads or changes what the app's "
    "own pages do.\n"
    "- Meetings: list_meetings finds them (query matches the topic, the description and the "
    "invitees' names and emails; many meetings share a topic, so narrow by date). get_meeting "
    "gives one meeting's settings and, under related, the summaries, recordings and transcripts "
    "captured from it.\n"
    "- Meeting summaries: list_summaries lists them, newest first. Its search is the Summaries "
    "page's search box — the topic, or the ID that page shows — and does not look inside a "
    "summary: a client's name that is not in a topic finds nothing there. get_summary reads one "
    "summary section by section (Overview, Key Topics, Action Items, Q&A Highlights and Next "
    "Steps, where the summary has them).\n"
    "- What was said: get_recording_transcript (a recording's transcript and the chat captured "
    "with it), get_transcript (a transcript of the Transcripts tab), list_chat_messages (a "
    "meeting's chat).\n"
    "Dates and times are the app's stored wall-clock values (a meeting's start is in the "
    "meeting's own time zone); nothing is converted. A list that holds more than it returned "
    "says so: next_offset or next_page_token is set (pass it back for the next part), has_more "
    "is true, or total is larger than the rows returned. search_zoom alone cannot; its "
    "description says how to tell."
)

# The app stores times without a zone and its pages print them as stored (a meeting's start is
# wall-clock time in the meeting's own time zone). Zoom's result format puts a "Z" on them all
# the same, so every catalog tool that shows a time says what it is.
_LOCAL_TIMES = (
    " Times are the app's stored wall-clock times, exactly as its pages show them (a meeting's "
    "start is in the meeting's own time zone); the trailing `Z` is only Zoom's format, nothing "
    "is converted to UTC."
)

# Where a Zoom-catalog tool behaves differently here, its description says so.
_COMPAT_NOTES: dict[str, str] = {
    "get_meeting_assets": (
        "\n\nOn this server `meetingId` is the 11-digit meeting number of one of the signed-in "
        "user's meetings (a recording uuid also works). `meeting_summary.summary_plain_text` and "
        "`summary_markdown` hold the whole summary, every section in the order its page shows "
        "them (Overview, Key Topics, Action Items, Q&A Highlights and Next Steps, where the "
        "summary has them); `summary` is the Overview alone and `next_steps` the Next Steps "
        "lines. `meeting_transcript."
        "transcript_items` is the meeting's transcript, each line as `Speaker: words`. "
        "Whiteboards, docs, the agenda document and my_notes are always empty: the app has no "
        "such pages. get_summary reads a summary section by section; get_recording_transcript "
        "also returns the chat captured with a recording." + _LOCAL_TIMES
    ),
    "get_recording_resource": (
        "\n\nOn this server `summaries[].items` are the sections of the meeting's summary "
        "(`label` is the section title, e.g. Action Items) and every transcript `timeline` line "
        "reads `Speaker: words`."
    ),
    "recordings_list": (
        "\n\nOn this server the tool always lists the signed-in user's recordings: there is "
        "no `userId` input, and `id` is the 11-digit number of the meeting that was recorded. "
        "Newest first, `page_size` at a time; `next_page_token` is empty on the last page."
        + _LOCAL_TIMES
    ),
    "search_meetings": (
        "\n\nOn this server the search covers the meetings the signed-in user hosts; `q` "
        "matches the topic and the description. Newest first, `page_size` at a time: when "
        "`next_page_token` is not empty there are more meetings, and passing it back with the "
        "same filters returns the next page. list_meetings lists the same meetings in shorter "
        "rows and also matches invitees." + _LOCAL_TIMES
    ),
    "search_zoom": (
        "\n\nOn this server `chat` searches the in-meeting chat of the signed-in user's "
        "meetings (`hsession_id` is the meeting number). The app has no Zoom Docs route, so "
        "`zoom_doc` returns no results. Nothing else is searched: for meeting topics and "
        "descriptions use search_meetings or list_meetings, for summaries list_summaries and "
        "get_summary, for what was said get_recording_transcript or get_transcript. A result "
        "is one meeting with all of its matching messages; at most `page_size` meetings come "
        "back (default 10, up to 100), the latest chat first, and Zoom's result has no field "
        "to say more exist — when exactly `page_size` meetings return, raise it or narrow with "
        "the chat filters." + _LOCAL_TIMES
    ),
}


def _error_result(message: str) -> mcp_types.ServerResult:
    return mcp_types.ServerResult(
        mcp_types.CallToolResult(
            content=[mcp_types.TextContent(type="text", text=message)],
            isError=True,
        )
    )


def _argument_problems(tool: Any, arguments: dict[str, Any]) -> list[str]:
    """Explain, per argument, why a call does not match the tool's signature.

    Uses the same pre-parse + Pydantic model FastMCP itself validates with, so anything FastMCP
    would coerce (e.g. a JSON list passed as a string) is still accepted here.
    """
    schema = tool.parameters if isinstance(tool.parameters, dict) else {}
    properties = schema.get("properties", {})
    problems: list[str] = []
    unknown = sorted(set(arguments) - set(properties))
    if unknown:
        valid = ", ".join(sorted(properties)) or "(none)"
        problems.append(f"unknown argument(s) {', '.join(unknown)} — valid arguments are: {valid}")
    known = {k: v for k, v in arguments.items() if k in properties}
    try:
        tool.fn_metadata.arg_model.model_validate(tool.fn_metadata.pre_parse_json(known))
    except ValidationError as exc:
        for err in exc.errors(include_url=False, include_context=False, include_input=False):
            where = ".".join(str(p) for p in err.get("loc", ()))
            message = str(err.get("msg", "invalid value"))
            if err.get("type") == "missing":
                problems.append(f"missing required argument '{where}'")
            elif where:
                problems.append(f"argument '{where}': {message}")
            else:
                problems.append(message)
    return problems


def _patch_superset_call_handler(mcp: FastMCP, clone_names: set[str]) -> None:
    """Zoom-catalog tools keep Zoom's call contract; every other tool gets readable errors."""
    low_level = mcp._mcp_server  # noqa: SLF001
    base_handler = low_level.request_handlers[mcp_types.CallToolRequest]
    clone_server._patch_tool_handler(mcp)  # noqa: SLF001
    clone_handler = low_level.request_handlers[mcp_types.CallToolRequest]

    async def dispatch(req: mcp_types.CallToolRequest) -> mcp_types.ServerResult:
        name = req.params.name
        served = mcp._tool_manager._tools.get(name)  # noqa: SLF001
        if served is not None and req.params.arguments:
            # The same input under a sibling tool's spelling, or a meeting number passed on as
            # the JSON number another tool returned it as: accepted, the schema is unchanged.
            shown = served.parameters.get("properties", {}) if isinstance(served.parameters, dict) else {}
            sent = req.params.arguments
            for key, value in list(sent.items()):
                if isinstance(value, float) and value.is_integer():
                    sent[key] = int(value)
            clash = arguments_as_sent.apply_aliases(name, shown, sent)
            if clash:
                return _error_result(f"Invalid arguments for tool '{name}': {clash}")
            arguments_as_sent.numbers_to_strings(shown, sent)
        if name in clone_names:
            # Zoom's handler ignores arguments it does not know. Refuse them instead, so that an
            # input this endpoint dropped (recordings_list `userId`) cannot look as if it worked.
            schema = getattr(mcp._tool_manager._tools.get(name), "parameters", None)  # noqa: SLF001
            known = set((schema or {}).get("properties", {})) if isinstance(schema, dict) else set()
            unknown = sorted(set(req.params.arguments or {}) - known)
            if unknown:
                valid = ", ".join(sorted(known)) or "(none)"
                return _error_result(
                    f"Invalid arguments for tool '{name}': unknown argument(s) {', '.join(unknown)} "
                    f"— valid arguments are: {valid}"
                )
            return await clone_handler(req)

        tool = mcp._tool_manager._tools.get(name)  # noqa: SLF001
        if tool is None:
            return _error_result(
                f"Unknown tool '{name}'. Call tools/list to see the tools this server offers."
            )
        arguments = req.params.arguments or {}
        req.params.arguments = arguments

        problems = _argument_problems(tool, arguments)
        if problems:
            return _error_result(f"Invalid arguments for tool '{name}': " + "; ".join(problems))

        result = await base_handler(req)
        inner = result.root
        if getattr(inner, "isError", False) and getattr(inner, "content", None):
            for block in inner.content:
                text = getattr(block, "text", "")
                if "validation error" in text and "pydantic" in text.lower():
                    # Never leak a Pydantic dump; the schema check above covers real cases.
                    block.text = f"Invalid arguments for tool '{name}'. Check the tool's input schema."
        return result

    low_level.request_handlers[mcp_types.CallToolRequest] = dispatch


def _pin_compat_schemas(mcp: FastMCP) -> None:
    """Zoom's schemas, minus the one input that would let a caller pick whose data is read."""
    tools = mcp._tool_manager._tools  # noqa: SLF001
    listing = tools.get("recordings_list")
    if listing is not None and isinstance(listing.parameters, dict):
        schema = copy.deepcopy(listing.parameters)
        schema.get("properties", {}).pop("userId", None)
        schema["required"] = [name for name in schema.get("required", []) if name != "userId"]
        listing.parameters = schema
    if listing is not None:
        # Zoom's text goes on to explain `userId` / `me` and bearer tokens: not true here.
        listing.description = listing.description.split("\n\n")[0].rstrip()
    for name, note in _COMPAT_NOTES.items():
        tool = tools.get(name)
        if tool is not None:
            tool.description = f"{tool.description}{note}"


def _without_refs(node: Any, defs: dict[str, Any], open_refs: tuple[str, ...] = ()) -> Any:
    """A copy of a JSON-schema node with every ``#/$defs/<name>`` reference replaced by its target."""
    if isinstance(node, list):
        return [_without_refs(item, defs, open_refs) for item in node]
    if not isinstance(node, dict):
        return node
    ref = node.get("$ref")
    if isinstance(ref, str):
        name = ref.removeprefix("#/$defs/")
        if name == ref or name not in defs or name in open_refs:
            raise LookupError(ref)  # not a local definition, or one that contains itself
        target = _without_refs(defs[name], defs, (*open_refs, name))
        return {**target, **{k: _without_refs(v, defs, open_refs) for k, v in node.items() if k != "$ref"}}
    return {k: _without_refs(v, defs, open_refs) for k, v in node.items() if k != "$defs"}


def _inline_schema_refs(mcp: FastMCP) -> None:
    """Advertise nested inputs in place, not through ``$defs`` / ``$ref``.

    Pydantic describes a model-typed argument (an interpreter row, a recurrence rule, a survey
    question) as a reference into ``$defs``. Some model APIs refuse a function schema that
    holds references, so each one is replaced by a copy of what it points to. What a caller
    may pass is unchanged: arguments are validated by the tool's argument model, not by this
    schema. A schema that cannot be inlined (a definition containing itself) is left as it is.
    """
    for tool in mcp._tool_manager._tools.values():  # noqa: SLF001
        schema = tool.parameters
        if not isinstance(schema, dict) or not isinstance(schema.get("$defs"), dict):
            continue
        try:
            tool.parameters = _without_refs(schema, schema["$defs"])
        except LookupError:
            continue


def _apply_tool_profile(mcp: FastMCP) -> None:
    """``MCP_TOOL_PROFILE``: serve only the tools of the named profile and refuse the others.

    The one place a profile takes effect — after every tool is registered and every handler
    is in place, before the server serves. With no profile (unset, empty or ``full``) it does
    nothing at all. With one, the tools outside its list (``profiles/<profile>.json``) are
    taken out of the registry, so ``tools/list`` no longer shows them, and a call to one of
    them is answered with a tool error that names the profile. The tools that stay are not
    touched: same names, descriptions, schemas, behaviour and order.
    """
    profile = config.tool_profile()
    if profile == config.FULL_PROFILE:
        return
    registry = mcp._tool_manager._tools  # noqa: SLF001
    kept = config.profile_tools(profile)
    unknown = sorted(set(kept) - set(registry))
    if unknown:
        raise config.ConfigError(
            f"tool profile {profile!r} ({config.profile_path(profile)}) names tools this "
            f"server does not have: {', '.join(unknown)}."
        )
    outside = frozenset(registry) - frozenset(kept)
    for name in outside:
        del registry[name]

    low_level = mcp._mcp_server  # noqa: SLF001
    serve = low_level.request_handlers[mcp_types.CallToolRequest]

    async def profiled(req: mcp_types.CallToolRequest) -> mcp_types.ServerResult:
        name = req.params.name
        if name in outside:
            return _error_result(
                f"Tool '{name}' is not part of the active tool profile '{profile}' "
                f"(MCP_TOOL_PROFILE={profile}), so this server does not run it. "
                "Call tools/list to see the tools that are available."
            )
        return await serve(req)

    low_level.request_handlers[mcp_types.CallToolRequest] = profiled


def build_server(host: str = "127.0.0.1", port: int = DEFAULT_PORT) -> FastMCP:
    """Create the superset server: Zoom-catalog tools first (Zoom's order), then the rest."""
    mcp = FastMCP(
        "zoom-superset",
        instructions=INSTRUCTIONS,
        host=host,
        port=port,
        streamable_http_path=STREAMABLE_HTTP_PATH,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    from zoom_mcp.superset_tools import register_superset_tools
    from zoom_mcp.superset_tools.zoom_compat_tools import register_zoom_compat_tools

    register_zoom_compat_tools(mcp)
    compat_names = set(mcp._tool_manager._tools)  # noqa: SLF001
    clone_server._apply_schema_overrides(mcp)  # noqa: SLF001
    _pin_compat_schemas(mcp)

    register_superset_tools(mcp)
    _inline_schema_refs(mcp)

    clone_server._reorder_tools(mcp)  # noqa: SLF001
    _patch_superset_call_handler(mcp, compat_names)
    clone_server._patch_list_handler(mcp)  # noqa: SLF001
    _apply_tool_profile(mcp)
    return mcp


def main() -> None:
    """CLI entry point — supports stdio and streamable-http transports."""
    parser = argparse.ArgumentParser(description="Zoom superset MCP server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
        help="Transport mode (default: stdio)",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host for streamable-http")
    parser.add_argument(
        "--port", type=int, default=DEFAULT_PORT, help="Bind port for streamable-http"
    )
    args = parser.parse_args()

    try:
        server = build_server(host=args.host, port=args.port)
    except config.ConfigError as exc:
        raise SystemExit(f"zoom superset MCP server not started: {exc}") from None

    if args.transport == "streamable-http":
        import uvicorn
        from starlette.middleware.cors import CORSMiddleware

        app = server.streamable_http_app()
        app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_methods=["*"],
            allow_headers=["*"],
            expose_headers=["mcp-session-id"],
        )
        uvicorn.run(app, host=args.host, port=args.port)
    else:
        server.run(transport="stdio")


if __name__ == "__main__":
    main()
