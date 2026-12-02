"""Meeting summary tools: read, edit a section, trash / restore / delete.

Backed by ``/api/v1/summaries…``. Section titles and bodies are edited in the UI with a TipTap
rich-text editor that stores HTML, so plain text handed to ``edit_summary_section`` is saved as
the paragraphs that editor would produce (``<p>…</p>`` per line, entities escaped).
"""

from __future__ import annotations

import html
import re
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from zoom_mcp import client
from zoom_mcp.superset_tools import _evidence as evidence
from zoom_mcp.superset_tools import _meeting_form as form_rules
from zoom_mcp.superset_tools._common import (
    fail,
    form_start,
    mutating,
    parse_stamp,
    plain_text,
    ro,
    run,
    shown_meeting_id,
    summary_rows,
)

TextFormat = Literal["text", "html"]


def _to_editor_html(value: str, fmt: str) -> str:
    """Plain text -> the HTML TipTap serialises for the same typed text; '' stays ''."""
    if fmt == "html":
        return value
    if not value.strip():
        return ""
    return "".join(f"<p>{html.escape(line, quote=False)}</p>" for line in value.split("\n"))


def _row_view(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "topic": row.get("topic"),
        "meeting_uuid": row.get("meeting_uuid"),
        "shown_meeting_id": shown_meeting_id(row.get("meeting_uuid")),
        "host_email": row.get("host_email"),
        "created_at": row.get("created_at"),
        "in_trash": bool(row.get("in_trash")),
        "trashed_at": row.get("trashed_at"),
    }


def _summary_index() -> dict[int, dict[str, Any]]:
    """Every summary the signed-in user still has: the Summaries list plus its trash."""
    return {row["id"]: _row_view(row) for row in summary_rows(False) + summary_rows(True)}


def _summary_state(ids: list[int]) -> list[dict[str, Any]]:
    """Where the given summaries are now; one that is in neither list was permanently deleted."""
    index = _summary_index()
    return [index.get(sid) or {"id": sid, "permanently_deleted": True} for sid in ids]


def _check_ids(ids: list[int], *, want_trashed: bool | None) -> None:
    """Reject unknown / already-deleted ids, and ids in the wrong trash state."""
    index = _summary_index()
    for sid in ids:
        row = index.get(sid)
        if row is None:
            raise fail(
                f"summary id {sid} does not exist (or was permanently deleted). "
                "Use list_summaries to find summary ids."
            )
        if want_trashed is True and not row["in_trash"]:
            raise fail(
                f"Summary {sid} ('{row['topic']}') is not in the trash. Use trash_summaries first."
            )
        if want_trashed is False and row["in_trash"]:
            raise fail(f"Summary {sid} ('{row['topic']}') is already in the trash.")


def _detail_view(detail: dict[str, Any], meetings: list[dict[str, Any]]) -> dict[str, Any]:
    """One summary as the summary page shows it, section by section."""
    sections = [
        {
            "id": sec["id"],
            "section_type": sec.get("section_type"),
            "title": sec.get("title"),
            "body": sec.get("body"),
            "title_text": plain_text(sec.get("title")),
            "body_text": plain_text(sec.get("body")),
            "order_index": sec.get("order_index"),
        }
        for sec in detail.get("sections", [])
    ]
    meeting = evidence.meeting_started_at(detail.get("topic"), parse_stamp(detail.get("started_at")), meetings)
    return {
        "id": detail["id"],
        "topic": detail.get("topic"),
        "meeting_uuid": detail.get("meeting_uuid"),
        "shown_meeting_id": shown_meeting_id(detail.get("meeting_uuid")),
        "meeting": evidence.meeting_ref(meeting, "topic+time"),
        "host_email": detail.get("host_email"),
        "host_display_name": detail.get("host_display_name"),
        "template": detail.get("template"),
        "started_at": detail.get("started_at"),
        "duration_seconds": detail.get("duration_seconds"),
        "created_at": detail.get("created_at"),
        "updated_at": detail.get("updated_at"),
        "in_trash": bool(detail.get("in_trash")),
        "section_count": len(sections),
        "sections": sections,
    }


def _nothing_found(trash: bool, term: str, dated: bool, meetings: list[dict[str, Any]]) -> dict[str, Any]:
    """What to tell a caller whose filters matched no summary: an empty list read alone looks
    like "there is no such record", and the search covers far less than a caller expects."""
    where = "the trash" if trash else "the Summaries list"
    unfiltered = len(summary_rows(trash))
    if unfiltered == 0:
        return {"unfiltered_total": 0, "note": f"{where.capitalize()} holds no summary at all, whatever the filters."}
    filters = [f"search {term!r}"] if term else []
    if dated:
        filters.append("the date range")
    parts = [f"No summary in {where} matches {' and '.join(filters)}; unfiltered, {where} holds {unfiltered}."]
    if term:
        parts.append(
            "search does what the Summaries page's search box does ('Search by topic or Meeting "
            "ID'): it matches the topic, or the ID that page shows (shown_meeting_id). It does "
            "not look at the text of a summary, at a client's or attendee's name, or at the "
            "meeting's description."
        )
        digits = re.sub(r"[\s\-]", "", term)
        own = next((m for m in meetings if digits.isdigit() and str(m.get("id")) == digits), None)
        if own is not None:
            start = form_start(own)
            when = f" of {start.date().isoformat()}" if start else ""
            parts.append(
                f"{digits} is the meeting number of '{own.get('topic')}'{when}; the ID the "
                "Summaries page shows is a different number. get_meeting with that number lists "
                "the meeting's summaries under related."
            )
        else:
            parts.append(
                "To find a summary by client or subject: list the summaries without search and "
                "pick by topic and date, or find the meeting with list_meetings (its query "
                "matches descriptions and invitees) and read get_meeting's related.summaries."
            )
    return {"unfiltered_total": unfiltered, "note": " ".join(parts)}


