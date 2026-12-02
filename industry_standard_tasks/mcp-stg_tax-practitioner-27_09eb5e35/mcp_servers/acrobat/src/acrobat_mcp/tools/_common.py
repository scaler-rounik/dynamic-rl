"""Shared helpers for the tool modules: annotations, errors, ids, clock, current user,
name matching, folder paths and the dense form of a large result."""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from mcp.types import CallToolResult, TextContent, ToolAnnotations

from acrobat_mcp.client import BackendClient, backend
from acrobat_mcp.profile import is_offered


class ToolFailure(Exception):
    """A tool-level failure with a message an agent can act on.

    FastMCP reports it as ``isError`` content: ``Error executing tool <name>: <message>``.
    """


def read_only(title: str) -> ToolAnnotations:
    """Annotations for a tool that only reads."""
    return ToolAnnotations(title=title, readOnlyHint=True)


def write(title: str, *, destructive: bool) -> ToolAnnotations:
    """Annotations for a tool that writes.

    ``destructive=False`` only for strictly additive tools (they create rows and
    never change or remove existing ones). Every handler targets this app's own
    backend, so ``openWorldHint`` is always False.
    """
    return ToolAnnotations(
        title=title,
        readOnlyHint=False,
        destructiveHint=destructive,
        openWorldHint=False,
    )


# What every id the app hands out is made of: hex and dashed UUIDs, "user_default", integers.
_ID = re.compile(r"[A-Za-z0-9._-]{1,200}")


def path_id(value: Any, kind: str) -> str:
    """``value`` as one segment of a feature route's path; every id a tool puts into a path goes through here.

    An id the app hands out holds only letters, digits, '-', '_' and '.'. A value with a '/',
    '\\', '?', '#', '%', a space or a control character, or made of dots alone, cannot be one, and
    in a path it could make the request leave the route it was written into ('../state' after
    "/api/files/" names the harness's /api/state). Such a value is refused before any request,
    in the backend's own words for a row that does not exist ("File not found", ...). ``kind``
    names the row: "File", "Agreement", "Recent item", ...
    """
    text = str(value)
    if _ID.fullmatch(text) and text.strip("."):
        return text
    shown = repr(text) if len(text) <= 60 else repr(text[:57]) + "..."
    raise ToolFailure(
        f"{kind} not found: {shown} is not an id. Ids are taken from tool results and hold only letters, "
        "digits, '-', '_' and '.'."
    )


def new_uuid() -> str:
    """Client-style id, same shape as the UI's ``crypto.randomUUID()``."""
    return str(uuid.uuid4())


async def app_clock(client: BackendClient | None = None) -> datetime | None:
    """The app's own "now" (UTC) as the backend reports it, or None when it does not say.

    The app can run with a frozen clock (its configured "today"), which the backend's health
    timestamp reports. That clock is the workspace's current date, not the clock of the machine
    the caller runs on. The times the backend records on rows need not follow it: in the ``_27``
    suite image they come from the real clock.
    """
    client = client or backend()
    try:
        health = await client.get("/api/health")
        stamp = str(health.get("timestamp", "")).replace("Z", "+00:00")
        parsed = datetime.fromisoformat(stamp)
    except Exception:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


async def app_now(client: BackendClient | None = None) -> datetime:
    """The app's notion of "now" (UTC), for the timestamps a tool writes the way the UI would.

    Falls back to this machine's clock only when the backend does not report its own.
    """
    return await app_clock(client) or datetime.now(timezone.utc)


def js_iso(moment: datetime) -> str:
    """Format like JavaScript's ``Date.prototype.toISOString()``."""
    moment = moment.astimezone(timezone.utc)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"


async def current_user(client: BackendClient | None = None) -> dict[str, Any]:
    """The app's signed-in user (``id``, ``name``, ``email``), asked from the backend.

    Whoever acts through this server acts as this user: no tool takes an author,
    sender, owner or signer from its caller. The backend stamps the actor itself on
    every route the tools use; where a tool has to pick "which row is mine" (signing
    an agreement), it picks by this profile.
    """
    profile = await (client or backend()).get("/api/v1/profile")
    if not isinstance(profile, dict) or not profile.get("email"):
        raise ToolFailure("The app did not report its current user (GET /api/v1/profile).")
    return profile


