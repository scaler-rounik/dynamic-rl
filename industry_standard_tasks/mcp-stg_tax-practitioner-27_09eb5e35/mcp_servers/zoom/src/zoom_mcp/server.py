"""MCP server entry point using FastMCP — direct SQLite DB access.

A 1:1 clone of Zoom's MCP server (the "Zoom All-in-One" server, id ``zoom``):
same 7 tool names, the same input schemas (loaded verbatim from the catalog
into ``tools/_schema_overrides.json``), the same ``tools/list`` ordering, and
MCP-conformant ``-32602`` validation errors for missing required arguments.

Served over stdio (default) or streamable-HTTP at ``/mcp/zoom/streamable`` —
mirroring Zoom's upstream endpoint convention ``/mcp/<area>/streamable``.
"""

from __future__ import annotations

import argparse
import json
import pathlib

import mcp.types as mcp_types
from mcp.server.fastmcp import FastMCP
from mcp.shared.exceptions import McpError

# Exact tool order from Zoom's catalog (developers.zoom.us/docs/mcp/zoom).
_TOOL_ORDER = [
    "create_new_file_with_markdown",
    "get_file_content",
    "get_meeting_assets",
    "get_recording_resource",
    "recordings_list",
    "search_meetings",
    "search_zoom",
]

_OVERRIDES_PATH = pathlib.Path(__file__).parent / "tools" / "_schema_overrides.json"
_OUTPUT_SCHEMAS_PATH = pathlib.Path(__file__).parent / "tools" / "_output_schemas.json"


def _load_overrides() -> dict[str, dict[str, object]]:
    if not _OVERRIDES_PATH.exists():
        return {}
    with open(_OVERRIDES_PATH) as f:
        return json.load(f)


def _load_output_schemas() -> dict[str, object]:
    if not _OUTPUT_SCHEMAS_PATH.exists():
        return {}
    with open(_OUTPUT_SCHEMAS_PATH) as f:
        return json.load(f)


def _apply_schema_overrides(mcp: FastMCP) -> None:
    """Apply the exact Zoom input schemas to each tool (tools/list)."""
    overrides = _load_overrides()
    tool_mgr = mcp._tool_manager  # noqa: SLF001
    for name, tool in tool_mgr._tools.items():  # noqa: SLF001
        if name not in overrides:
            continue
        tool.description = overrides[name]["description"]
        tool.parameters = overrides[name]["inputSchema"]


def _patch_list_handler(mcp: FastMCP) -> None:
    """Inject Zoom's exact outputSchema into tools/list WITHOUT enabling FastMCP's
    output validation (setting tool.output_schema would make FastMCP reject our
    JSON-string returns). We add it only to the serialized list response.
    """
    outputs = _load_output_schemas()
    if not outputs:
        return
    low_level = mcp._mcp_server  # noqa: SLF001
    original = low_level.request_handlers.get(mcp_types.ListToolsRequest)
    if original is None:
        return

    async def patched_list(req: mcp_types.ListToolsRequest) -> mcp_types.ServerResult:
        result = await original(req)
        result.root.tools = [
            tool.model_copy(update={"outputSchema": outputs[tool.name]})
            if outputs.get(tool.name)
            else tool
            for tool in result.root.tools
        ]
        return result

    low_level.request_handlers[mcp_types.ListToolsRequest] = patched_list


def _reorder_tools(mcp: FastMCP) -> None:
    """Reorder registered tools to match Zoom's tools/list ordering."""
    tool_mgr = mcp._tool_manager  # noqa: SLF001
    tools = tool_mgr._tools  # noqa: SLF001
    ordered: dict[str, object] = {}
    for name in _TOOL_ORDER:
        if name in tools:
            ordered[name] = tools[name]
    for name, tool in tools.items():
        if name not in ordered:
            ordered[name] = tool
    tools.clear()
    tools.update(ordered)


