"""Zoom Unified Search tool: search_zoom.

`search_entities` is a required discriminated-union array (entity_type =
`chat` | `zoom_doc`). We return one result entity per match, shaped to Zoom's
ChatResponseEntity / ZoomDocResponseEntity output union.

Mapping notes (local DB has no Team Chat product):
- `zoom_doc` -> ai_docs (AIDoc), matched on title/content.
- `chat`     -> in-meeting messages (MeetingMessage) grouped by meeting as the
  "channel" [DESIGN: closest available source to Team Chat].
"""

from __future__ import annotations

import asyncio
from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field
from sqlalchemy.orm import Session

from zoom_mcp.db import AIDoc, Meeting, MeetingMessage, get_db
from zoom_mcp.tools._helpers import clamp_page_size, enrich_response, to_iso


def _requested_types(search_entities: list[Any]) -> list[str]:
    """Extract the distinct entity_type values requested, preserving order."""
    seen: list[str] = []
    for entity in search_entities or []:
        if isinstance(entity, dict):
            et = entity.get("entity_type")
            if et and et not in seen:
                seen.append(et)
    return seen or ["zoom_doc", "chat"]


def register_search_tools(mcp: FastMCP) -> None:
    """Register the unified search tool."""

    @mcp.tool(
        name="search_zoom",
        description="The Zoom Unified Search API enables clients to query across Zoom Meetings, Chats, and Zoom Docs.",
        structured_output=True,
        annotations={"readOnlyHint": True},
    )
    async def search_zoom(
        search_entities: Annotated[
            list[dict[str, Any]],
            Field(description="Source types to search (each discriminated by `entity_type`: `chat` | `zoom_doc`)."),
        ] = [],
        query: Annotated[str, Field(description="Keyword or phrase to search across the selected sources.")] = "",
        page_size: Annotated[int, Field(description="Maximum number of results to return.")] = 10,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            limit = clamp_page_size(page_size, 10, hi=100)
            types = _requested_types(search_entities)
            with get_db() as db:
                data: list[dict[str, Any]] = []
                if "zoom_doc" in types:
                    data.extend(_search_docs(db, query, limit - len(data)))
                if "chat" in types and len(data) < limit:
                    data.extend(_search_chat(db, query, limit - len(data)))
                return {"data": data[:limit]}

        result = await asyncio.to_thread(_run)
        return enrich_response(result)


def _search_docs(db: Session, query: str, limit: int) -> list[dict[str, Any]]:
    if limit <= 0:
        return []
    q = db.query(AIDoc).filter(AIDoc.deleted_at.is_(None))
    if query:
        like = f"%{query}%"
        q = q.filter((AIDoc.title.ilike(like)) | (AIDoc.content_json.ilike(like)))
    rows = q.order_by(AIDoc.updated_at.desc()).limit(limit).all()
    return [
        {
            "entity_type": "zoom_doc",
            "file_id": str(d.id),
            "file_type": "doc",
            "title": d.title,
            "ancestors": [],
            "link": "",
            "create_time": to_iso(d.created_at),
            "modify_time": to_iso(d.updated_at),
        }
        for d in rows
    ]


def _search_chat(db: Session, query: str, limit: int) -> list[dict[str, Any]]:
    if limit <= 0:
        return []
    q = db.query(MeetingMessage).filter(MeetingMessage.deleted_at.is_(None))
    if query:
        q = q.filter(MeetingMessage.body.ilike(f"%{query}%"))
    rows = q.order_by(MeetingMessage.sent_at.desc()).limit(limit * 5).all()

    # Group messages by meeting into one ChatResponseEntity per "channel".
    channels: dict[int, dict[str, Any]] = {}
    for msg in rows:
        channel = channels.get(msg.meeting_id)
        if channel is None:
            meeting = db.query(Meeting).filter(Meeting.id == msg.meeting_id).first()
            channel = {
                "entity_type": "chat",
                "hsession_id": str(msg.meeting_id),
                "channel_name": meeting.topic if meeting else f"Meeting {msg.meeting_id}",
                "message_list": [],
            }
            channels[msg.meeting_id] = channel
        channel["message_list"].append(
            {
                "message_id": str(msg.id),
                "thread_id": str(msg.parent_id) if msg.parent_id else "",
                "message": msg.body,
                "send_user": msg.sender_name,
                "created_time": to_iso(msg.sent_at),
                "modified_time": to_iso(msg.edited_at or msg.sent_at),
                "comments": [],
            }
        )
        if len(channels) >= limit:
            break
    return list(channels.values())[:limit]
