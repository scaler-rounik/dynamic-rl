"""Acrobat MCP server entry point (FastMCP).

Exposes everything a user can do in the Adobe Acrobat RL app's UI as typed tools.
Tools call the app's own backend over HTTP (``RL_BACKEND_URL``, the server's only
input), so the state they write is what the UI would have written. The server
holds no credential and opens no database.

``MCP_TOOL_PROFILE=tasks`` narrows ``tools/list`` to the list in ``profiles/tasks.json``
(see ``acrobat_mcp.profile``); unset, empty or ``full`` offers every tool.

Run::

    PYTHONPATH=mcp/src python -m acrobat_mcp.server --transport streamable-http \
        --host 0.0.0.0 --port 8001          # served at /mcp
    PYTHONPATH=mcp/src python -m acrobat_mcp.server --transport stdio
"""

from __future__ import annotations

import argparse
import logging
from typing import Any

import mcp.types as mcp_types
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import ValidationError

from acrobat_mcp.client import begin_tool_call
from acrobat_mcp.profile import ToolProfileError, apply_tool_profile
from acrobat_mcp.tool_schema import inline_tool_schema_refs

SERVER_NAME = "acrobat"
STREAMABLE_HTTP_PATH = "/mcp"

# The suite's applications, in the order every server of the workspace names them.
WORKSPACE_APPS = ("QuickBooks", "TaxJar", "Excel", "WhatsApp", "Zoom", "Word", "Acrobat", "Outlook")

# Returned at initialize. Some clients repeat it in front of every tool's description, so it is
# kept short, it starts with where the caller is (which application, and that there are seven
# more, each behind its own server), it says which tool gives the workspace's own date, and it
# names only tools that every tool profile offers.
INSTRUCTIONS = (
    "This is the practice's Acrobat; the practice workspace has eight applications, each with its own "
    f"server: {', '.join(WORKSPACE_APPS)}. "
    "The workspace has its own current date, which is not the terminal's clock: get_current_user returns it "
    "(today, current_time). "
    "Acrobat holds the practice's documents (PDFs and images, in folders), what people put on them "
    "(comments, annotations, Fill & Sign entries, text edits) and its e-signature agreements. "
    "Ids are opaque strings: take them from the list_* tools. Page numbers start at 1; positions on a "
    "page are fractions of the page (0..1) from its top-left corner. "
    "list_files, list_recent_items and list_shared_with_me_files are paged: has_more and next_offset say when "
    "there is more, and compact=true is their short form. "
    "To read a document: get_pdf_text gives its text; a page without text (a scan or photo) or an image "
    "file comes back as a picture from get_file_page_image; get_file_content returns the file's bytes. "
    "Who signed an agreement and what they entered is on the agreement: list_agreements, then get_agreement. "
    "You act as the app's signed-in user (get_current_user): what you create is recorded in that name."
)


def _error_result(message: str) -> mcp_types.ServerResult:
    return mcp_types.ServerResult(
        mcp_types.CallToolResult(
            content=[mcp_types.TextContent(type="text", text=message)],
            isError=True,
        )
    )


def _describe_validation_error(tool_name: str, exc: ValidationError) -> str:
    """Turn a Pydantic error into one line per bad argument (no Pydantic dump)."""
    problems: list[str] = []
    for err in exc.errors(include_url=False, include_context=False):
        loc = ".".join(str(part) for part in err.get("loc", ())) or "(arguments)"
        msg = err.get("msg", "invalid value")
        if err.get("type") == "missing":
            problems.append(f"argument '{loc}' is required")
            continue
        given = err.get("input")
        shown = repr(given)
        if len(shown) > 80:
            shown = shown[:77] + "..."
        problems.append(f"argument '{loc}': {msg} (got {shown})")
    return f"Invalid arguments for tool '{tool_name}': " + "; ".join(problems)


def _patch_call_handler(mcp: FastMCP) -> None:
    """Validate arguments up front so bad input comes back as a clear tool error.

    FastMCP validates inside ``Tool.run`` and reports failures as a raw Pydantic
    message. We run the same validation first and answer with one sentence per
    argument; unknown tools and unknown argument names are reported the same way.
    """
    low_level = mcp._mcp_server  # noqa: SLF001
    original = low_level.request_handlers.get(mcp_types.CallToolRequest)
    if original is None:
        return

    async def handler(req: mcp_types.CallToolRequest) -> mcp_types.ServerResult:
        # A failed read is safe to repeat only if this call has sent no change yet: the
        # backend client keeps that record per tool call, and it starts empty here.
        begin_tool_call()
        name = req.params.name
        try:
            tool = mcp._tool_manager._tools.get(name)  # noqa: SLF001
            if tool is None:
                return _error_result(
                    f"Unknown tool '{name}'. Call tools/list to see the available tools."
                )
            arguments: dict[str, Any] = dict(req.params.arguments or {})
            allowed = set(tool.fn_metadata.arg_model.model_fields)
            unknown = sorted(set(arguments) - allowed)
            if unknown:
                return _error_result(
                    f"Invalid arguments for tool '{name}': unknown argument(s) "
                    f"{', '.join(repr(u) for u in unknown)}. Allowed arguments: "
                    f"{', '.join(sorted(allowed)) or '(none)'}."
                )
            try:
                tool.fn_metadata.arg_model.model_validate(tool.fn_metadata.pre_parse_json(arguments))
            except ValidationError as exc:
                return _error_result(_describe_validation_error(name, exc))
        except AttributeError:
            # These are SDK internals (pinned by uv.lock). Should a different SDK build lack
            # them, skip the friendlier pre-check and let the SDK validate as usual.
            pass
        return await original(req)

    low_level.request_handlers[mcp_types.CallToolRequest] = handler


def build_server(host: str = "127.0.0.1", port: int = 8001) -> FastMCP:
    """Create and configure the Acrobat MCP server."""
    # httpx logs every request URL at INFO; signing links carry a token in the path,
    # so keep those lines out of the server log.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    mcp = FastMCP(
        SERVER_NAME,
        instructions=INSTRUCTIONS,
        host=host,
        port=port,
        streamable_http_path=STREAMABLE_HTTP_PATH,
        # Served behind a reverse proxy under an arbitrary Host header.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    from acrobat_mcp.tools import register_all_tools

    register_all_tools(mcp)
    inline_tool_schema_refs(mcp)  # input schemas are listed written out, without $ref / $defs
    _patch_call_handler(mcp)
    # MCP_TOOL_PROFILE: the one place where the tool list is narrowed (a no-op for "full").
    apply_tool_profile(mcp)
    return mcp


def main() -> None:
    """CLI entry point - stdio and streamable-http transports."""
    parser = argparse.ArgumentParser(description="Acrobat MCP server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
        help="Transport mode (default: stdio)",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host for streamable-http")
    parser.add_argument("--port", type=int, default=8001, help="Bind port for streamable-http")
    args = parser.parse_args()

    try:
        server = build_server(host=args.host, port=args.port)
    except ToolProfileError as exc:
        # A profile that cannot be served stops the start, with the reason on stderr.
        raise SystemExit(f"acrobat_mcp.server: {exc}") from exc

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
