"""HTTP client for the app's own backend (``RL_BACKEND_URL``).

Every tool, reads included, goes through the route the UI calls, so the rows,
derived fields, cascades and validation errors are exactly what the UI would
produce. The client sends no credential: the app's feature routes are open, and
the backend's privileged harness routes (state dump, SQL, seed, schema, grade,
changelog, API docs, the hub's webhook) are refused here before any request is made.
Backend failures are turned into ``ToolError`` with the backend's own message.

A request can only land on the route it was written for. Every id a tool puts
into a path goes through ``seg``, which refuses anything that is not an id the
app could have handed out ('../state', 'x%2f..', '1?x=1', ...): the nginx in front
of the backend decodes ``%2F`` and resolves '..' before routing, so encoding such
a value is not enough. ``_feature_path`` refuses a harness route or a path that
is not a plain feature route as written, and ``_route_problem`` looks again at
the path httpx is really about to send (each segment percent-decoded until it no
longer changes; no '.' / '..' / empty segment, no '/', '\\', '?', '#', '%' or
control character inside one, nothing outside /api, no harness route), both in
``_send`` and in an httpx request hook that also sees any redirect followed.

Every request leaves through ``_send``, which protects the backend from a burst
of tool calls: at most ``MAX_IN_FLIGHT`` requests are in flight per server
process and the rest wait their turn; a GET the backend fails (HTTP 500 / 502 /
503 / 504, or the connection failing) is asked again after a short pause, up to
three times. POST / PUT / PATCH / DELETE are sent once and never repeated.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from typing import Any, Optional
from urllib.parse import quote, unquote

import httpx
from mcp.server.fastmcp.exceptions import ToolError

from whatsapp_mcp.config import get_settings

_clients: dict[int, httpx.AsyncClient] = {}

# Paths under /api that belong to the RL harness, not to the app. No tool may call them.
# (/webhook is where the suite's control hub delivers cross-app events to this backend.)
_HARNESS_PREFIXES = (
    "/state", "/v2/state", "/schema", "/grade", "/sql", "/dbchangelog", "/seed",
    "/docs", "/redoc", "/openapi.json", "/webhook",
)
# What every id the app hands out is made of: 'chat_1f5e…', 'm_a03b…', 'c_0b71…', 'u_owner',
# 'dir_bbc_news', JIDs such as '9191…@s.whatsapp.net' / '6353…@g.us' / '…:12@s.whatsapp.net'.
_PATH_ID = re.compile(r"[A-Za-z0-9._@:-]{1,200}")
# Never part of one decoded path segment: these split, end or escape a path, or are control characters.
_NOT_IN_SEGMENT = re.compile(r"[/\\?#%\x00-\x1f\x7f]")
# Largest attachment the server will pull into memory for one tool call.
MAX_DOWNLOAD_BYTES = 64 * 1024 * 1024

# The server dropped the connection mid-request instead of answering.
_DROPPED = (httpx.ReadError, httpx.WriteError, httpx.RemoteProtocolError)

# At most this many backend requests in flight per server process; the rest wait their turn.
MAX_IN_FLIGHT = 6
# A GET answered with one of these, or whose connection failed, is asked again after these
# pauses (seconds). Only GET: any other method may already have been applied.
RETRY_STATUSES = frozenset({500, 502, 503, 504})
RETRY_PAUSES = (0.3, 1.0, 2.5)
# No answer because the connection failed: refused, reset, closed half-way, none to be had.
# (A backend that is merely slow is not asked again: that is the response timeout.)
_CONNECTION_ERRORS = (
    httpx.NetworkError, httpx.RemoteProtocolError, httpx.ConnectTimeout, httpx.PoolTimeout,
)

_gates: dict[asyncio.AbstractEventLoop, asyncio.Semaphore] = {}
# Set once the running tool call has sent a request that changes data. The server clears it
# when a call starts (start_call), and each call is handled in a task of its own besides.
_wrote: ContextVar[bool] = ContextVar("whatsapp_mcp_wrote", default=False)


class BackendError(ToolError):
    """A backend failure, with the HTTP status (599 = connection dropped) for callers that branch on it."""

    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.status = status


def _client() -> httpx.AsyncClient:
    """One pooled client per running event loop (stdio and HTTP both use one loop)."""
    loop_id = id(asyncio.get_running_loop())
    client = _clients.get(loop_id)
    if client is None or client.is_closed:
        settings = get_settings()
        base = httpx.URL(f"{settings.backend_url}/api/")
        client = httpx.AsyncClient(
            base_url=base,
            headers={"Accept": "application/json"},
            timeout=settings.timeout_seconds,
            event_hooks={"request": [_leaving(base)]},
        )
        _clients[loop_id] = client
    return client


def _leaving(base: httpx.URL) -> Callable[[httpx.Request], Awaitable[None]]:
    """The last look at every request on its way out, any redirect httpx follows included."""

    async def check(request: httpx.Request) -> None:
        _check_sent(request.url, base)

    return check


def start_call() -> None:
    """A tool call begins: it has sent nothing to the backend yet."""
    _wrote.set(False)


def _gate() -> asyncio.Semaphore:
    """The in-flight limit of the running event loop (a server process runs one loop)."""
    loop = asyncio.get_running_loop()
    gate = _gates.get(loop)
    if gate is None:
        gate = _gates[loop] = asyncio.Semaphore(MAX_IN_FLIGHT)
    return gate


async def _send(method: str, url: str, **kwargs: Any) -> httpx.Response:
    """Send one backend request. The one place a request leaves this server.

    The request waits for one of the ``MAX_IN_FLIGHT`` places and holds it only
    while the backend is working on it. A GET that comes back with one of
    ``RETRY_STATUSES`` or loses its connection is sent again after each of
    ``RETRY_PAUSES``; the last answer (or connection error) is the caller's.
    Any other method is sent exactly once. The URL httpx builds is checked
    (``_check_sent``) before anything is sent.
    """
    http = _client()
    follow = kwargs.pop("follow_redirects", httpx.USE_CLIENT_DEFAULT)
    outgoing = http.build_request(method, url, **kwargs)
    _check_sent(outgoing.url, http.base_url)
    pauses = RETRY_PAUSES if method == "GET" else ()
    if method != "GET":
        _wrote.set(True)
    for pause in (*pauses, None):
        try:
            async with _gate():
                response = await http.send(outgoing, follow_redirects=follow)
        except _CONNECTION_ERRORS:
            if pause is None:
                raise
        else:
            if pause is None or response.status_code not in RETRY_STATUSES:
                return response
        await asyncio.sleep(pause)
    raise AssertionError("unreachable")


def _read_failed(path: str, what: str) -> str:
    """The error for a read the backend did not answer, and whether the call can be repeated."""
    again = (
        "This call had already sent a change to the app before this read, so check the "
        "current state before calling it again."
        if _wrote.get()
        else "The same call can be tried again."
    )
    return f"The WhatsApp backend failed to answer this read (GET {path}: {what}). {again}"


def _attempts(status: int) -> str:
    tries = 1 + len(RETRY_PAUSES) if status in RETRY_STATUSES else 1
    return f"HTTP {status}" + (f" after {tries} attempts" if tries > 1 else "")


def _harness_prefix(route: str) -> Optional[str]:
    """The harness route ``route`` (relative to /api, decoded) names, compared case-insensitively."""
    low = route.lower()
    for prefix in _HARNESS_PREFIXES:
        if low == prefix or low.startswith(prefix + "/") or low.startswith(prefix + "."):
            return prefix
    return None


def _route_problem(route: str) -> Optional[str]:
    """Why no request may go to ``route``, or None for a plain feature route.

    ``route`` is the path after the backend's ``/api``, without the query, as written
    ('/v1/chats/919…%40g.us/members') or as httpx will send it. Each segment is
    percent-decoded until it no longer changes, which is what the nginx in front of
    the backend does before routing ('..%2fstate' is '../state' to it). A '.' or '..'
    segment, an empty one (a trailing slash aside), or a '/', '\\', '?', '#', '%' or
    control character inside one could take the request to another route than the
    one written; any of them is refused, and so is every harness route.
    """
    if not route.startswith("/"):
        return "it is not a path under the app's /api"
    segments = route[1:].split("/")
    if len(segments) > 1 and segments[-1] == "":
        segments.pop()  # a trailing slash
    decoded: list[str] = []
    for segment in segments:
        text = segment
        for _ in range(8):
            plain = unquote(text)
            if plain == text:
                break
            text = plain
        else:
            return "a path segment is percent-encoded over and over"
        if not text.strip():
            return "it has an empty path segment"
        if not text.strip().strip("."):
            return "it has a '.' or '..' path segment"
        if _NOT_IN_SEGMENT.search(text):
            return "a path segment holds a character that no route or id has"
        decoded.append(text)
    if _harness_prefix("/" + "/".join(decoded)):
        return "it is one of the backend's harness or hub routes, which this server never uses"
    return None


def _refusal(problem: str) -> ToolError:
    # The path itself is not repeated: what an agent put into it is not echoed back.
    return ToolError(
        f"Refusing to call this route: {problem}. This server only calls the app's feature routes."
    )


def _check_sent(url: httpx.URL, base: httpx.URL) -> None:
    """Refuse a request whose URL, exactly as httpx sends it, is not a plain feature route of the app.

    ``base`` is the client's base URL ('<backend>/api/'): the request must go to the
    same origin, under its path, and what follows must pass ``_route_problem``.
    """
    base_path = base.raw_path.decode("ascii", "replace").split("?", 1)[0].rstrip("/")
    sent = url.raw_path.decode("ascii", "replace").split("?", 1)[0]
    if (url.scheme, url.host, url.port) != (base.scheme, base.host, base.port) or not sent.startswith(
        base_path + "/"
    ):
        raise _refusal("it is outside the app's /api routes")
    problem = _route_problem(sent[len(base_path):])
    if problem is not None:
        raise _refusal(problem)


def _feature_path(path: str) -> str:
    """``path`` (relative to /api) if it is an app feature route as written; anything else is refused.

    Harness routes are refused by name (any spelling, any case), then any path that
    is not a plain feature route (``_route_problem``); a query belongs in ``params``,
    never in the path.
    """
    clean = "/" + path.split("?", 1)[0].lstrip("/")
    prefix = _harness_prefix(unquote(clean))
    if prefix:
        raise ToolError(
            f"Refusing to call the backend's privileged route /api{prefix}: this server only "
            "uses the app's own feature routes."
        )
    if "?" in path or "#" in path:
        raise _refusal("a query or fragment belongs in the request's parameters, not in its path")
    problem = _route_problem(path if path.startswith("/") else "/" + path)
    if problem is not None:
        raise _refusal(problem)
    return path


def seg(value: Any, kind: str = "Item") -> str:
    """One id as one path segment, percent-encoded (JIDs contain ``@`` / ``:``).

    Every id the app hands out holds only letters, digits, '_', '-', '.', '@' and ':'
    (``_PATH_ID``). A value with '/', '\\', '%', '?', '#', a space or a control
    character, or made of dots alone, cannot be one, and in a path it could take the
    request off its route ('../../state' after '/v1/communities/' names the harness's
    /api/state once nginx has decoded and resolved it), so it is refused before any
    request, worded like the app's own answer for a row that does not exist. ``kind``
    names the row: "Chat", "Message", "Contact", ...
    """
    text = str(value)
    if _PATH_ID.fullmatch(text) and text.strip("."):
        return quote(text, safe="")
    shown = repr(text) if len(text) <= 60 else repr(text[:57]) + "..."
    raise ToolError(
        f"{kind} not found: {shown} is not an id. Ids are taken from tool results and hold only "
        "letters, digits, '_', '-', '.', '@' and ':'."
    )


def _detail_message(payload: Any) -> Optional[str]:
    """Normalise FastAPI's two error envelopes into one readable sentence."""
    if not isinstance(payload, dict) or "detail" not in payload:
        return None
    detail = payload["detail"]
    if isinstance(detail, str):
        return detail
    if isinstance(detail, list):
        parts: list[str] = []
        for item in detail:
            if not isinstance(item, dict):
                parts.append(str(item))
                continue
            loc = [str(p) for p in item.get("loc", []) if p not in ("body", "query", "path")]
            msg = str(item.get("msg") or "invalid value")
            parts.append(f"{'.'.join(loc)}: {msg}" if loc else msg)
        return "; ".join(parts) or None
    if isinstance(detail, dict):
        if detail.get("reason") == "pin_limit_exceeded":
            return (
                f"pin limit reached: at most {detail.get('limit')} of this kind can be pinned; "
                "unpin one first"
            )
        return json.dumps(detail, ensure_ascii=False)
    return str(detail)


