"""QuickBooks MCP server entry point (FastMCP).

    PYTHONPATH=mcp_gdpval/src python -m quickbooks_mcp.server \
        --transport streamable-http --host 0.0.0.0 --port 8001

Streamable-HTTP is served at ``/mcp``; ``--transport stdio`` is also supported.
Configuration is by environment only (see ``config.py``): ``RL_BACKEND_URL``, and
``MCP_TOOL_PROFILE`` to serve a named subset of the tools (see ``tool_profile.py``).
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import TextContent
from pydantic import ValidationError

from quickbooks_mcp import client, schema_compat, tool_profile as profile

SERVER_NAME = "quickbooks"
STREAMABLE_HTTP_PATH = "/mcp"

INSTRUCTIONS = (
    "This is the practice's QuickBooks; the practice workspace has eight applications, each with its own server: "
    "QuickBooks, TaxJar, Excel, WhatsApp, Zoom, Word, Acrobat, Outlook. "
    "The workspace has its own current date, which is not the terminal's clock: get_backend_status returns it "
    "(`backend_today`), and every default date, overdue flag and relative period ('this month', 'last 12 months') "
    "of these tools is worked out against it. "
    "The tools cover the company's books kept here: customers, vendors, contractors, employees, invoices, estimates, "
    "credit memos, sales and refund receipts, payments received, delayed charges and credits, expenses, bills and "
    "bill payments, checks, bank feed transactions and bank rules, the chart of accounts and account registers, "
    "reconciliations, products and services, mileage, time, tasks, recurring templates, statements, reports and "
    "settings. "
    "Use the list_* tools (or search_records for a name or document number) to find record ids, and the get_* tools to "
    "read one record as its page shows it, with its lines. Content the app shows only on a separate tab or panel "
    "(customer and vendor notes and their comments, an account's register, a reconciliation's items, a bank "
    "transaction's split lines, a vendor's transaction history, reports) has its own tool. A list_* tool returns one "
    "page: `total` counts every match, `has_more` says whether rows remain and `offset` reaches them. "
    "Dates you pass are ISO 'YYYY-MM-DD'. Amounts are plain numbers. Every tool goes through the same backend route "
    "the web UI uses, so validation messages are returned verbatim, and every write is made as the app's signed-in "
    "user (see get_backend_status). A read the backend fails to answer is tried again by the server; if it still "
    "fails the error says so and the same call can be repeated."
)

# Names callers reach for in place of the one a tool's schema shows. Both are accepted; tools/list shows one.
_ARGUMENT_ALIASES: dict[str, tuple[str, ...]] = {
    "date_from": ("start_date", "from_date", "date_start"),
    "date_to": ("end_date", "to_date", "date_end"),
    "search": ("query", "q"),
    "query": ("search", "q"),
    "sort_by": ("order_by", "sort"),
    "sort_dir": ("sort_order", "order", "direction"),
}


def _with_aliases(name: str, schema: dict[str, Any], arguments: dict[str, Any]) -> dict[str, Any]:
    """Arguments with an accepted other name replaced by the name the tool's schema shows.

    A list tool's date range, search text and sort answer to the usual other names, and
    the one id a ``get_<record>`` tool takes also answers to ``id`` and ``<record>_id``
    (``get_journal_entry(journal_entry_id=..)`` for ``entry_id``). A name the tool has
    as an argument of its own is never treated as another name, and when both names
    are given nothing is replaced, so the call is refused as usual.
    """
    allowed = set(schema.get("properties", {}))
    other_names: dict[str, str] = {}
    for shown, others in _ARGUMENT_ALIASES.items():
        if shown in allowed:
            for other in others:
                if other not in allowed:
                    other_names.setdefault(other, shown)
    required = list(schema.get("required", []))
    if name.startswith("get_") and len(required) == 1 and required[0].endswith("_id"):
        for other in ("id", f"{name[4:]}_id"):
            if other not in allowed:
                other_names.setdefault(other, required[0])
    replaced = dict(arguments)
    for other, shown in other_names.items():
        if other in replaced and shown not in replaced:
            replaced[shown] = replaced.pop(other)
    return replaced


def _compact_text(result: Any) -> Any:
    """A tool's JSON result with its text block written without indentation.

    FastMCP pretty-prints a structured result into the text block, which adds about a third to its size for no
    information. The value is unchanged: the text block still parses to exactly the structured content.
    """
    if not (isinstance(result, tuple) and len(result) == 2):
        return result
    content, structured = result
    if isinstance(structured, dict) and isinstance(content, list) and len(content) == 1 and isinstance(content[0], TextContent):
        text = json.dumps(structured, ensure_ascii=False, separators=(",", ":"))
        try:
            text.encode("utf-8")
        except UnicodeEncodeError:  # a lone surrogate in stored text: escape instead of failing
            text = json.dumps(structured, ensure_ascii=True, separators=(",", ":"))
        return [TextContent(type="text", text=text)], structured
    return result


def _format_validation_error(tool: str, error: ValidationError) -> str:
    """Turn a Pydantic argument error into one line per bad argument."""
    problems: list[str] = []
    for item in error.errors(include_url=False, include_context=False):
        location = ".".join(str(part) for part in item.get("loc", ())) or "(arguments)"
        kind = item.get("type", "")
        if kind == "missing":
            problems.append(f"'{location}' is required")
            continue
        message = str(item.get("msg", "invalid value"))
        value = item.get("input")
        shown = repr(value) if isinstance(value, (str, int, float, bool)) or value is None else type(value).__name__
        if len(shown) > 80:
            shown = shown[:77] + "..."
        problems.append(f"'{location}': {message} (got {shown})")
    return f"Invalid arguments for {tool}: " + "; ".join(problems)


class QuickBooksMCP(FastMCP):
    """FastMCP with agent-readable argument errors.

    FastMCP reports a bad argument as the raw Pydantic dump and silently ignores
    unknown argument names. Here both become a short tool error naming the argument,
    after the usual other names of an argument have been accepted (``_with_aliases``).
    A result's text block is compact JSON (``_compact_text``).
    """

    # Set by build_server(); the default serves every tool.
    tool_profile: profile.ActiveProfile = profile.ActiveProfile()

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        refusal = self.tool_profile.refusal(name)
        if refusal is not None:
            raise ToolError(refusal)
        tool = self._tool_manager.get_tool(name)
        if tool is None:
            known = ", ".join(sorted(t.name for t in self._tool_manager.list_tools()))
            raise ToolError(f"Unknown tool '{name}'. Available tools: {known}")
        arguments = _with_aliases(name, tool.parameters or {}, arguments or {})
        allowed = set((tool.parameters or {}).get("properties", {}))
        unknown = sorted(set(arguments) - allowed)
        if unknown:
            raise ToolError(
                f"Unknown argument(s) for {name}: {', '.join(unknown)}. "
                f"Valid arguments: {', '.join(sorted(allowed)) or '(none)'}"
            )
        try:
            return _compact_text(await super().call_tool(name, arguments))
        except ToolError as exc:
            cause = exc.__cause__
            if isinstance(cause, ValidationError):
                raise ToolError(_format_validation_error(name, cause)) from None
            if isinstance(cause, ToolError):
                # Raised on purpose by the tool: pass its message through unwrapped.
                raise ToolError(str(cause)) from None
            if cause is not None:
                raise ToolError(client._scrub(f"{name} failed: {type(cause).__name__}: {cause}")) from None
            raise


def build_server(host: str = "127.0.0.1", port: int = 8001) -> FastMCP:
    """Create the server, register every tool, then apply the tool profile (``MCP_TOOL_PROFILE``).

    Raises ``profile.ToolProfileError`` when the requested profile cannot be served.
    """
    mcp = QuickBooksMCP(
        SERVER_NAME,
        instructions=INSTRUCTIONS,
        host=host,
        port=port,
        streamable_http_path=STREAMABLE_HTTP_PATH,
        # Reached through a reverse proxy with an arbitrary Host header.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    from quickbooks_mcp.tools import register_all_tools

    register_all_tools(mcp)
    # Listed input schemas carry their line models inline (no $ref / $defs).
    schema_compat.inline_all(mcp)
    # The one place the tool profile is applied: after registration, before anything is served.
    mcp.tool_profile = profile.apply(mcp)
    return mcp


def main() -> None:
    parser = argparse.ArgumentParser(description="QuickBooks MCP server")
    parser.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host for streamable-http")
    parser.add_argument("--port", type=int, default=8001, help="Bind port for streamable-http")
    args = parser.parse_args()

    try:
        server = build_server(host=args.host, port=args.port)
    except profile.ToolProfileError as exc:
        print(f"quickbooks-mcp: not starting: {exc}", file=sys.stderr)
        sys.exit(2)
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
        uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    else:
        server.run(transport="stdio")


if __name__ == "__main__":
    main()