def register_summary_tools(mcp: FastMCP) -> None:
    """Register meeting summary tools."""

    @mcp.tool(
        name="list_summaries",
        description=(
            "List your meeting summaries, newest first, or the ones in the trash (trash=true). "
            "Each row has the numeric summary 'id' (for get_summary), topic, when the meeting "
            "started ('started_at') and how long it ran, created_at, the section types it holds, "
            "its trash state and 'meeting' — the meeting it was written for (11-digit meeting_id, "
            "matched by topic and start time because the app shows no other link; null when no "
            "single meeting fits). Many meetings share a topic, so pick by date. Filters: "
            "from_date / to_date (YYYY-MM-DD, on the creation date, which is the day of the "
            "meeting) and search, which is the Summaries page's search box ('Search by topic or "
            "Meeting ID'): a substring of the topic, or digits of the ID that page shows for the "
            "summary ('shown_meeting_id' — taken from meeting_uuid, not the meeting number). "
            "search does not look inside a summary, so a word that is only in its text — a "
            "client's name, say — finds nothing; when the filters match nothing the result says "
            "so in 'note' and gives the count without them ('unfiltered_total')."
        ),
        structured_output=True,
        annotations=ro("List Summaries"),
    )
    async def list_summaries(
        trash: Annotated[bool, Field(description="List the trashed summaries instead.")] = False,
        search: Annotated[
            str,
            Field(description="Substring of the topic, or digits of the ID the Summaries page shows (shown_meeting_id). Not the summary's text."),
        ] = "",
        from_date: Annotated[str | None, Field(description="Earliest creation date, YYYY-MM-DD.")] = None,
        to_date: Annotated[str | None, Field(description="Latest creation date, YYYY-MM-DD.")] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            term = search.strip()
            params: dict[str, Any] = {"trash": "true" if trash else "false", "search": term}
            if from_date:
                params["from_date"] = form_rules.parse_date(from_date, "from_date")
            if to_date:
                params["to_date"] = form_rules.parse_date(to_date, "to_date")
            payload = client.get("/api/v1/summaries", params=params)
            meetings = evidence.my_meetings()
            rows = []
            for item in payload.get("summaries", []):
                row = _row_view(item)
                detail = _detail_view(client.get(f"/api/v1/summaries/{item['id']}"), meetings)
                row["started_at"] = detail["started_at"]
                row["duration_seconds"] = detail["duration_seconds"]
                row["section_types"] = [sec["section_type"] for sec in detail["sections"]]
                row["meeting"] = detail["meeting"]
                rows.append(row)
            out: dict[str, Any] = {"trash": trash, "total": len(rows), "summaries": rows}
            if not rows and (term or from_date or to_date):
                out.update(_nothing_found(trash, term, bool(from_date or to_date), meetings))
            return out

        return await run(_run)

    @mcp.tool(
        name="get_summary",
        description=(
            "Read one meeting summary section by section, in the order the summary page shows "
            "them. Each section has its numeric 'id' (needed by edit_summary_section), "
            "section_type ('overview', 'key_topics', 'action_items', 'qna', 'next_steps', …), "
            "title and body exactly as stored, plus title_text / body_text with any editor HTML "
            "removed (a section edited in the app is stored as HTML, an untouched one as plain "
            "text). section_types narrows the result, e.g. ['action_items', 'next_steps'] for "
            "what was agreed and who owes what. Also returns the topic, when the meeting started, "
            "its duration, the template, the page's 'Last edited' line (host_display_name, "
            "updated_at), 'shown_meeting_id' (the 'ID:' printed under the page's title, taken "
            "from meeting_uuid — not the meeting number) and 'meeting' (the meeting it belongs "
            "to, matched by topic and start time; null when no single meeting fits). Works for a "
            "summary in the trash too."
        ),
        structured_output=True,
        annotations=ro("Get Summary"),
    )
    async def get_summary(
        summary_id: Annotated[int, Field(description="Summary id from list_summaries.")],
        section_types: Annotated[
            list[str] | None,
            Field(description="Only these section types, e.g. ['action_items']; omit for all sections."),
        ] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            detail = client.get(
                f"/api/v1/summaries/{summary_id}",
                not_found=f"summary_id {summary_id} was not found. Use list_summaries.",
            )
            view = _detail_view(detail, evidence.my_meetings())
            if section_types:
                wanted = {t.strip().lower() for t in section_types if t.strip()}
                present = [sec["section_type"] for sec in view["sections"]]
                missing = sorted(wanted - {str(t).lower() for t in present})
                if missing:
                    raise fail(
                        f"summary {summary_id} has no section of type {', '.join(missing)}. "
                        f"Its section types are: {', '.join(str(t) for t in present)}."
                    )
                view["sections"] = [sec for sec in view["sections"] if str(sec["section_type"]).lower() in wanted]
            return view

        return await run(_run)

    @mcp.tool(
        name="edit_summary_section",
        description=(
            "Edit the title and/or the body of one section of a meeting summary (clicking into "
            "the summary and typing). Pass title and/or body; the other is left as it is. With "
            "format='text' (default) each line of your text becomes a paragraph, stored as the "
            "rich-text HTML the app's editor produces (e.g. 'A & B' -> '<p>A &amp; B</p>'); with "
            "format='html' the string is stored as given. An empty string clears the field. "
            "section_id comes from get_summary and must belong to summary_id."
        ),
        structured_output=True,
        annotations=mutating("Edit Summary Section"),
    )
    async def edit_summary_section(
        summary_id: Annotated[int, Field(description="Summary id from list_summaries.")],
        section_id: Annotated[int, Field(description="Section id from get_summary.")],
        title: Annotated[str | None, Field(description="New section title.")] = None,
        body: Annotated[str | None, Field(description="New section body.")] = None,
        format: Annotated[TextFormat, Field(description="'text' (default) or 'html'.")] = "text",
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            if title is None and body is None:
                raise fail("Nothing to change: pass title and/or body.")
            payload: dict[str, Any] = {}
            if title is not None:
                if "\n" in title.strip() and format == "text":
                    raise fail("title must be a single line.")
                payload["title"] = _to_editor_html(title.strip(), format)
            if body is not None:
                payload["body"] = _to_editor_html(body, format)
            section = client.patch(
                f"/api/v1/summaries/{summary_id}/sections/{section_id}",
                payload,
                not_found=(
                    f"Section {section_id} of summary {summary_id} was not found. Use get_summary "
                    "to list the summary's section ids."
                ),
            )
            return {"summary_id": summary_id, "section": section}

        return await run(_run)

    @mcp.tool(
        name="trash_summaries",
        description=(
            "Move one or more of your meeting summaries to the trash ('Delete Selected'). They "
            "can be restored with restore_summaries. Fails without changing anything if an id is "
            "unknown or already in the trash."
        ),
        structured_output=True,
        annotations=mutating("Trash Summaries"),
    )
    async def trash_summaries(
        summary_ids: Annotated[list[int], Field(description="Summary ids from list_summaries.", min_length=1)],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            _check_ids(summary_ids, want_trashed=False)
            client.post("/api/v1/summaries/trash", {"ids": summary_ids})
            return {"trashed": _summary_state(summary_ids)}

        return await run(_run)

    @mcp.tool(
        name="restore_summaries",
        description=(
            "Restore one or more meeting summaries from the trash back to the summaries list "
            "('Restore'). Fails without changing anything if an id is unknown or not in the trash."
        ),
        structured_output=True,
        annotations=mutating("Restore Trashed Summaries"),
    )
    async def restore_summaries(
        summary_ids: Annotated[list[int], Field(description="Trashed summary ids.", min_length=1)],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            _check_ids(summary_ids, want_trashed=True)
            client.post("/api/v1/summaries/restore", {"ids": summary_ids})
            return {"restored": _summary_state(summary_ids)}

        return await run(_run)

    @mcp.tool(
        name="permanently_delete_summaries",
        description=(
            "Permanently delete one or more meeting summaries that are already in the trash "
            "('Delete forever'). Cannot be undone (deleted_at is set and the summary disappears "
            "from every list). Fails without changing anything if an id is unknown or not in the "
            "trash — use trash_summaries first."
        ),
        structured_output=True,
        annotations=mutating("Permanently Delete Summaries"),
    )
    async def permanently_delete_summaries(
        summary_ids: Annotated[list[int], Field(description="Trashed summary ids.", min_length=1)],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            _check_ids(summary_ids, want_trashed=True)
            client.post("/api/v1/summaries/delete-forever", {"ids": summary_ids})
            return {"permanently_deleted": _summary_state(summary_ids)}

        return await run(_run)

    @mcp.tool(
        name="empty_summary_trash",
        description=(
            "Permanently delete ALL meeting summaries currently in your trash ('Delete All' in "
            "the Trash tab). Cannot be undone. Returns the summaries that were deleted."
        ),
        structured_output=True,
        annotations=mutating("Delete All Trashed Summaries"),
    )
    async def empty_summary_trash() -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            before = [_row_view(row) for row in summary_rows(True)]
            client.delete("/api/v1/summaries/trash/all")
            return {"permanently_deleted_count": len(before), "permanently_deleted": before}

        return await run(_run)
