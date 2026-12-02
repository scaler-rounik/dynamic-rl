"""Thin async HTTP client for the app's own backend.

Every tool, reads included, goes through the same public ``/api`` routes the web UI calls,
so the rows, derived fields and cascades are exactly what the backend's own service layer
produces. No credential header is ever sent, and the paths the backend protects are
refused here before a request is made.

The backend is a small single-process app: many requests at once exhaust it and it answers
HTTP 500 to reads that each work alone. So this client, the one place every request passes:

* lets at most ``MAX_IN_FLIGHT`` requests be on the wire per server process; the others wait
  their turn, in order, and waiting is not an error;
* retries a GET that fails with HTTP 500 / 502 / 503 / 504 or with a connection error, after
  each of ``RETRY_DELAYS``. POST, PUT, PATCH and DELETE are sent once and never repeated here;
* reports a read that still fails as a read the backend did not answer, in its own words;
* never puts the backend's address or the name of the setting that holds it in an error: a
  caller cannot reach the one and cannot change the other. Errors say "the Excel backend".
  A request that got no answer in time is reported as a busy backend, not as a wrong setting;
* refuses any path that is not a plain feature route (``config.route_problem``: a '.', '..' or
  empty segment, or '/', '\\', '?', '#', '%' or a control character inside one, escapes decoded
  as nginx decodes them), and the harness and hub routes, both on the path a tool wrote and,
  through an httpx request hook, on the URL really sent (redirects included). Tools put every
  id through ``path_id`` and every free-text value through ``path_text`` before that.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from typing import Any
from urllib.parse import quote

import httpx

from excel_mcp import config
from excel_mcp.errors import BackendError, ExcelToolError

# Requests on the wire at one time, per server process.
MAX_IN_FLIGHT: int = 6
# A GET answered with one of these is asked again; any other status is final.
RETRY_STATUSES: frozenset[int] = frozenset({500, 502, 503, 504})
# Seconds waited before the 2nd, 3rd and 4th attempt of a GET.
RETRY_DELAYS: tuple[float, ...] = (0.3, 1.0, 2.5)
# "The connection failed": nothing came back. A request that timed out waiting for the answer
# (httpx.ReadTimeout, after ``request_timeout()`` seconds) is not asked again.
RETRY_ERRORS: tuple[type[httpx.HTTPError], ...] = (
    httpx.NetworkError, httpx.RemoteProtocolError, httpx.ConnectTimeout, httpx.PoolTimeout,
)

# The change requests ("POST /api/...") the tool call in progress has sent so far. A read that
# fails after one of them must not be reported as safe to repeat.
_sent_changes: ContextVar[list[str] | None] = ContextVar("excel_mcp_sent_changes", default=None)


def _is_protected(path: str) -> bool:
    return any(path == p or path.startswith((f"{p}/", f"{p}?")) for p in config.PROTECTED_API_PATHS)


# What every id the app hands out is made of: workbook UUIDs, hex / UUID sheet ids.
_ID = re.compile(r"[A-Za-z0-9._-]{1,200}")
# Characters a free-text path value keeps as written: the ones httpx itself leaves unescaped in a
# path, less '/', '%' and '\\' (refused before). The request for such a value is unchanged.
_TEXT_SAFE: str = "!$&'()*+,;=:@[]^|"
_TEXT_REFUSED = re.compile(r"[/\\%?#\x00-\x1f\x7f]")
_REFUSED_ROUTE: str = (
    "Refused before calling the Excel backend: {problem}. A value that goes into a request path "
    "holds no '/', '\\', '?', '#', '%' or control character and is not '.' or '..'; take ids from tool results."
)


def _shown(value: str) -> str:
    return repr(value) if len(value) <= 60 else repr(value[:57]) + "..."


def path_id(value: Any, arg: str, kind: str, finder: str) -> str:
    """``value`` as one segment of a request path; every id a tool puts into a path goes through here.

    An id the app hands out holds only letters, digits, '-', '_' and '.'. Anything else - a '/',
    '\\', '?', '#', '%', a space, a control character, or dots alone - cannot be one, and in a path
    it could take the request off its route ('../state' after "/sheets/" names /api/state). It is
    refused before any request, the way an unknown id is: "sheet_id: no sheet with id ...".
    """
    text: str = str(value)
    if _ID.fullmatch(text) and text.strip("."):
        return text
    raise ExcelToolError(
        f"{arg}: no {kind} with id {_shown(text)}; ids hold only letters, digits, '-', '_' and '.'. "
        f"Use {finder} to find {kind} ids."
    )


def sheet_ref(sheet_id: Any) -> str:
    """A sheet id for a request path (``path_id``)."""
    return path_id(sheet_id, "sheet_id", "sheet", "list_sheets")


def workbook_ref(workbook_id: Any) -> str:
    """A workbook id for a request path (``path_id``)."""
    return path_id(workbook_id, "workbook_id", "workbook", "list_workbooks")


def path_text(value: Any, arg: str) -> str:
    """A free-text value (an email address) as one path segment, escaped.

    Refused when empty, dots alone, or holding '/', '\\', '%', '?', '#' or a control character,
    any of which could move the request to another route once decoded; otherwise escaped the way
    httpx escapes a path, so the request for a legitimate value is the one it always was.
    """
    text: str = str(value)
    if not text.strip(".") or _TEXT_REFUSED.search(text):
        raise ExcelToolError(f"{arg}: {_shown(text)} cannot be looked up: it is empty or holds '/', '\\', '%', '?', "
                             "'#' or a control character.")
    return quote(text, safe=_TEXT_SAFE)


def _sent_url_check(base_url: str) -> Callable[[httpx.Request], Awaitable[None]]:
    """The last look at every request on its way out, redirects httpx follows included.

    ``request`` has refused a written path that is not a plain feature route; this looks at the
    URL httpx is really about to send: same scheme, host and port as the backend, under its
    ``/api``, and a plain feature route once its escapes are decoded (``config.route_problem``).
    """
    base: httpx.URL = httpx.URL(base_url)
    prefix: str = base.raw_path.decode("ascii").rstrip("/")

    async def check(request: httpx.Request) -> None:
        url: httpx.URL = request.url
        path: str = url.raw_path.decode("ascii", "replace").split("?", 1)[0]
        problem: str | None
        if (url.scheme, url.host, url.port) != (base.scheme, base.host, base.port) or not path.startswith(f"{prefix}/"):
            problem = "it is outside the app's /api routes"
        else:
            problem = config.route_problem(path[len(prefix):])
        if problem is not None:
            raise ExcelToolError(_REFUSED_ROUTE.format(problem=problem))

    return check


def _attempts(count: int) -> str:
    return "1 attempt" if count == 1 else f"{count} attempts"


def _after_read_failure() -> str:
    """What the caller can do about a read that failed for good."""
    sent: list[str] | None = _sent_changes.get()
    if not sent:
        return "The same call can be tried again."
    return (
        f"This call had already sent a change to the backend before that read ({sent[-1]}), so do not "
        "repeat it as it is: read the workbook first and see what is there."
    )


class BackendClient:
    """Lazy singleton around ``httpx.AsyncClient`` bound to ``RL_BACKEND_URL``."""

    def __init__(
        self,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._client: httpx.AsyncClient | None = None
        self._slots: asyncio.Semaphore | None = None
        self._transport: httpx.AsyncBaseTransport | None = transport
        self._sleep: Callable[[float], Awaitable[None]] = sleep

    def _get(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            base_url: str = f"{config.backend_url()}/api"
            self._client = httpx.AsyncClient(
                base_url=base_url,
                timeout=config.request_timeout(),
                transport=self._transport,
                event_hooks={"request": [_sent_url_check(base_url)]},
            )
        return self._client

    def _slot(self) -> asyncio.Semaphore:
        # Made on first use, inside the running event loop; waiters are served first come, first served.
        if self._slots is None:
            self._slots = asyncio.Semaphore(MAX_IN_FLIGHT)
        return self._slots

    def begin_tool_call(self) -> None:
        """Start the record of change requests for the tool call running in this context."""
        _sent_changes.set([])

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: Any = None,
    ) -> Any:
        """Call ``/api{path}`` and return the decoded JSON body (``None`` for 204)."""
        if _is_protected(path):
            raise ExcelToolError(
                f"/api{path} is a protected backend endpoint; this server holds no credential "
                "and never calls it."
            )
        problem: str | None = config.route_problem(path)
        if problem is not None:
            # Tools refuse such an id themselves (path_id / path_text) with a clearer message; this
            # is the backstop for a path built without that check. The path is not repeated.
            raise ExcelToolError(_REFUSED_ROUTE.format(problem=problem))
        clean_params: dict[str, Any] | None = None
        if params:
            clean_params = {k: v for k, v in params.items() if v is not None}
        method = method.upper()
        is_read: bool = method == "GET"
        delays: tuple[float, ...] = RETRY_DELAYS if is_read else ()
        if not is_read:
            sent: list[str] | None = _sent_changes.get()
            if sent is not None:
                sent.append(f"{method} /api{path}")
        attempt: int = 0
        while True:
            attempt += 1
            response: httpx.Response | None = None
            failure: httpx.HTTPError | None = None
            async with self._slot():
                try:
                    response = await self._get().request(method, path, params=clean_params, json=json)
                except httpx.HTTPError as exc:
                    failure = exc
            again: bool = (
                isinstance(failure, RETRY_ERRORS) if response is None else response.status_code in RETRY_STATUSES
            )
            if not again or attempt > len(delays):
                break
            # The slot is free while this request waits for its next attempt.
            await self._sleep(delays[attempt - 1])
        if response is None:
            # The backend's address is the server operator's business, never part of a tool error.
            timed_out: bool = isinstance(failure, httpx.TimeoutException) and not isinstance(failure, RETRY_ERRORS)
            if is_read and timed_out:
                raise ExcelToolError(
                    f"The Excel backend did not answer this read in time: GET /api{path} got no answer within "
                    f"{config.request_timeout():g} seconds ({type(failure).__name__}). It answers a few "
                    "requests at a time and was busy - nothing is wrong with the call itself. Send fewer calls "
                    f"at once, or read a smaller range. {_after_read_failure()}"
                ) from failure
            if is_read:
                raise ExcelToolError(
                    f"Could not reach the Excel backend for this read: GET /api{path} failed with "
                    f"{type(failure).__name__} ({_attempts(attempt)}). It is not answering; that is not "
                    f"something a different argument fixes. {_after_read_failure()}"
                ) from failure
            if timed_out:
                raise ExcelToolError(
                    f"The Excel backend did not confirm this change in time: {method} /api{path} got no answer within "
                    f"{config.request_timeout():g} seconds ({type(failure).__name__}). It may or may not have been "
                    "applied: read the workbook to see what is there before sending it again."
                ) from failure
            raise ExcelToolError(
                f"Could not reach the Excel backend: {method} /api{path} failed with {type(failure).__name__}. "
                "It is not answering; read the workbook to see whether the change was applied before "
                "sending it again."
            ) from failure
        if response.status_code >= 400:
            detail: Any
            try:
                body = response.json()
                detail = body.get("detail", body) if isinstance(body, dict) else body
            except ValueError:
                detail = response.text[:500]
            if is_read and response.status_code >= 500:
                # Its own words: the body of a failed read says nothing a caller can act on.
                raise BackendError(response.status_code, detail, method, f"/api{path}", message=(
                    f"The Excel backend failed to answer this read: GET /api{path} returned HTTP "
                    f"{response.status_code} ({_attempts(attempt)}). {_after_read_failure()}"
                ))
            raise BackendError(response.status_code, detail, method, f"/api{path}")
        if response.status_code == 204 or not response.content:
            return None
        try:
            return response.json()
        except ValueError:
            return response.text

    async def get(self, path: str, **params: Any) -> Any:
        return await self.request("GET", path, params=params or None)

    async def post(self, path: str, json: Any = None, **params: Any) -> Any:
        return await self.request("POST", path, params=params or None, json=json)

    async def patch(self, path: str, json: Any = None) -> Any:
        return await self.request("PATCH", path, json=json)

    async def put(self, path: str, json: Any = None) -> Any:
        return await self.request("PUT", path, json=json)

    async def delete(self, path: str, **params: Any) -> Any:
        return await self.request("DELETE", path, params=params or None)


backend: BackendClient = BackendClient()