async def request(
    method: str,
    path: str,
    *,
    body: Any = None,
    params: Optional[dict[str, Any]] = None,
) -> Any:
    """Call ``<backend>/api<path>`` and return the decoded JSON body (``None`` for 204).

    Raises ``ToolError`` carrying the backend's validation message and status.
    """
    path = _feature_path(path)
    clean_params = {k: v for k, v in (params or {}).items() if v is not None}
    for key, value in list(clean_params.items()):
        if isinstance(value, bool):
            clean_params[key] = "true" if value else "false"
    try:
        response = await _send(method, path, json=body, params=clean_params or None)
    except _DROPPED as exc:
        if method == "GET":
            tries = 1 + len(RETRY_PAUSES)
            raise BackendError(
                _read_failed(path, f"the connection was closed, after {tries} attempts"), 599
            ) from exc
        raise BackendError(
            f"The backend closed the connection while handling {method} {path}, which usually "
            "means it hit an internal error. The change may not have been applied — read the "
            "current state before trying again.",
            599,
        ) from exc
    except httpx.HTTPError as exc:
        raise ToolError(
            f"The WhatsApp app could not be reached ({type(exc).__name__}) for {method} {path}. "
            "It may be starting or briefly unavailable; "
            + ("try the same call again shortly." if method == "GET" else
               "the change may not have been applied, so read the current state before trying again.")
        ) from exc

    if response.status_code >= 500 and method == "GET":
        # The backend's own text for an internal error is about its internals, not this read.
        raise BackendError(
            _read_failed(path, _attempts(response.status_code)), response.status_code
        )
    if response.status_code >= 400:
        try:
            payload = response.json()
        except ValueError:
            payload = None
        detail = _detail_message(payload) or (response.text or "").strip()[:300] or "request failed"
        if response.status_code in (401, 403) and detail in (
            "Authentication required",
            "Invalid credentials",
            "Invalid authorization header",
        ):
            raise ToolError(
                f"The backend refused {method} {path} as a protected route (HTTP "
                f"{response.status_code}). This server holds no credential and uses only the "
                "app's open feature routes, so this operation is not available."
            )
        raise BackendError(f"{detail} (backend HTTP {response.status_code})", response.status_code)

    if response.status_code == 204 or not response.content:
        return None
    try:
        return response.json()
    except ValueError as exc:
        raise ToolError(
            f"The backend returned a non-JSON response for {method} {path} "
            f"(HTTP {response.status_code})."
        ) from exc


