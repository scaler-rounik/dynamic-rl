"""HTTP client for the Zoom backend, used by every tool of the superset endpoint.

Reads and writes go through the same FastAPI routes the web UI calls, so the rows, derived
fields, cascades and validation errors are the backend's own. Failures are turned into
``ToolError`` with the backend's message, so an agent sees *why* a call was rejected.

No credential is ever sent, and the harness routes (``config.PROTECTED_PATHS``) are refused
before a request is made. So is any path that is not a plain feature route: ``_send`` checks
the path a tool wrote (``config.route_problem``: no '.' / '..' or empty segment, no '%', '\\',
'?', '#', space or control character) and then the URL httpx built from it
(``config.sent_route_problem``: segments percent-decoded until stable, dot segments resolved),
and an httpx request hook checks every request on its way out, a followed redirect included
(``_outgoing_check``). A refusal is a ``RouteRefused`` error and nothing reaches the backend.

Every request leaves through ``_send``, which protects the backend from a burst of calls (a
model can fire dozens of reads at once, and the backend answers HTTP 500 when its connection
pool runs out):

* **At most ``MAX_IN_FLIGHT`` requests are with the backend at one time**, per server process.
  The others wait for a free slot. Waiting is never an error and does not count against the
  request's timeout.
* **A ``GET`` that fails is sent again**, up to ``len(RETRY_DELAYS)`` times, after 0.3 s, 1 s
  and 2.5 s: when the answer is HTTP 500, 502, 503 or 504, or when the connection could not be
  made or broke. ``POST``, ``PUT``, ``PATCH`` and ``DELETE`` are sent exactly once, whatever
  happens: a write is never repeated on the caller's behalf.
* **A read that still fails is reported as a failed read**: the backend did not answer it and
  the same call can be tried again. The backend's own text for a 5xx is left out — it describes
  the backend's internals, not anything the caller can act on. When the same tool call had
  already sent a write before that read, the error names it and says to check the state first,
  because repeating the call would repeat the write.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from contextvars import ContextVar
from typing import Any

import httpx
from mcp.server.fastmcp.exceptions import ToolError

from zoom_mcp import config

_TIMEOUT = httpx.Timeout(30.0, connect=5.0)
_lock = threading.Lock()
_client: httpx.Client | None = None
_log = logging.getLogger(__name__)

# How many requests may be with the backend at once, for the whole server process.
MAX_IN_FLIGHT = 6
# A failed GET is sent again after each of these pauses (seconds); nothing else is ever re-sent.
RETRY_DELAYS: tuple[float, ...] = (0.3, 1.0, 2.5)
RETRY_STATUSES: frozenset[int] = frozenset({500, 502, 503, 504})
# The connection could not be made, or broke before an answer came. A read timeout is not in
# the list: the backend took the request and did not answer in time, and sending it three more
# times would hold a slot for minutes.
_CONNECTION_FAILURES: tuple[type[httpx.HTTPError], ...] = (
    httpx.ConnectError,
    httpx.ConnectTimeout,
    httpx.ReadError,
    httpx.WriteError,
    httpx.RemoteProtocolError,
)
# Routes the app serves with POST although they only read. Being POSTs they are sent once like
# any other; when they fail they are reported as the failed reads they are.
_READ_ONLY_POSTS: frozenset[str] = frozenset({"/api/rest/user/survey/new_list_survey"})

_slots = threading.BoundedSemaphore(MAX_IN_FLIGHT)
# The writes one tool call has sent so far. Every tool makes its backend calls inside one
# ``asyncio.to_thread`` call (``superset_tools._common.run``), which runs them in a copy of the
# caller's context — so what is noted here lasts for that tool call and no longer.
_sent_writes: ContextVar[list[str] | None] = ContextVar("zoom_mcp_sent_writes", default=None)


def _new_client(base_url: str, **extra: Any) -> httpx.Client:
    """The backend client: every request it sends passes ``_outgoing_check`` first."""
    made = httpx.Client(base_url=base_url, timeout=_TIMEOUT, **extra)
    made.event_hooks = {"request": [_outgoing_check(made.base_url.raw_path)], "response": []}
    return made


def _get_client() -> httpx.Client:
    global _client
    with _lock:
        if _client is None:
            _client = _new_client(config.backend_url())
        return _client


def _detail_text(payload: Any) -> str:
    """Flatten a FastAPI error body into one readable sentence."""
    if isinstance(payload, dict):
        detail = payload.get("detail", payload.get("errorMessage"))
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


class RouteRefused(BackendError, RuntimeError):
    """A request this server will not send: a harness or hub route, or a path that could become
    one. Raised before anything reaches the backend. The path is not repeated in the message."""

    def __init__(self, problem: str) -> None:
        super().__init__(f"Refusing to call this route: {problem}. This server only calls the app's feature routes.")


def _refuse_protected(path: str) -> None:
    """The path as the tool wrote it, before httpx resolves anything."""
    problem = config.route_problem(path)
    if problem is not None:
        raise RouteRefused(problem)


def _refuse_sent(raw_path: bytes, base_path: bytes) -> None:
    """The path as it is really sent (httpx has resolved dot segments, escapes are kept)."""
    problem = config.sent_route_problem(raw_path, base_path)
    if problem is not None:
        raise RouteRefused(problem)


def _outgoing_check(base_path: bytes) -> Callable[[httpx.Request], None]:
    """httpx request hook: the last look at every request leaving, a followed redirect included."""

    def check(request: httpx.Request) -> None:
        _refuse_sent(request.url.raw_path, base_path)

    return check


def _pause(seconds: float) -> None:
    time.sleep(seconds)


def _failed_read(request_line: str, what: str, hint: str, status: int = 0) -> BackendError:
    """The error for a read the backend did not answer: what happened, and what to do next."""
    sent = _sent_writes.get() or []
    if sent:
        advice = (
            f"Before this read, the same tool call had already sent {'; '.join(sent[-3:])}. "
            "Do not simply repeat the call, which would send that again: read the current "
            "state first to see what it did."
        )
    else:
        advice = "The same call can be tried again."
    return BackendError(f"The Zoom backend failed to answer this read: {request_line} {what}. {hint} {advice}", status)


def _send(method: str, path: str, **kwargs: Any) -> httpx.Response:
    """Send one request to the backend and return its answer.

    The request waits for one of the ``MAX_IN_FLIGHT`` slots; the slot is given back before any
    pause. Only a ``GET`` is ever sent a second time. A read that to the end gets no answer, or
    a 5xx, raises the failed-read error; every other answer is returned for the caller to
    judge, as before.
    """
    _refuse_protected(path)
    backend = _get_client()
    built = backend.build_request(method.upper(), path, params=kwargs.get("params"))
    _refuse_sent(built.url.raw_path, backend.base_url.raw_path)  # the URL httpx made of it
    verb = method.upper()
    bare = path.split("?", 1)[0]
    request_line = f"{verb} {bare}"
    is_read = verb == "GET" or (verb == "POST" and bare in _READ_ONLY_POSTS)
    pauses = RETRY_DELAYS if verb == "GET" else ()

    sent: list[str] | None = None
    if not is_read:
        sent = _sent_writes.get()
        if sent is None:
            sent = []
            _sent_writes.set(sent)
        sent.append(f"{request_line} (not answered)")
    mine = len(sent) - 1 if sent is not None else -1

    attempt = 0
    while True:
        attempt += 1
        response: httpx.Response | None = None
        failure: httpx.HTTPError | None = None
        with _slots:
            try:
                response = _get_client().request(verb, path, **kwargs)
            except httpx.HTTPError as exc:
                failure = exc

        if response is not None:
            outcome = f"answered HTTP {response.status_code}"
            again = response.status_code in RETRY_STATUSES
            if sent is not None:
                sent[mine] = f"{request_line} ({outcome})"
        else:
            outcome = f"got no answer ({type(failure).__name__})"
            again = isinstance(failure, _CONNECTION_FAILURES)
        if again and attempt <= len(pauses):
            delay = pauses[attempt - 1]
            _log.warning("%s %s (attempt %d of %d); sending it again in %.1f s", request_line, outcome, attempt, len(pauses) + 1, delay)
            _pause(delay)
            continue

        if attempt > 1:
            outcome += f" on each of {attempt} attempts"
        if response is None:
            # Neither message names the backend's address or the setting that holds it: the
            # caller cannot act on either, and the address is not theirs to know.
            if is_read:
                raise _failed_read(
                    request_line, outcome,
                    "The Zoom app did not answer; check_backend_status shows whether it can be reached.",
                ) from failure
            raise BackendError(
                f"Could not reach the Zoom app to send {request_line} ({type(failure).__name__}); "
                "the request was not delivered. check_backend_status shows whether the app can be reached."
            ) from failure
        if is_read and response.status_code >= 500:
            raise _failed_read(
                request_line, outcome,
                "The failure is on the backend's side and is often temporary, for example when many calls arrive at once.",
                response.status_code,
            )
        return response


def _raise_for(response: httpx.Response, method: str, path: str, payload: Any, not_found: str | None) -> None:
    detail = _detail_text(payload)
    status = response.status_code
    if status == 404 and not_found:
        raise BackendError(not_found, status)
    if status >= 500:
        raise BackendError(
            f"The backend failed while handling {method} {path} (HTTP {status})"
            + (f": {detail}" if detail else "."),
            status,
        )
    raise BackendError(detail or f"{method} {path} was rejected (HTTP {status}).", status)


def request(
    method: str,
    path: str,
    *,
    json_body: Any = None,
    params: dict[str, Any] | None = None,
    not_found: str | None = None,
) -> Any:
    """Call ``<backend><path>`` and return the decoded JSON body (``None`` for 204).

    ``not_found`` replaces the message for a 404 so the tool can say which argument was wrong.
    """
    kwargs: dict[str, Any] = {}
    if params:
        kwargs["params"] = {k: v for k, v in params.items() if v is not None}
    if json_body is not None:
        kwargs["json"] = json_body
    response = _send(method, path, **kwargs)

    if response.status_code == 204 or not response.content:
        payload: Any = None
    else:
        try:
            payload = response.json()
        except ValueError:
            payload = response.text

    if response.status_code >= 400:
        _raise_for(response, method, path, payload, not_found)

    # Survey endpoints answer 200 with a Zoom-style envelope carrying their own status flag.
    if isinstance(payload, dict) and payload.get("status") is False and "errorCode" in payload:
        message = payload.get("errorMessage") or f"errorCode {payload.get('errorCode')}"
        raise BackendError(f"{message} ({method} {path})", 200)
    return payload


def get(path: str, **kwargs: Any) -> Any:
    return request("GET", path, **kwargs)


def post(path: str, json_body: Any = None, **kwargs: Any) -> Any:
    return request("POST", path, json_body=json_body, **kwargs)


def patch(path: str, json_body: Any = None, **kwargs: Any) -> Any:
    return request("PATCH", path, json_body=json_body, **kwargs)


def put(path: str, json_body: Any = None, **kwargs: Any) -> Any:
    return request("PUT", path, json_body=json_body, **kwargs)


def delete(path: str, json_body: Any = None, **kwargs: Any) -> Any:
    return request("DELETE", path, json_body=json_body, **kwargs)


def get_file(
    path: str,
    *,
    byte_range: tuple[int, int] | None = None,
    not_found: str | None = None,
) -> tuple[bytes, dict[str, str]]:
    """Fetch a file route (a transcript's ``.vtt``, a recording's ``.mp4``).

    ``byte_range`` is an inclusive ``(first, last)`` pair sent as an HTTP ``Range`` header.
    Returns the body bytes and the response headers (lower-cased names).
    """
    headers = {"Range": f"bytes={byte_range[0]}-{byte_range[1]}"} if byte_range else {}
    response = _send("GET", path, headers=headers)
    if response.status_code >= 400:
        try:
            payload: Any = response.json()
        except ValueError:
            payload = response.text
        _raise_for(response, "GET", path, payload, not_found)
    return response.content, {k.lower(): v for k, v in response.headers.items()}
