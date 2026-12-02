"""Zoom Docs tools: create_new_file_with_markdown, get_file_content.

Backed by the local ``ai_docs`` table (app.models.workspace.AIDoc).
"""

from __future__ import annotations

import asyncio
from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from zoom_mcp.db import CURRENT_USER_ID, AIDoc, get_db
from zoom_mcp.tools._helpers import enrich_response, zoom_error

_MARKDOWN_LIMIT_BYTES = 100 * 1024  # Zoom: Markdown content limited to 100 KB.


def register_docs_tools(mcp: FastMCP) -> None:
    """Register the 2 Zoom Docs tools."""

    @mcp.tool(
        name="create_new_file_with_markdown",
        description="Creates a new doc from Markdown content.  The Markdown content is limited to 100 KB in size.",
        structured_output=True,
        annotations={"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
    )
    async def create_new_file_with_markdown(
        content: Annotated[str, Field(description="The Markdown content for the new doc (max 100 KB).")] = "",
        file_name: Annotated[str, Field(description="Optional name for the new doc.")] = "",
        parent_id: Annotated[str, Field(description="Optional parent folder id.")] = "",
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            if len(content.encode("utf-8")) > _MARKDOWN_LIMIT_BYTES:
                return zoom_error("Markdown content exceeds the 100 KB limit.", "content_too_large")
            with get_db() as db:
                doc = AIDoc(
                    owner_id=CURRENT_USER_ID,
                    title=file_name or "Untitled",
                    content_json=content,
                )
                db.add(doc)
                db.flush()
                db.commit()
                return {"file_id": str(doc.id)}

        result = await asyncio.to_thread(_run)
        return enrich_response(result)

    @mcp.tool(
        name="get_file_content",
        description="Retrieves the file name and full file content in Markdown format.",
        structured_output=True,
        annotations={"readOnlyHint": True},
    )
    async def get_file_content(
        fileId: Annotated[str, Field(description="The unique identifier of the file to retrieve.")] = "",
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            with get_db() as db:
                row = (
                    db.query(AIDoc)
                    .filter(AIDoc.id == _as_id(fileId), AIDoc.deleted_at.is_(None))
                    .first()
                )
                if row is None:
                    return zoom_error(f"File '{fileId}' not found.", "not_found")
                return {"file_name": row.title, "file_content": row.content_json or ""}

        result = await asyncio.to_thread(_run)
        return enrich_response(result)


def _as_id(value: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return -1