def squash(text: Any) -> str:
    """Lower-case, with everything that is not a letter or a digit dropped."""
    return "".join(ch for ch in str(text or "").casefold() if ch.isalnum())


def contains(needle: str | None) -> Callable[[Any], bool]:
    """A ``..._contains`` filter that finds what the app's own search box finds.

    The app's search ignores case, spaces, hyphens, underscores and dots
    (``frontend/lib/search/normalize.ts``), so "bay-ridge" and "BayRidge" both find
    "Bay Ridge". This filter ignores every character that is not a letter or a digit, which
    covers that rule and the plain substring match the tools had before, and also a dash
    typed as a hyphen. A needle without any letter or digit is matched as typed.
    """
    plain = (needle or "").strip().casefold()
    if not plain:
        return lambda value: True
    squashed = squash(plain)

    def match(value: Any) -> bool:
        text = str(value or "")
        return plain in text.casefold() or (bool(squashed) and squashed in squash(text))

    return match


def nothing_contains(what: str, needle: str) -> str:
    """The note a list carries when a ``..._contains`` filter left it empty."""
    return (
        f"No {what} contains {needle.strip()!r}. The match is on one unbroken fragment (case, spaces and "
        "punctuation are ignored), so words in another order or a different spelling do not match: try a "
        "shorter fragment, or leave the filter out to see every row."
    )


def folder_paths(folders: list[dict[str, Any]]) -> dict[str, str]:
    """Folder id -> its path from the top, as the breadcrumb shows it ("Northsail/Filings 2026")."""
    by_id = {str(folder.get("id")): folder for folder in folders}
    paths: dict[str, str] = {}
    for folder_id in by_id:
        names: list[str] = []
        seen: set[str] = set()
        current: str | None = folder_id
        while current is not None and current in by_id and current not in seen:
            seen.add(current)
            names.append(str(by_id[current].get("name") or ""))
            parent = by_id[current].get("parent_id")
            current = str(parent) if parent is not None else None
        paths[folder_id] = "/".join(reversed(names))
    return paths


def unknown_folder(argument: str, value: str, folders: list[dict[str, Any]]) -> str:
    """The error for a folder id that is not one of the user's folders.

    A folder's name is the natural thing to pass by mistake: when the value is the name or
    the path of a folder, the message gives that folder's id.
    """
    paths = folder_paths(folders)
    wanted = squash(value)
    named = [f for f in folders if wanted and wanted in (squash(f.get("name")), squash(paths.get(str(f.get("id")))))]
    message = f"No folder has the id {value!r} ('{argument}' takes a folder id, not a name)."
    if named:
        found = "; ".join(f"'{paths.get(str(f.get('id')))}' has id {f.get('id')}" for f in named[:5])
        return f"{message} A folder with that name exists: {found}."
    return f"{message} list_folders gives the ids."


def dense(payload: dict[str, Any]) -> CallToolResult:
    """A result whose text is JSON without indentation or spaces: the compact form of a large list.

    The structured content is the same object, so a caller reads either. Tools return it only
    where the caller asked for the compact form; every other result keeps the SDK's layout.
    """
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), default=str)
    return CallToolResult(content=[TextContent(type="text", text=text)], structuredContent=payload)


# Rows of one call of a paged list (list_files, list_recent_items, list_shared_with_me_files).
# A row is about 300 characters, and a client often shows a result twice (as text and as
# structured content), so 50 rows stay well inside what one reply can hold.
DEFAULT_PAGE_ROWS = 50
MAX_PAGE_ROWS = 500


