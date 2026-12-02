"""HTTP client for the Outlook backend.

Every tool - reads and writes alike - goes through the same FastAPI routes the web UI calls,
so the rows, derived fields and validation errors are the backend's own. Failures are turned
into ``ToolError`` carrying the backend's message, so an agent sees *why* a call was rejected.

The client sends no credential. The backend's privileged routes (state dump / restore, schema,
SQL, grading, changelog, seed, hub webhook, API docs) are refused here before any request is
made, so no tool can reach them even by mistake.

Every request passes through ``_send``, which also protects the backend from this server:
at most ``_MAX_IN_FLIGHT`` requests are in flight per server process (the rest wait their
turn), and a GET that gets no usable answer - HTTP 500 / 502 / 503 / 504 or a connection error -
is repeated after a short pause. Requests that write (POST, PUT, PATCH, DELETE) are sent once
and never repeated here.

The app answers some reads slowly (listing the 14,000-message Inbox or a full-text search takes
the backend one to three minutes on the shipped mailbox), so a read may take up to
``_READ_SECONDS`` before it is given up.
"""

from __future__ import annotations

import contextvars
import re
import threading
import time
from typing import Any

import httpx
from mcp.server.fastmcp.exceptions import ToolError

from outlook_mcp import config

_READ_SECONDS = 300.0
_TIMEOUT = httpx.Timeout(_READ_SECONDS, connect=5.0)
_LIMITS = httpx.Limits(max_connections=16, max_keepalive_connections=16)
_lock = threading.Lock()
_client: httpx.Client | None = None

_MAX_IN_FLIGHT = 6  # backend requests in flight per server process; further ones wait
_RETRY_STATUSES = frozenset({500, 502, 503, 504})
_RETRY_DELAYS = (0.3, 1.0, 2.5)  # seconds before the 2nd, 3rd and 4th attempt of a GET
_slots = threading.BoundedSemaphore(_MAX_IN_FLIGHT)
# The writes one tool call has sent so far. Each MCP request is handled in its own task, hence
# its own context, so the list starts empty for every call without anyone resetting it.
_writes_sent: contextvars.ContextVar[list[str] | None] = contextvars.ContextVar(
    "outlook_mcp_writes_sent", default=None
)

# The harness routes of backend/app (state, schema, SQL, grading, changelog, seed, the hub's
# webhook) and the API docs - never called by this server.
PROTECTED_PREFIXES: tuple[str, ...] = (
    "/api/state",
    "/api/v2/state",
    "/api/schema",
    "/api/grade",
    "/api/sql",
    "/api/dbchangelog",
    "/api/seed",
    "/api/webhook",
    "/api/docs",
    "/api/redoc",
    "/api/openapi.json",
)
_FILENAME_RE = re.compile(r'filename="?([^";]+)"?', re.IGNORECASE)


def _get_client() -> httpx.Client:
    global _client
    with _lock:
        if _client is None:
            _client = httpx.Client(base_url=config.backend_url(), timeout=_TIMEOUT, limits=_LIMITS)
        return _client


def _detail_text(payload: Any) -> str:
    """Flatten a FastAPI error body into one readable sentence."""
    if isinstance(payload, dict):
        detail = payload.get("detail")
        if isinstance(detail, str):
            return detail
        if isinstance(detail, list):
            parts: list[str] = []
            for item in detail:
                if isinstance(item, dict):
                    loc = [str(p) for p in item.get("loc", []) if p not in ("body", "query", "path")]
                    where = ".".join(loc)
                    msg = str(item.get("msg", "invalid value"))
                    parts.append(f"{where}: {msg}" if where else msg)
                else:
                    parts.append(str(item))
            return "; ".join(parts)
        if detail is not None:
            return str(detail)
    if isinstance(payload, str) and payload.strip():
        return payload.strip()[:300]
    return ""


class BackendError(ToolError):
    """A backend call failed; ``status`` is the HTTP status (0 when unreachable)."""

    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


def _note_write(method: str, bare_path: str) -> None:
    sent = _writes_sent.get()
    if sent is None:
        sent = []
        _writes_sent.set(sent)
    sent.append(f"{method} {bare_path}")


def _read_failure(what: str) -> str:
    """The error for a GET that got no answer: what happened, and whether to call again.

    A read changes nothing, so the tool call can simply be repeated - unless the same call had
    already sent a write before this read (a send read back afterwards), in which case repeating
    it could do the write twice.
    """
    sent = _writes_sent.get()
    if sent:
        return (
            f"{what} Before that read this call had already sent {', '.join(sent)}, so do not simply "
            "repeat it: look at the current state with a read tool first to see whether the change was made."
        )
    return f"{what} The same call can be tried again."


