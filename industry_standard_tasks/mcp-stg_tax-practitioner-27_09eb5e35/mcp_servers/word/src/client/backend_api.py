"""Thin async client for the RL backend routes the editor UI itself calls.

Every tool of the server - reads included - goes through this client, so the state a tool
produces is produced by the same backend route (and therefore the same service code, derived
fields and validation) the UI uses for that action.  The client sends no credential: the
app's feature routes need none, and the protected administrative routes (``/api/state``,
``/api/sql``, ``/api/seed``, ...) are never called.

Every request stays on the feature route it was written for.  An id put into a path must be a
whole number (:func:`_num`); a document title must hold no '/', '\\', '%', '?', '#' or control
character and not be dots alone (:func:`title_fits_path`), and is then percent-encoded.  This
matters because nginx in front of the backend percent-decodes the path and resolves '..'
before routing: ``/api/documents/by-name/..%2F..%2Fstate`` reaches ``/api/state``.  As a
backstop, :meth:`BackendAPI.request` refuses any path whose segments, percent-decoded until
nothing changes, are empty, dots alone or hold '/', '\\', '?', '#' or a control character, any
path outside ``/api/`` and every harness route (:func:`route_problem`); and an httpx request
hook applies the same check to the path really sent, redirects included.

Failures are raised as :class:`BackendError` carrying the backend's own ``detail`` message, so
tools can pass it on to the agent unchanged.

Protection of the backend under load - all of it in :meth:`BackendAPI.request`, the one method
every request of the server goes through:

* at most :data:`MAX_REQUESTS_IN_FLIGHT` requests are with the backend at any time, counted
  over the whole server process; further requests wait for a free slot (waiting is not an
  error and does not count against the request's timeout);
* a ``GET`` that is answered with HTTP 500, 502, 503 or 504, or that fails with a connection
  error, is sent again after :data:`READ_RETRY_DELAYS` (three more attempts at most).  ``POST``,
  ``PUT``, ``PATCH`` and ``DELETE`` are never sent twice;
* a ``GET`` that still fails with a 5xx is reported as what it is - the backend did not answer
  a read, and the call can be made again - without the backend's internal error text.
"""

from __future__ import annotations

import asyncio
import logging
import re
import weakref
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import quote, unquote

import httpx

from ..config import settings

logger = logging.getLogger(__name__)

# Requests the server has with the backend at one time (per server process).
MAX_REQUESTS_IN_FLIGHT = 6
# A GET answered with one of these is sent again ...
READ_RETRY_STATUSES = frozenset({500, 502, 503, 504})
# ... after these pauses in seconds: three more attempts, then the failure is reported.
READ_RETRY_DELAYS: tuple[float, ...] = (0.3, 1.0, 2.5)
# Connection errors: the request did not reach the backend or the connection broke before an
# answer came.  (A backend that accepted the request and stays silent for the whole 30 s
# timeout is not retried: three more waits of that length help nobody.)
_CONNECTION_ERRORS = (httpx.NetworkError, httpx.RemoteProtocolError, httpx.ConnectTimeout, httpx.PoolTimeout)

# The server process runs one event loop; the slots are kept per loop so that the module also
# works where several loops are started one after the other (tests).
_slots_by_loop: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore]" = weakref.WeakKeyDictionary()


def _request_slots() -> asyncio.Semaphore:
    """The process-wide slots for requests in flight (:data:`MAX_REQUESTS_IN_FLIGHT`)."""
    loop = asyncio.get_running_loop()
    slots = _slots_by_loop.get(loop)
    if slots is None:
        slots = _slots_by_loop[loop] = asyncio.Semaphore(MAX_REQUESTS_IN_FLIGHT)
    return slots


async def _pause(seconds: float) -> None:
    """Wait before a read is sent again (its own function so a test can watch the pauses)."""
    await asyncio.sleep(seconds)


