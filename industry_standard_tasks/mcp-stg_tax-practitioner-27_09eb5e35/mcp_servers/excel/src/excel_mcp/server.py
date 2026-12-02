"""Excel RL MCP server entry point (FastMCP, stdio or streamable-HTTP at ``/mcp``).

Run:  PYTHONPATH=mcp/src python -m excel_mcp.server --transport streamable-http --host 0.0.0.0 --port 8001

``MCP_TOOL_PROFILE=tasks`` serves only the tools of ``profiles/tasks.json`` (see ``profile.py``).
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Sequence
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ContentBlock
from pydantic import ValidationError

from excel_mcp import arguments as argument_names
from excel_mcp import config
from excel_mcp.client import backend
from excel_mcp.errors import ExcelToolError
from excel_mcp.formula import FormulaSyntaxError
from excel_mcp.profile import ActiveProfile, ToolProfileError, apply_tool_profile
from excel_mcp.schema_refs import inline_tool_schema_refs

SERVER_NAME: str = "excel"
STREAMABLE_HTTP_PATH: str = "/mcp"

INSTRUCTIONS: str = (
    "This is the practice's Excel; the practice workspace has eight applications, each with its own "
    "server: QuickBooks, TaxJar, Excel, WhatsApp, Zoom, Word, Acrobat, Outlook. "
    "check_backend_connection returns the workspace's current date and time: the workspace has its own "
    "current date, which is not the terminal's clock, and it is the date this app stamps on what you "
    "create and the date TODAY() gives. "
    "Start with list_workbooks, then get_workbook: it lists every sheet with its id, its tables and "
    "charts, its used range, the rows and columns that are hidden and its filter. read_cells reads "
    "one sheet's grid as the app shows it: values and formulas of the rows and columns on view, a "
    "marker on each cell that carries a note (has_note) or a comment thread (has_comment), and the "
    "row numbers that are hidden. What the grid does not show needs its own step, as in the app: the "
    "text of notes and comments comes from list_notes / list_comments (or read_cells with "
    "include_annotations=true), the cells of hidden rows and columns from read_cells with "
    "include_hidden=true, and conditional-formatting rules from list_conditional_formatting_rules "
    "(Manage Rules) - the grid only shows the colour a rule paints, which read_cells reports with "
    "include_formatting=true. list_shares and list_share_links show who has access (Manage Access); "
    "list_sheet_objects shows the tables, charts, PivotTables, slicers and shapes on a sheet and "
    "read_pivot_table what a PivotTable works out. "
    "set_cell_values writes a whole block of cells in one call and format_cells formats a whole "
    "range. Cells and ranges use A1 notation ('B3', 'A1:D10'); rows and columns given as numbers "
    "are 1-based like the row headers. Everything you create or change is recorded as done by "
    "the app's current user at the app's current time; neither can be chosen."
)


def _format_validation_error(tool: str, exc: ValidationError) -> str:
    """Turn a pydantic argument error into one actionable line per argument."""
    parts: list[str] = []
    for err in exc.errors(include_url=False, include_context=False, include_input=False):
        loc: str = ".".join(str(p) for p in err.get("loc", ())) or "arguments"
        msg: str = str(err.get("msg", "invalid value"))
        if err.get("type") == "missing":
            msg = "this argument is required"
        elif err.get("type") == "unexpected_keyword_argument":
            msg = "unknown argument"
        parts.append(f"{loc}: {msg}")
    return f"Invalid arguments for {tool} - " + "; ".join(parts)


def _without_address(text: str) -> str:
    """An error text with the backend's address, and the name of the setting that holds it, taken out.

    The texts this server writes never carry either; this is for the words of a failure it did
    not foresee. A caller cannot reach the address and must not be invited to try.
    """
    url: str = config.backend_url()
    for needle in (url, url.split("://", 1)[-1], "RL_BACKEND_URL"):
        if needle:
            text = text.replace(needle, "the Excel backend")
    return text


class ExcelFastMCP(FastMCP):
    """FastMCP that reports failures as short, actionable tool errors."""

    # Set once by build_server(); the default serves every tool.
    tool_profile: ActiveProfile = ActiveProfile()

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Sequence[ContentBlock] | dict[str, Any]:
        refusal: str | None = self.tool_profile.refusal(name)
        if refusal is not None:
            raise ToolError(refusal)
        tool = self._tool_manager.get_tool(name)  # noqa: SLF001 - the registry FastMCP itself reads
        if tool is not None:
            declared: list[str] = list((tool.parameters or {}).get("properties") or {})
            try:
                arguments = argument_names.normalise(name, declared, arguments)
            except ExcelToolError as exc:
                raise ToolError(str(exc)) from None
        backend.begin_tool_call()
        try:
            return await super().call_tool(name, arguments)
        except ToolError as exc:
            cause: BaseException | None = exc.__cause__
            if isinstance(cause, ValidationError):
                raise ToolError(_format_validation_error(name, cause)) from None
            if isinstance(cause, ExcelToolError):
                raise ToolError(_without_address(str(cause))) from None
            if isinstance(cause, FormulaSyntaxError):
                raise ToolError(f"The formula could not be parsed: {cause}") from None
            if cause is not None:
                text: str = re.sub(r"\s+", " ", str(cause)).strip() or type(cause).__name__
                raise ToolError(_without_address(f"{name} failed: {type(cause).__name__}: {text[:400]}")) from None
            raise


def build_server(host: str = "127.0.0.1", port: int = 8001) -> FastMCP:
    """Create the server, register every tool, then apply the tool profile (``MCP_TOOL_PROFILE``).

    Raises ``ToolProfileError`` when the profile asked for cannot be served.
    """
    mcp = ExcelFastMCP(
        SERVER_NAME,
        instructions=INSTRUCTIONS,
        host=host,
        port=port,
        streamable_http_path=STREAMABLE_HTTP_PATH,
        # Served behind a reverse proxy with an arbitrary Host header.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    from excel_mcp.tools import register_all_tools

    register_all_tools(mcp)
    inline_tool_schema_refs(mcp)
    # The one place the tool profile takes effect: after registration, before serving.
    mcp.tool_profile = apply_tool_profile(mcp)
    return mcp


def main() -> None:
    """CLI entry point - ``--transport stdio`` or ``--transport streamable-http``."""
    parser = argparse.ArgumentParser(description="Excel RL MCP server")
    parser.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host for streamable-http")
    parser.add_argument("--port", type=int, default=8001, help="Bind port for streamable-http")
    args = parser.parse_args()

    try:
        server = build_server(host=args.host, port=args.port)
    except ToolProfileError as exc:
        raise SystemExit(f"excel_mcp.server: not started. {exc}") from None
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