def paged(rows: list[Any], offset: int, limit: int, what: str, *, compact: bool, short_form: str) -> tuple[list[Any], dict[str, Any]]:
    """One page of ``rows`` and the fields that say where it is: the same shape as list_files.

    ``what`` names the rows in the note ("item(s) match"); ``short_form`` says what the compact
    form keeps, for the note that suggests it.
    """
    page = rows[offset : offset + limit]
    end = offset + len(page)
    has_more = end < len(rows)
    meta: dict[str, Any] = {
        "total": len(rows),
        "returned": len(page),
        "offset": offset,
        "has_more": has_more,
        "next_offset": end if has_more else None,
    }
    if compact:
        meta["compact"] = True
    if has_more:
        meta["note"] = f"{len(rows) - end} more {what} match: call again with offset={end}." + (
            "" if compact else f" compact=true returns only {short_form}, so far more rows fit in one call."
        )
    elif offset and not page and rows:
        meta["note"] = f"'offset' {offset} is past the last of the {len(rows)} matching {what}."
    return page, meta


def is_pdf(meta: dict[str, Any]) -> bool:
    """Same test the backend uses to decide a stored file is a PDF."""
    content_type = str(meta.get("content_type") or "").lower()
    return content_type == "application/pdf" or str(meta.get("name") or "").lower().endswith(".pdf")


def require_unit(name: str, value: float) -> None:
    if not 0.0 <= value <= 1.0:
        raise ToolFailure(
            f"'{name}' must be a fraction of the page between 0 and 1 (got {value})."
        )


def require_own_file(meta: dict[str, Any], action: str) -> None:
    """Refuse to change a file someone else shared with you.

    The Viewer answers Edit and E-Sign on such a file with its "Create a copy to modify"
    dialog instead of writing into the sender's file (``copy_file`` is that dialog's
    confirm button), and it offers rename, move and delete only on the user's own files:
    a shared file is in neither Your Documents nor Recent. Reading, commenting,
    annotating, compressing and "Remove me" stay possible, as in the UI.
    """
    if meta.get("shared_with_me"):
        if is_offered("copy_file"):
            way_out = "Create a copy to modify it (copy_file), then work on the copy."
        else:
            way_out = (
                "The app asks you to create a copy of your own first (its \"Create a copy to modify\" dialog), "
                "and no tool this server offers makes one, so the file stays as it is. It can still be "
                "read, commented on and annotated."
            )
        raise ToolFailure(
            f"{action} is not possible on '{meta.get('name')}': this file can't be modified because it has "
            f"been shared with you. {way_out}"
        )


async def require_pdf(
    client: BackendClient, file_id: str, action: str, *, own: bool = False
) -> dict[str, Any]:
    """Load file metadata and insist it is a PDF (and, with ``own``, not a shared-with-you file)."""
    meta = await client.get(f"/api/files/{path_id(file_id, 'File')}")
    if own:
        require_own_file(meta, action)
    if not is_pdf(meta):
        convert = "; convert_image_to_pdf turns it into a PDF in place" if is_offered("convert_image_to_pdf") else ""
        raise ToolFailure(
            f"{action} needs a PDF, but '{meta.get('name')}' is {meta.get('content_type')}. "
            f"To look at an image file use get_file_page_image (or get_file_content for its bytes){convert}."
        )
    return meta


async def require_page(client: BackendClient, file_id: str, page: int, meta: dict[str, Any]) -> int:
    """Insist that ``page`` (1-based) exists in the stored PDF; return the page count.

    The Viewer can only put something on a page it renders, so a page number past
    the end of the document is an error here rather than a stored-but-invisible entry.
    """
    from acrobat_mcp import pdfgen  # local import: keeps PyMuPDF out of modules that do not need it

    content, _ = await client.get_bytes(f"/api/files/{path_id(file_id, 'File')}/content")
    try:
        count = pdfgen.page_count(content)
    except ValueError as exc:
        raise ToolFailure(f"Could not read '{meta.get('name')}' to check its pages: {exc}.") from exc
    if not 1 <= page <= count:
        raise ToolFailure(
            f"'page' is {page} but '{meta.get('name')}' has {count} page(s); pages are numbered from 1."
        )
    return count