class BackendError(Exception):
    """A backend request failed (HTTP error status or no connection)."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


# ----------------------------------------------------------------------
# which paths a request may go to
# ----------------------------------------------------------------------

# The app's harness and hub routes.  No tool needs them, so no request is sent to any of them,
# whether or not the backend asks for a key there (this image serves /api/state without one).
# The same routes without /api are outside /api/ and refused as such.
HARNESS_ROUTES: tuple[str, ...] = (
    "/api/state", "/api/v2/state", "/api/sql", "/api/schema", "/api/seed", "/api/grade",
    "/api/reset", "/api/dbchangelog", "/api/webhook", "/api/docs", "/api/redoc", "/api/openapi.json",
)
# What a path segment must not hold once decoded: it would end the segment or the path there.
_NOT_IN_SEGMENT = re.compile(r"[/\\?#\x00-\x1f\x7f]")
# What a document title must not hold to be sent as the by-name route's segment ('%' as well:
# an escape in the title would be decoded on the way into another character).
_NOT_IN_TITLE = re.compile(r"[/\\%?#\x00-\x1f\x7f]")
_DIGITS = re.compile(r"[0-9]{1,19}")


def _fully_decoded(segment: str) -> str:
    """*segment* percent-decoded again and again until nothing changes (each pass shortens it)."""
    while True:
        decoded = unquote(segment)
        if decoded == segment:
            return segment
        segment = decoded


def route_problem(path: str) -> str | None:
    """Why no request may be sent to *path*, or ``None`` when it is a plain feature route.

    *path* is what follows the backend's base URL, without the query (``/api/documents/7``).
    Each segment is percent-decoded until nothing changes - nginx in front of the backend
    decodes the path, ``%2F`` included, and resolves dot segments before it routes - and a
    segment that is then empty or dots alone, or holds '/', '\\', '?', '#' or a control
    character, could take the request to another route than the one written, so it is refused;
    so is a path outside ``/api/`` and every harness route (:data:`HARNESS_ROUTES`).
    """
    if not path.startswith("/api/"):
        return "it is not one of the app's /api routes"
    segments: list[str] = []
    for raw in path[1:].split("/"):
        segment = _fully_decoded(raw)
        if not segment:
            return "it has an empty path segment"
        if not segment.strip().strip("."):
            return "it has a '.' or '..' path segment"
        if _NOT_IN_SEGMENT.search(segment):
            return "a path segment holds '/', '\\', '?', '#' or a control character"
        segments.append(segment)
    route = ("/" + "/".join(segments)).lower()
    if route.startswith(HARNESS_ROUTES):
        return "it is one of the app's harness or hub routes, which this server never uses"
    return None


def _refusal(problem: str) -> str:
    # The path itself is not repeated: what an agent typed is in its own call already.
    return f"Refusing to call this route: {problem}. This server only calls the app's feature routes."


def _sent_path_check(base_url: str) -> Callable[[httpx.Request], Awaitable[None]]:
    """httpx request hook: :func:`route_problem` on the path really sent (each redirect followed too)."""
    base_path = httpx.URL(base_url).raw_path.decode("ascii", "replace").rstrip("/")

    async def check(request: httpx.Request) -> None:
        sent = request.url.raw_path.decode("ascii", "replace").split("?", 1)[0]
        if base_path and not sent.startswith(base_path + "/"):
            problem: str | None = "it is outside the app's routes"
        else:
            problem = route_problem(sent[len(base_path):])
        if problem is not None:
            raise BackendError(_refusal(problem))

    return check


def title_fits_path(title: str) -> bool:
    """Whether *title* may be sent as the segment of ``GET /api/documents/by-name/{title}``.

    Not when it is empty or dots alone, or holds '/', '\\', '%', '?', '#' or a control
    character: once nginx has decoded it, such a title would name another route (``../../state``
    is ``/api/state``).  Callers match such a title on the document list instead.
    """
    return bool(title.strip().strip(".")) and not _NOT_IN_TITLE.search(title)


def _num(value: Any, kind: str) -> str:
    """*value* as the id segment of a path; the app's ids are whole numbers.

    Tools pass ids they took from the backend or converted with ``int()``; anything else is
    refused before a request is made.
    """
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    if isinstance(value, str) and _DIGITS.fullmatch(value):
        return value
    shown = repr(value) if len(repr(value)) <= 60 else repr(value)[:57] + "..."
    raise ValueError(f"{kind} not found: {shown} is not an id. Ids are whole numbers, taken from tool results.")


def _format_detail(payload: Any) -> str:
    """Turn a FastAPI error body into one readable line."""
    if isinstance(payload, dict) and "detail" in payload:
        detail = payload["detail"]
        if isinstance(detail, str):
            return detail
        if isinstance(detail, list):
            parts = []
            for item in detail:
                if isinstance(item, dict):
                    loc = [str(p) for p in item.get("loc", []) if p not in ("body", "query", "path")]
                    where = ".".join(loc)
                    msg = item.get("msg", "invalid value")
                    parts.append(f"{where}: {msg}" if where else str(msg))
                else:
                    parts.append(str(item))
            return "; ".join(parts)
        return str(detail)
    return str(payload)


class BackendAPI:
    """Async context manager around one ``httpx.AsyncClient`` bound to ``RL_BACKEND_URL``."""

    def __init__(self, base_url: str | None = None, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.base_url = (base_url or settings.rl_backend_url).rstrip("/")
        self._client: httpx.AsyncClient | None = None
        self._transport = transport  # None: httpx's own network transport (a test passes a mock)
        # The last write of this tool call that the backend accepted ("POST /api/..."), if any.
        self._accepted_write: str | None = None

    async def __aenter__(self) -> "BackendAPI":
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=30.0,
            follow_redirects=True,
            transport=self._transport,
            event_hooks={"request": [_sent_path_check(self.base_url)]},
        )
        return self

    async def __aexit__(self, *exc_info: Any) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    # ------------------------------------------------------------------
    # low level
    # ------------------------------------------------------------------

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: Any = None,
        allow_404: bool = False,
    ) -> Any:
        """Send one request; return the decoded JSON body (``None`` for an allowed 404).

        Every request of the server passes here, so this is where the backend is protected:
        the request takes one of the :data:`MAX_REQUESTS_IN_FLIGHT` slots while it is with the
        backend, and a read (``GET``) that fails on the backend's side is sent again (see the
        module docstring).  A write is sent exactly once.  A path that is not a plain feature
        route, or is a harness route, is refused before anything is sent (:func:`route_problem`).
        """
        assert self._client is not None, "BackendAPI must be used as an async context manager"
        problem = route_problem(path)
        if problem is not None:
            raise BackendError(_refusal(problem))
        if params:
            params = {k: v for k, v in params.items() if v is not None}
        is_read = method.upper() == "GET"
        pauses = READ_RETRY_DELAYS if is_read else ()
        attempts = 0
        while True:
            attempts += 1
            try:
                # The slot is held only while the request is with the backend - not while a
                # read waits for its next attempt.
                async with _request_slots():
                    response = await self._client.request(method, path, params=params, json=json)
            except httpx.RequestError as exc:
                if isinstance(exc, _CONNECTION_ERRORS) and attempts <= len(pauses):
                    logger.warning("GET %s: %s (attempt %d), trying again", path, type(exc).__name__, attempts)
                    await _pause(pauses[attempts - 1])
                    continue
                raise BackendError(self._unreachable_message(exc, is_read, attempts)) from exc
            if is_read and response.status_code in READ_RETRY_STATUSES and attempts <= len(pauses):
                logger.warning("GET %s: HTTP %d (attempt %d), trying again", path, response.status_code, attempts)
                await _pause(pauses[attempts - 1])
                continue
            break
        if response.status_code == 404 and allow_404:
            return None
        if response.status_code >= 400:
            try:
                detail = _format_detail(response.json())
            except ValueError:
                detail = response.text.strip() or response.reason_phrase
            if is_read and response.status_code >= 500:
                # The backend's own text for a 5xx describes its internals, not the call; it is
                # logged here and the agent is told what it can act on.
                logger.warning("GET %s failed with HTTP %d after %d attempt(s): %s",
                               path, response.status_code, attempts, detail[:500])
                raise BackendError(
                    self._failed_read_message(path, response.status_code, attempts),
                    status=response.status_code,
                )
            if response.status_code == 401:
                detail = (
                    f"{detail} (this route needs a credential; the MCP server holds none and only "
                    "uses the app's open feature routes)"
                )
            raise BackendError(
                f"Backend rejected {method} {path}: {detail} (HTTP {response.status_code})",
                status=response.status_code,
            )
        if not is_read:
            self._accepted_write = f"{method.upper()} {path}"
        if response.status_code == 204 or not response.content:
            return None
        try:
            return response.json()
        except ValueError as exc:
            raise BackendError(f"Backend returned a non-JSON body for {method} {path}") from exc

    def _retry_advice(self) -> str:
        """What the agent can do after a read failed on the backend's side."""
        if self._accepted_write is None:
            return "The same call can be tried again."
        # e.g. the copy was made and only the read of its pages failed: calling again would copy twice
        return (
            f"Before that read the backend had already accepted {self._accepted_write} from this call, "
            "so look at the result with a reading tool before calling it again."
        )

    def _failed_read_message(self, path: str, status: int, attempts: int) -> str:
        times = "once" if attempts == 1 else f"{attempts} times"
        return (
            f"The Word backend failed to answer this read (GET {path}: HTTP {status}, tried {times}). "
            f"The failure is on the backend's side, not in the arguments of the call. {self._retry_advice()}"
        )

    def _unreachable_message(self, exc: httpx.RequestError, is_read: bool, attempts: int) -> str:
        # The address the server was given is its operator's business, not the caller's: an
        # agent cannot change it and is not shown it (the server's start-up log has it).
        message =f"Cannot reach the Word backend ({type(exc).__name__}"
        message += f", tried {attempts} times). " if attempts > 1 else "). "
        message += "The Word backend is not answering; nothing is wrong with the arguments of the call."
        if is_read:
            message += " " + self._retry_advice()
        return message

    # ------------------------------------------------------------------
    # config / users
    # ------------------------------------------------------------------

    async def get_default_user_id(self) -> int:
        """The user the UI acts as (``GET /api/health/config`` -> ``default_user_id``)."""
        data = await self.request("GET", "/api/health/config")
        return int(data["default_user_id"])

    async def workspace_now(self) -> str | None:
        """The workspace's current date and time as the Word backend reports it.

        ``GET /api/health`` -> ``timestamp``.  The workspace runs on a date of its own (the
        backend's "now"), which is not the clock of the machine a caller sits at; the rows
        the backend writes are stamped by its server clock instead.  ``None`` when the
        backend does not say.
        """
        try:
            data = await self.request("GET", "/api/health")
        except BackendError:
            return None
        stamp = data.get("timestamp") if isinstance(data, dict) else None
        return stamp if isinstance(stamp, str) and stamp else None

    async def list_users(self) -> list[dict[str, Any]]:
        data = await self.request("GET", "/api/users", params={"limit": 1000})
        return list(data.get("users", []))

    async def get_user(self, user_id: int) -> dict[str, Any] | None:
        return await self.request("GET", f"/api/users/{_num(user_id, 'User')}", allow_404=True)

    # ------------------------------------------------------------------
    # documents
    # ------------------------------------------------------------------

    async def list_documents(
        self, include_deleted: bool = False, owner_id: int | None = None
    ) -> list[dict[str, Any]]:
        docs: list[dict[str, Any]] = []
        skip = 0
        while True:
            data = await self.request(
                "GET",
                "/api/documents",
                params={
                    "limit": 1000,
                    "skip": skip,
                    "include_deleted": str(include_deleted).lower(),
                    "owner_id": owner_id,
                },
            )
            page = list(data.get("documents", []))
            docs.extend(page)
            skip += len(page)
            if not page or skip >= int(data.get("total", 0)):
                break
        return docs

    async def list_shared_documents(self, user_id: int) -> list[dict[str, Any]]:
        """``GET /api/documents/shared/{user_id}``: the documents the home page's Shared tab lists
        (another user owns them and a document_shares row gives this user access)."""
        docs: list[dict[str, Any]] = []
        skip = 0
        while True:
            data = await self.request("GET", f"/api/documents/shared/{_num(user_id, 'User')}", params={"limit": 1000, "skip": skip})
            page = list(data.get("documents", []))
            docs.extend(page)
            skip += len(page)
            if not page or skip >= int(data.get("total", 0)):
                break
        return docs

    async def folder_paths(self, folder_ids: Any) -> dict[int, str]:
        """Folder id -> its path of names ('Northsail Outfitters / Memos'), as the file browser shows it.

        ``GET /api/folders/{id}`` for each folder and its parents (the list route only returns
        one level).  A folder that cannot be read is simply left out.
        """
        cache: dict[Any, dict[str, Any] | None] = {}

        async def load(folder_id: Any) -> dict[str, Any] | None:
            if folder_id not in cache:
                try:
                    cache[folder_id] = await self.request("GET", f"/api/folders/{_num(folder_id, 'Folder')}", allow_404=True)
                except (BackendError, ValueError):
                    cache[folder_id] = None
            return cache[folder_id]

        paths: dict[int, str] = {}
        for folder_id in {f for f in folder_ids if f is not None}:
            names: list[str] = []
            current, hops = folder_id, 0
            while current is not None and hops < 20:
                folder = await load(current)
                if folder is None:
                    break
                names.append(str(folder.get("name")))
                current, hops = folder.get("parent_folder_id"), hops + 1
            if names:
                paths[folder_id] = " / ".join(reversed(names))
        return paths

    async def get_document(self, document_id: int) -> dict[str, Any] | None:
        return await self.request("GET", f"/api/documents/{_num(document_id, 'Document')}", allow_404=True)

    async def get_documents_by_name(self, name: str) -> list[dict[str, Any]]:
        """``GET /api/documents/by-name/{title}``: the documents with exactly this title (not deleted).

        Only for a title that :func:`title_fits_path` accepts; callers match any other title on
        the document list.
        """
        if not title_fits_path(name):
            raise ValueError(
                "This title cannot be looked up by name: it is empty or dots alone, or holds '/', '\\', '%', "
                "'?', '#' or a control character."
            )
        data = await self.request("GET", f"/api/documents/by-name/{quote(name, safe='')}")
        return list(data.get("documents", []))

    async def create_document(self, owner_id: int, title: str) -> dict[str, Any]:
        return await self.request("POST", "/api/documents", json={"owner_id": owner_id, "title": title})

    async def update_document(self, document_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        return await self.request("PATCH", f"/api/documents/{_num(document_id, 'Document')}", json=payload)

    async def duplicate_document(self, document_id: int, new_title: str) -> dict[str, Any]:
        return await self.request(
            "POST", f"/api/documents/{_num(document_id, 'Document')}/duplicate", params={"new_title": new_title}
        )

    async def delete_document(self, document_id: int, deleted_by: int) -> dict[str, Any]:
        return await self.request(
            "DELETE", f"/api/documents/{_num(document_id, 'Document')}", params={"deleted_by": deleted_by}
        )

    async def get_settings(self, document_id: int) -> dict[str, Any]:
        return await self.request("GET", f"/api/documents/{_num(document_id, 'Document')}/settings")

    async def update_settings(self, document_id: int, settings_patch: dict[str, Any]) -> dict[str, Any]:
        return await self.request(
            "PATCH", f"/api/documents/{_num(document_id, 'Document')}/settings", json=settings_patch
        )

    # ------------------------------------------------------------------
    # blocks (pages)
    # ------------------------------------------------------------------

    async def create_page_block(self, document_id: int, block_index: int, content: str) -> dict[str, Any]:
        """A new page, as the editor's page break / overflow creates it (``createPageBlock``)."""
        return await self.create_block({
            "document_id": document_id,
            "block_type": "page",
            "block_index": block_index,
            "page_number": block_index + 1,
            "content": content,
        })

    async def get_blocks(self, document_id: int) -> list[dict[str, Any]]:
        data = await self.request("GET", f"/api/blocks/document/{_num(document_id, 'Document')}")
        blocks = data.get("blocks", []) if isinstance(data, dict) else data
        return list(blocks or [])

    async def create_block(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self.request("POST", "/api/blocks", json=payload)

    async def update_block(self, block_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        return await self.request("PATCH", f"/api/blocks/{_num(block_id, 'Block')}", json=payload)

    # ------------------------------------------------------------------
    # comments
    # ------------------------------------------------------------------

    async def list_comments(self, document_id: int, include_resolved: bool = True) -> list[dict[str, Any]]:
        """The comments and replies of a document.

        ``include_resolved=False`` is the route's own default and what the editor shows beside
        the text: the threads whose first comment is not resolved, with their replies.  The
        resolved threads are then not sent by the backend at all.  ``True`` is what the
        Comments pane loads: every thread.
        """
        comments: list[dict[str, Any]] = []
        skip = 0
        while True:
            data = await self.request(
                "GET",
                f"/api/comments/document/{_num(document_id, 'Document')}",
                params={"include_resolved": "true" if include_resolved else "false", "skip": skip, "limit": 1000},
            )
            page = list(data.get("comments", []))
            comments.extend(page)
            skip += len(page)
            if not page or skip >= int(data.get("total", 0)):
                break
        return comments

    async def get_comment(self, comment_id: int) -> dict[str, Any] | None:
        return await self.request("GET", f"/api/comments/{_num(comment_id, 'Comment')}", allow_404=True)

    async def create_comment(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self.request("POST", "/api/comments", json=payload)

    async def update_comment(self, comment_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        return await self.request("PATCH", f"/api/comments/{_num(comment_id, 'Comment')}", json=payload)

    async def resolve_comment(self, comment_id: int) -> dict[str, Any]:
        return await self.request("POST", f"/api/comments/{_num(comment_id, 'Comment')}/resolve")

    async def unresolve_comment(self, comment_id: int) -> dict[str, Any]:
        return await self.request("POST", f"/api/comments/{_num(comment_id, 'Comment')}/unresolve")

    async def delete_comment(self, comment_id: int) -> dict[str, Any]:
        return await self.request("DELETE", f"/api/comments/{_num(comment_id, 'Comment')}")

    # ------------------------------------------------------------------
    # version history
    # ------------------------------------------------------------------

    async def list_versions(self, document_id: int) -> list[dict[str, Any]]:
        """Saved versions of a document (what the Version History panel loads)."""
        versions: list[dict[str, Any]] = []
        skip = 0
        while True:
            data = await self.request(
                "GET", f"/api/versions/document/{_num(document_id, 'Document')}", params={"skip": skip, "limit": 1000}
            )
            page = list(data.get("versions", [])) if isinstance(data, dict) else list(data or [])
            versions.extend(page)
            skip += len(page)
            total = int(data.get("total", 0)) if isinstance(data, dict) else len(versions)
            if not page or skip >= total:
                break
        return versions