def _patch_tool_handler(mcp: FastMCP) -> None:
    """Patch the CallToolRequest handler so missing required args become
    JSON-RPC ``-32602`` protocol errors (per the MCP spec), and integral float
    args are coerced to int before validation.
    """
    low_level = mcp._mcp_server  # noqa: SLF001
    original_handler = low_level.request_handlers.get(mcp_types.CallToolRequest)
    if original_handler is None:
        return

    async def patched_handler(req: mcp_types.CallToolRequest) -> mcp_types.ServerResult:
        tool_name = req.params.name
        tool_obj = mcp._tool_manager._tools.get(tool_name)  # noqa: SLF001

        # Unknown tool name -> Zoom's real server returns -32602 with this exact
        # (grammatically-odd) message. Verified from zoom/skills error-codes.md.
        if tool_obj is None:
            raise McpError(
                mcp_types.ErrorData(
                    code=-32602,
                    message=f"Can not found tool: {tool_name} in this MCP Server",
                )
            )

        # `from` is a Python reserved word, so the handler functions receive it
        # as `from_`. The advertised schema still uses `from` (via the override).
        if req.params.arguments and "from" in req.params.arguments:
            req.params.arguments["from_"] = req.params.arguments.pop("from")

        args = req.params.arguments or {}

        # Missing required arg -> Zoom returns -32603 "Call handle error" (verified
        # from zoom/skills error-codes.md). NB: Zoom INVERTS the JSON-RPC standard
        # — -32603 = missing/invalid params; -32602 = unknown tool (handled above).
        # Flat {code,message} envelope, literal constant message (no field name).
        if isinstance(getattr(tool_obj, "parameters", None), dict):
            required = tool_obj.parameters.get("required", [])
            if any(field not in args for field in required):
                raise McpError(
                    mcp_types.ErrorData(code=-32603, message="Call handle error")
                )

        # Coerce integral floats to int before validation.
        if req.params.arguments:
            for key, val in list(req.params.arguments.items()):
                if isinstance(val, float) and val.is_integer():
                    req.params.arguments[key] = int(val)

        result = await original_handler(req)

        # FastMCP returns argument-validation failures (wrong type / bad enum) as
        # an isError result that leaks Pydantic internals (incl. a pydantic.dev
        # URL). Convert those into Zoom's -32603 "Call handle error" (its catch-all
        # for "Missing required parameter or server-side call handling failure").
        inner = result.root
        if getattr(inner, "isError", False) and getattr(inner, "content", None):
            text = " ".join(getattr(b, "text", "") for b in inner.content)
            if "validation error" in text or "pydantic" in text.lower():
                raise McpError(
                    mcp_types.ErrorData(code=-32603, message="Call handle error")
                )

        # Zoom tools declare an outputSchema, so the real server returns the parsed
        # object in `structuredContent` alongside the JSON text block. Mirror that.
        if not getattr(inner, "isError", False) and getattr(inner, "content", None):
            text = getattr(inner.content[0], "text", None)
            if text and getattr(inner, "structuredContent", None) is None:
                try:
                    inner.structuredContent = json.loads(text)
                except (ValueError, TypeError):
                    pass
        return result

    low_level.request_handlers[mcp_types.CallToolRequest] = patched_handler


def build_server(host: str = "127.0.0.1", port: int = 8001) -> FastMCP:
    """Create and configure the Zoom MCP server (direct SQLite DB access)."""
    mcp = FastMCP(
        "zoom",
        host=host,
        port=port,
        streamable_http_path="/mcp/zoom/streamable",
    )

    from zoom_mcp.tools import register_all_tools

    register_all_tools(mcp)
    _apply_schema_overrides(mcp)
    _reorder_tools(mcp)
    _patch_tool_handler(mcp)
    _patch_list_handler(mcp)

    return mcp


def main() -> None:
    """CLI entry point — supports stdio and streamable-http transports."""
    parser = argparse.ArgumentParser(description="Zoom MCP server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
        help="Transport mode (default: stdio)",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host for streamable-http")
    parser.add_argument("--port", type=int, default=8001, help="Bind port for streamable-http")
    args = parser.parse_args()

    server = build_server(host=args.host, port=args.port)

    if args.transport == "streamable-http":
        from starlette.middleware.cors import CORSMiddleware

        app = server.streamable_http_app()
        app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_methods=["*"],
            allow_headers=["*"],
            expose_headers=["mcp-session-id"],
        )
        import uvicorn

        uvicorn.run(app, host=args.host, port=args.port)
    else:
        server.run(transport="stdio")


if __name__ == "__main__":
    main()