def _send(method: str, path: str, **kwargs: Any) -> httpx.Response:
    """Send one request to the backend; every tool's traffic goes through here.

    Holds one of the ``_MAX_IN_FLIGHT`` slots while the request is in flight. A GET answered
    with HTTP 500 / 502 / 503 / 504, or cut short by a connection error, is repeated after each
    of ``_RETRY_DELAYS``; when it still fails the error says the backend did not answer the read
    (the backend's own 5xx text is internal and is not passed on). Any other method is sent
    exactly once, and its response or failure is reported as before.
    """
    bare = path.split("?", 1)[0]
    if any(bare == prefix or bare.startswith(prefix + "/") for prefix in PROTECTED_PREFIXES):
        raise BackendError(f"{bare} is a privileged backend route; this server does not call it.", 403)
    reading = method == "GET"
    if not reading:
        _note_write(method, bare)
    attempts = len(_RETRY_DELAYS) + 1 if reading else 1
    for attempt in range(1, attempts + 1):
        try:
            with _slots:
                response = _get_client().request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            # The address is the server's own configuration: it is never printed to a caller.
            if isinstance(exc, httpx.ReadTimeout):
                unreachable = (
                    f"The Outlook backend did not finish answering within {int(_READ_SECONDS)} seconds "
                    f"({method} {bare})."
                )
            else:
                unreachable = (
                    f"Could not reach the Outlook backend ({type(exc).__name__}): it is not answering this "
                    "server. No tool argument changes that."
                )
            if not reading:
                raise BackendError(
                    unreachable + " The request may or may not have been carried out: check with a read tool "
                    "before sending it again."
                ) from exc
            # A read the backend accepted but did not finish within the timeout is not asked again.
            again = isinstance(exc, httpx.TransportError) and not isinstance(exc, httpx.ReadTimeout)
            if again and attempt < attempts:
                time.sleep(_RETRY_DELAYS[attempt - 1])
                continue
            tried = f" This read (GET {bare}) was tried {attempt} times." if attempt > 1 else ""
            raise BackendError(_read_failure(unreachable + tried)) from exc
        status = response.status_code
        if not reading or status < 500:
            return response
        if status in _RETRY_STATUSES and attempt < attempts:
            time.sleep(_RETRY_DELAYS[attempt - 1])
            continue
        tried = f"{attempt} times" if attempt > 1 else "once"
        raise BackendError(
            _read_failure(f"The backend failed to answer this read (GET {bare}: HTTP {status}, tried {tried})."),
            status,
        )
    raise AssertionError("unreachable")  # the loop returns or raises on its last attempt


def _raise_for_status(response: httpx.Response, method: str, path: str, not_found: str | None) -> None:
    status = response.status_code
    if status < 400:
        return
    try:
        payload: Any = response.json()
    except ValueError:
        payload = response.text
    detail = _detail_text(payload)
    bare = path.split("?", 1)[0]
    if status == 404 and not_found:
        raise BackendError(not_found, status)
    if status >= 500:
        raise BackendError(
            f"The backend failed while handling {method} {bare} (HTTP {status})" + (f": {detail}" if detail else "."),
            status,
        )
    raise BackendError(detail or f"{method} {bare} was rejected (HTTP {status}).", status)


def request(
    method: str,
    path: str,
    *,
    json_body: Any = None,
    params: dict[str, Any] | None = None,
    not_found: str | None = None,
) -> Any:
    """Call ``path`` on the Outlook backend and return the decoded JSON body (``None`` for 204).

    ``not_found`` replaces the message for a 404 so the tool can say which argument was wrong.
    """
    kwargs: dict[str, Any] = {}
    if params:
        kwargs["params"] = {k: v for k, v in params.items() if v is not None}
    if json_body is not None:
        kwargs["json"] = json_body
    response = _send(method, path, **kwargs)
    _raise_for_status(response, method, path, not_found)
    if response.status_code == 204 or not response.content:
        return None
    try:
        return response.json()
    except ValueError:
        return response.text


def get(path: str, **kwargs: Any) -> Any:
    return request("GET", path, **kwargs)


def get_or_none(path: str, **kwargs: Any) -> Any:
    """GET that answers ``None`` instead of raising when the backend says 404."""
    try:
        return request("GET", path, **kwargs)
    except BackendError as exc:
        if exc.status == 404:
            return None
        raise


def post(path: str, json_body: Any = None, **kwargs: Any) -> Any:
    return request("POST", path, json_body=json_body, **kwargs)


def patch(path: str, json_body: Any = None, **kwargs: Any) -> Any:
    return request("PATCH", path, json_body=json_body, **kwargs)


def put(path: str, json_body: Any = None, **kwargs: Any) -> Any:
    return request("PUT", path, json_body=json_body, **kwargs)


def delete(path: str, **kwargs: Any) -> Any:
    return request("DELETE", path, **kwargs)


def download(path: str, *, not_found: str | None = None) -> tuple[bytes, str, str | None]:
    """GET a binary resource; returns ``(content, content_type, filename or None)``.

    The file name is the one the backend puts in ``Content-Disposition``.
    """
    response = _send("GET", path)
    _raise_for_status(response, "GET", path, not_found)
    match = _FILENAME_RE.search(response.headers.get("content-disposition", ""))
    return (
        response.content,
        response.headers.get("content-type", "application/octet-stream"),
        match.group(1).strip() if match else None,
    )
