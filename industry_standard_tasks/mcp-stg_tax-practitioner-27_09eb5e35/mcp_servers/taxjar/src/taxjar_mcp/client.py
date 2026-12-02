"""HTTP client for the TaxJar backend — the only way this server touches the app.

Every tool, reads included, goes through the same FastAPI route the web UI calls, so the rows,
derived fields, cascades and validation errors are the backend's own. Failures become
``ToolError`` carrying the backend's message, so an agent sees *why* a call was rejected.

No request carries a credential, and the backend's administration and harness paths (full state
export / import, schema, grading, raw SQL, change log, seed files, API docs, and the suite hub's
webhook) are refused here before anything is sent: no tool may read or replace the
application's state wholesale. That holds whether or not the backend itself guards them (an
image can run with its harness authentication switched off).

The client also protects the backend from this server, in one place (``_send``): at most
``MAX_IN_FLIGHT`` requests are on the wire at a time and the rest wait their turn, and a read
(GET) that meets a failing or unreachable backend is tried again after a short pause. A request
that writes is sent once and never repeated here.
"""

from __future__ import annotations

import threading
import time
from typing import Any
from urllib.parse import unquote

import httpx
from mcp.server.fastmcp.exceptions import ToolError

from taxjar_mcp import config

_TIMEOUT = httpx.Timeout(60.0, connect=5.0)

# The backend's privileged surface: what its Basic-auth middleware guards, or guarded in an
# earlier version of the app (state, schema and docs are unguarded in some images), plus the
# suite hub's event intake (POST /api/webhook), which no screen calls. Tools never need any of
# it; the check below makes that a property of the client rather than a convention.
PROTECTED_PATHS = (
    "/api/state",
    "/api/v2/state",
    "/api/schema",
    "/api/grade",
    "/api/sql",
    "/api/dbchangelog",
    "/api/seed",
    "/api/docs",
    "/api/redoc",
    "/api/openapi.json",
    "/api/webhook",
)
# A model can fire dozens of read calls at once, and a backend under that load answers some of
# them with HTTP 500 although each works alone. So: at most this many backend requests are in
# flight per server process, whatever the number of tool calls being served. The others wait
# for a free slot; waiting is not an error and has no time limit of its own.
MAX_IN_FLIGHT = 6
# A GET answered with one of these statuses, or failing with a connection error, is tried
# again after each of these pauses (so at most 1 + len(RETRY_PAUSES) attempts). POST, PUT,
# PATCH and DELETE are never repeated automatically: the first attempt may have been applied.
RETRY_STATUSES = frozenset({500, 502, 503, 504})
RETRY_PAUSES = (0.3, 1.0, 2.5)
# "Connection error": the request did not get an answer because the connection could not be
# made or broke. A read or write timeout is not retried: the backend is still working on the
# request, and another one would add to the load that made it slow.
_CONNECTION_ERRORS = (
    httpx.NetworkError,
    httpx.ConnectTimeout,
    httpx.PoolTimeout,
    httpx.RemoteProtocolError,
)
_in_flight = threading.BoundedSemaphore(MAX_IN_FLIGHT)

_lock = threading.Lock()
_client: httpx.Client | None = None
_client_base: str | None = None


def route_problem(path: str) -> str | None:
    """Why no request may be sent to ``path``, or None when it is a plain feature route.

    ``path`` is the part after the backend's base URL, as it goes on the wire (percent escapes
    kept, no query). nginx in front of the backend percent-decodes a path, '%2f' included, and
    resolves '.' and '..' before routing: '/api/transactions/..%2fstate' reaches /api/state. So
    every segment is judged decoded (repeatedly, for double escapes): one that is empty, made of
    dots only, or holds '/', '\\', '?', '#' or a control character would put the request on
    another route than the one written and is refused, and so is a path that is not under /api/
    or, decoded, names one of ``PROTECTED_PATHS``.
    """
    if not path.startswith("/api/"):
        return "it is not one of the app's /api routes"
    segments = path[1:].split("/")
    decoded_segments: list[str] = []
    for segment in segments:
        decoded = segment
        for _ in range(4):
            again = unquote(decoded)
            if again == decoded:
                break
            decoded = again
        if not decoded.strip("."):
            return "it has an empty, '.' or '..' path segment"
        if any(ch in decoded for ch in "/\\?#") or any(ord(ch) < 32 or ord(ch) == 127 for ch in decoded):
            return "a path segment holds '/', '\\', '?', '#' or a control character once decoded"
        decoded_segments.append(decoded)
    lowered = "/" + "/".join(decoded_segments).lower()
    if any(lowered == prefix or lowered.startswith(prefix + "/") for prefix in PROTECTED_PATHS):
        return "it is one of the app's protected administration endpoints, which this server never uses"
    return None