async def get(path: str, **params: Any) -> Any:
    return await request("GET", path, params=params)


async def post(path: str, body: Any = None, **params: Any) -> Any:
    return await request("POST", path, body=body, params=params)


async def patch(path: str, body: Any = None) -> Any:
    return await request("PATCH", path, body=body)


async def put(path: str, body: Any = None) -> Any:
    return await request("PUT", path, body=body)


async def delete(path: str, **params: Any) -> Any:
    return await request("DELETE", path, params=params)


async def download(url_path: str) -> tuple[bytes, Optional[str]]:
    """Fetch a stored file the app serves (``/api/uploads/<name>``): (bytes, content type).

    ``url_path`` is the path the backend put on the record, e.g. a message's
    ``media.url``. Only files under the app's upload area are fetched, by a path that
    stays there once decoded (``_route_problem``).
    """
    if not url_path.startswith("/api/uploads/") or _route_problem(
        url_path[len("/api"):].split("?", 1)[0]
    ):
        raise ToolError(
            f"'{url_path[:200]}' is not a file stored by the app (expected a path under /api/uploads/)."
        )
    relative = url_path[len("/api"):]
    try:
        response = await _send("GET", relative, headers={"Accept": "*/*"})
    except _DROPPED as exc:
        tries = 1 + len(RETRY_PAUSES)
        raise BackendError(
            _read_failed(relative, f"the connection was closed, after {tries} attempts"), 599
        ) from exc
    except httpx.HTTPError as exc:
        raise ToolError(
            f"The WhatsApp app could not be reached ({type(exc).__name__}) while downloading "
            f"{url_path}. It may be starting or briefly unavailable; try the same call again shortly."
        ) from exc
    if response.status_code == 404:
        raise BackendError(
            f"The file behind {url_path} is no longer stored by the app (backend HTTP 404).", 404
        )
    if response.status_code >= 500:
        raise BackendError(
            _read_failed(relative, _attempts(response.status_code)), response.status_code
        )
    if response.status_code >= 400:
        raise BackendError(
            f"Downloading {url_path} failed (backend HTTP {response.status_code}).",
            response.status_code,
        )
    data = response.content
    if len(data) > MAX_DOWNLOAD_BYTES:
        raise ToolError(
            f"The file behind {url_path} is {len(data)} bytes, larger than this server reads "
            f"in one call ({MAX_DOWNLOAD_BYTES})."
        )
    content_type = (response.headers.get("content-type") or "").split(";")[0].strip() or None
    return data, content_type