def _check_outgoing(base_path: str):
    """httpx request hook: the last look at the path really sent, after httpx built the URL.

    ``request`` already refused an unsafe template; this judges the URL httpx resolved from it
    (dot segments merged, escapes as they go on the wire), so nothing built past that check can
    reach a protected route either.
    """

    def check(request: httpx.Request) -> None:
        sent = request.url.raw_path.decode("ascii", "replace").split("?", 1)[0]
        route = sent[len(base_path):] if sent.startswith(base_path + "/") else ""
        problem = route_problem(route) if route else "it is outside the app's routes"
        if problem is not None:
            raise BackendError(f"Refusing to call this backend route: {problem}. Nothing was sent.")

    return check


def _get_client() -> httpx.Client:
    """One pooled client per backend URL (re-created if RL_BACKEND_URL changes)."""
    global _client, _client_base
    base = config.backend_url()
    with _lock:
        if _client is None or _client_base != base:
            if _client is not None:
                _client.close()
            _client = httpx.Client(
                base_url=base,
                timeout=_TIMEOUT,
                event_hooks={"request": [_check_outgoing(httpx.URL(base).path.rstrip("/"))]},
            )
            _client_base = base
        return _client


def _pause(seconds: float) -> None:
    """Wait before the next attempt of a read."""
    time.sleep(seconds)


def _send(method: str, path: str, kwargs: dict[str, Any]) -> tuple[httpx.Response, int]:
    """Send one request to the backend; return its response and the number of attempts made.

    Every request of this server goes through here, so the two protections hold for every
    tool: a slot is held while a request is on the wire (never while pausing), and only a GET
    is tried again. A connection error that outlasts the attempts is raised to the caller.
    """
    pauses = RETRY_PAUSES if method.upper() == "GET" else ()
    attempts = 0
    while True:
        attempts += 1
        again = attempts <= len(pauses)
        try:
            with _in_flight:
                response = _get_client().request(method, path, **kwargs)
        except _CONNECTION_ERRORS:
            if not again:
                raise
        else:
            if response.status_code not in RETRY_STATUSES or not again:
                return response, attempts
        _pause(pauses[attempts - 1])


def detail_text(payload: Any) -> str:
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

    def __init__(self, message: str, status: int = 0, detail: str = "") -> None:
        super().__init__(message)
        self.status = status
        self.detail = detail


def request(
    method: str,
    path: str,
    *,
    json_body: Any = None,
    params: dict[str, Any] | None = None,
    not_found: str | None = None,
    raw: bool = False,
) -> Any:
    """Call ``path`` on the backend and return the decoded JSON body (``None`` for 204).

    No message raised here names the backend's address or the variable that configures it:
    a caller of a tool can act on neither, so the texts say "the TaxJar backend".

    ``not_found`` replaces the message for a 404 so the tool can say which argument was wrong.
    ``raw`` returns the response text instead of decoding JSON (CSV downloads).
    """
    # Every tool addresses one fixed route. A path that would be rewritten on the way (dot
    # segments, an embedded query or fragment, an empty segment) could reach a different
    # route than the tool intends, so it is refused here whatever the caller passed in.
    segments = path.split("/")
    if (
        not path.startswith("/api/")
        or any(mark in path for mark in ("?", "#", "\\"))
        or any(segment in ("", ".", "..") for segment in segments[1:])
    ):
        raise BackendError(f"Refusing to call the backend with the unsafe path '{path}'.")
    lowered = path.lower()
    if any(lowered == prefix or lowered.startswith(prefix + "/") for prefix in PROTECTED_PATHS):
        raise BackendError(
            f"Refusing to call '{path}': it is one of the app's protected administration "
            "endpoints, which this server never uses."
        )
    # The same path as nginx in front of the backend will read it (escapes decoded, so
    # '..%2fstate' counts as '../state'); the request hook judges the URL httpx really sends.
    problem = route_problem(path)
    if problem is not None:
        raise BackendError(f"Refusing to call the backend with the unsafe path '{path}': {problem}.")

    kwargs: dict[str, Any] = {}
    if params:
        kwargs["params"] = {k: v for k, v in params.items() if v is not None}
    if json_body is not None:
        kwargs["json"] = json_body
    is_read = method.upper() == "GET"
    try:
        response, attempts = _send(method, path, kwargs)
    except httpx.HTTPError as exc:
        if is_read and isinstance(exc, _CONNECTION_ERRORS):
            raise BackendError(
                f"The TaxJar backend could not be reached for this read ({method} {path}, "
                f"{type(exc).__name__}) in {1 + len(RETRY_PAUSES)} attempts. The same call can "
                "be tried again; if it keeps failing, the TaxJar backend is not running or "
                "this server is not connected to it."
            ) from exc
        if is_read:
            raise BackendError(
                f"The TaxJar backend did not answer this read ({method} {path}, "
                f"{type(exc).__name__}). The same call can be tried again."
            ) from exc
        raise BackendError(
            f"Could not reach the TaxJar backend ({method} {path}, {type(exc).__name__}). "
            "A request that writes is sent once and never repeated automatically, and it "
            "may or may not have been applied: read the record again before retrying. If "
            "every call fails this way, the TaxJar backend is not running or this server is "
            "not connected to it."
        ) from exc

    if 300 <= response.status_code < 400:
        # Redirects are never followed: the route a tool names is the route it gets.
        raise BackendError(
            f"The backend answered {method} {path} with an unexpected redirect "
            f"(HTTP {response.status_code}); nothing was done.",
            response.status_code,
        )

    payload: Any
    if response.status_code == 204 or not response.content:
        payload = None
    elif raw and response.status_code < 400:
        payload = response.text
    else:
        try:
            payload = response.json()
        except ValueError:
            if response.status_code < 400:
                raise BackendError(
                    f"The backend answered {method} {path} with something that is not JSON "
                    f"(HTTP {response.status_code}); the result cannot be used.",
                    response.status_code,
                ) from None
            payload = response.text

    if response.status_code >= 400:
        detail = detail_text(payload)
        status = response.status_code
        if status == 404 and not_found:
            raise BackendError(not_found, status, detail)
        # The backend's auth middleware answers 401 (and, in earlier versions, 403) with
        # one of these texts. No feature route asks for it.
        if status in (401, 403) and detail in (
            "Authentication required",
            "Invalid credentials",
            "Invalid authorization header",
        ):
            raise BackendError(
                f"The backend refused {method} {path}: it asked for administrator "
                "authentication, which this server does not have or use. Nothing was done.",
                status,
                detail,
            )
        if status >= 500 and is_read:
            # A read changes nothing, so there is nothing to say about what was or was not
            # stored, and the backend's own text for a failure under load (a traceback line,
            # a pool or storage message) describes its internals, not the request. Say what
            # the caller can act on; the text stays available to code as ``detail``.
            raise BackendError(
                f"The TaxJar backend failed to answer this read ({method} {path}, HTTP "
                f"{status}) in {attempts} attempt{'s' if attempts != 1 else ''}. That is a "
                "failure on the backend's side, not a problem with the arguments: the same "
                "call can be tried again.",
                status,
                detail,
            )
        if status >= 500:
            raise BackendError(
                f"The backend failed while handling {method} {path} (HTTP {status})"
                + (f": {detail}" if detail else "."),
                status,
                detail,
            )
        raise BackendError(
            detail or f"{method} {path} was rejected (HTTP {status}).", status, detail
        )
    return payload


def get(path: str, **kwargs: Any) -> Any:
    return request("GET", path, **kwargs)


def post(path: str, json_body: Any = None, **kwargs: Any) -> Any:
    return request("POST", path, json_body=json_body, **kwargs)


def patch(path: str, json_body: Any = None, **kwargs: Any) -> Any:
    return request("PATCH", path, json_body=json_body, **kwargs)


def delete(path: str, **kwargs: Any) -> Any:
    return request("DELETE", path, **kwargs)
