"""HTTP client for the app's backend.

Everything a tool reads or writes goes through the same ``/api`` route the UI
calls, so the rows, derived fields, cascades and validation errors are the
backend's own. Failures are turned into :class:`BackendError` carrying the
backend's message.

No credential is sent: the feature routes are public. The harness routes
(``/api/state``, ``/api/sql``, ...) and the hub's ``/api/webhook`` are refused here before
any request is made, whether or not the backend asks for a key on them, so no tool can
reach them even by mistake. So is any path that is not a plain feature route
(``config.route_problem``: a '.' or '..' segment, an empty one, '%', '\\', '?', '#', a space or
a control character), since such a path, once resolved by httpx, a proxy or the backend, could
name another route than the one written; tools check every id they put into a path before
that (``tools._common.path_id``). Every request httpx is about to send, a redirect it follows
included, is looked at once more as it leaves (``_hop_check``).

Every request leaves through ``BackendClient._send``, which also protects the backend
from a burst of calls. The backend is one small process: when dozens of requests reach
it at the same moment its database connection pool runs out and it answers HTTP 500 to
reads that each work alone. So, in that one place:

* **At most ``MAX_IN_FLIGHT`` requests are with the backend at one time**, for the whole
  server process, whichever tool calls they belong to. The others wait their turn, first
  come first served. Waiting is not an error and is not part of the HTTP timeout, which
  starts when the request is sent.
* **A ``GET`` that fails is sent again**, after each of ``RETRY_DELAYS``, when it is
  answered HTTP 500 / 502 / 503 / 504 or the connection fails. Its slot is free during
  the pauses. ``POST``, ``PUT``, ``PATCH`` and ``DELETE`` are sent exactly once.
* **A read that still fails with a 5xx is reported as a read the backend did not
  answer**, in this module's own words: the body of such an answer describes the
  backend's internals, not anything a caller can act on. The caller is told that the
  same call can be tried again - unless the same tool call had already sent a change
  before that read, in which case it is told to read the current state first.
* **A request that gets no answer at all** (no connection, or none within the timeout) is
  reported the same way: a read can be tried again, a change may or may not have been
  applied. The backend's address and ``RL_BACKEND_URL`` go to the server log, never into
  the error: the caller of a tool can reach neither.

The limit, the statuses and the pauses are constants, not settings.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

import httpx

from acrobat_mcp.config import Settings, get_settings, is_protected_path, route_problem

# Requests that may be with the backend at one time, for the whole server process.
MAX_IN_FLIGHT: int = 6
# A GET answered with one of these is sent again; any other status is final.
RETRY_STATUSES: frozenset[int] = frozenset({500, 502, 503, 504})
# Seconds waited before the 2nd, 3rd and 4th attempt of a GET.
RETRY_DELAYS: tuple[float, ...] = (0.3, 1.0, 2.5)
# "The connection failed": it could not be made, or it broke before an answer came. A request
# the backend took and did not answer within the timeout (httpx.ReadTimeout) is not in the
# list: sending it three more times would hold a slot for minutes.
RETRY_ERRORS: tuple[type[httpx.HTTPError], ...] = (
    httpx.NetworkError,  # ConnectError, ReadError, WriteError, CloseError
    httpx.RemoteProtocolError,
    httpx.ConnectTimeout,
    httpx.PoolTimeout,
)

# The changes (anything but a read) the tool call in progress has sent so far, as
# "<METHOD>, <what came back>". Routes are left out on purpose: a signing link carries its
# token in the path, and this text ends up in a tool error.
_sent_changes: ContextVar[list[str] | None] = ContextVar("acrobat_mcp_sent_changes", default=None)

# None: the network. validation/check_backend_client.py puts a scripted backend here.
_transport: httpx.AsyncBaseTransport | None = None

_log = logging.getLogger(__name__)


class BackendError(Exception):
    """A backend call failed. ``str()`` is the message shown to the agent."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def _format_detail(response: httpx.Response) -> str:
    """Pull FastAPI's ``detail`` out of an error response as one readable line."""
    try:
        payload = response.json()
    except ValueError:
        text = response.text.strip()
        return text[:400] if text else response.reason_phrase
    detail = payload.get("detail") if isinstance(payload, dict) else payload
    if isinstance(detail, str):
        return detail
    if isinstance(detail, list):
        parts: list[str] = []
        for item in detail:
            if not isinstance(item, dict):
                parts.append(str(item))
                continue
            loc = ".".join(str(p) for p in item.get("loc", []) if p not in ("body", "query", "path"))
            msg = str(item.get("msg", "invalid value"))
            parts.append(f"{loc}: {msg}" if loc else msg)
        return "; ".join(parts)
    return str(detail)[:400]


def begin_tool_call() -> None:
    """Start an empty record of sent changes for the tool call running in this context.

    The server calls it as each tool call begins. Every call is handled in its own task, so
    the record lasts for that call and no longer.
    """
    _sent_changes.set([])


def _note_change(method: str) -> tuple[list[str], int]:
    """Record a change request that is about to be sent; returns where to note its outcome."""
    sent = _sent_changes.get()
    if sent is None:
        sent = []
        _sent_changes.set(sent)
    sent.append(f"{method}, not answered")
    return sent, len(sent) - 1


def _tried(attempts: int) -> str:
    return "tried once" if attempts == 1 else f"tried {attempts} times"


def _after_failed_read() -> str:
    """What the caller can do about a read that failed for good."""
    sent = _sent_changes.get()
    if not sent:
        return "The same call can be tried again."
    return (
        f"A change was already sent to the app by this call before that read ({'; '.join(sent[-3:])}). "
        "Read the current state before calling again, to see what that change did; do not simply "
        "repeat the call."
    )


async def _pause(seconds: float) -> None:
    await asyncio.sleep(seconds)


@dataclass
class _Shared:
    """What every tool call of one event loop (so, of one server process) shares."""

    loop: asyncio.AbstractEventLoop
    slots: asyncio.Semaphore  # MAX_IN_FLIGHT of them; waiters are served first come, first served
    # One pooled HTTP client: building an httpx client (TLS context and all) for every
    # backend call costs more than the call itself.
    http: httpx.AsyncClient


_shared: dict[int, _Shared] = {}


def _shared_for(settings: Settings) -> _Shared:
    loop = asyncio.get_running_loop()
    shared = _shared.get(id(loop))
    if shared is None or shared.loop is not loop:
        for key, other in list(_shared.items()):
            if other.loop.is_closed():
                _shared.pop(key, None)
        shared = _Shared(loop, asyncio.Semaphore(MAX_IN_FLIGHT), _new_http(settings))
        _shared[id(loop)] = shared
    elif shared.http.is_closed:
        shared.http = _new_http(settings)
    return shared


def _new_http(settings: Settings) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=settings.timeout,
        follow_redirects=True,
        transport=_transport,
        event_hooks={"request": [_hop_check(settings)]},
    )


def _hop_check(settings: Settings) -> Callable[[httpx.Request], Awaitable[None]]:
    """The last look at every request on its way out, redirects followed by httpx included.

    ``_send`` has already refused a path that is not a plain feature route. This looks again at
    the path httpx is really about to send (dot segments resolved, percent escapes decoded), so a
    redirect - or a path that slipped past ``_send`` - cannot reach a harness or hub route either.
    """
    base_path = httpx.URL(settings.backend_url).path.rstrip("/")

    async def check(request: httpx.Request) -> None:
        sent = request.url.path
        route = sent[len(base_path):] if sent.startswith(base_path + "/") else ""
        problem = route_problem(route) if route else "it is outside the app's routes"
        if problem is not None:
            raise BackendError(f"Refusing to call this route: {problem}. This server only calls the app's feature routes.")

    return check


class BackendClient:
    """Thin async wrapper around the backend's REST API."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def _send(self, method: str, path: str, *, reads_only: bool = False, **kwargs: Any) -> httpx.Response:
        """Send one request and return its answer; every tool's traffic goes through here.

        The request waits for one of the ``MAX_IN_FLIGHT`` slots and gives it back before any
        pause. Only a GET is ever sent a second time. ``reads_only`` marks a POST route that
        changes nothing in the app (the export): sent once like any POST, reported as a read.
        """
        if is_protected_path(path):
            # A programming error, not something an agent can cause: tools only use feature routes.
            raise BackendError(
                f"Refusing to call {path}: it is one of the app's harness or hub routes, which this server never uses."
            )
        problem = route_problem(path)
        if problem is not None:
            # Tools refuse such an id themselves (tools._common.path_id) with a clearer message; this
            # is the backstop for any path built without that check. The path is not repeated: it
            # may hold a signing link's token.
            raise BackendError(f"Refusing to call this route: {problem}. This server only calls the app's feature routes.")
        verb = method.upper()
        is_get = verb == "GET"
        is_read = is_get or reads_only
        url = f"{self.settings.backend_url}{path}"
        shared = _shared_for(self.settings)
        pauses: tuple[float, ...] = RETRY_DELAYS if is_get else ()
        # Noted before it is sent: once on its way, a change may have happened whatever comes back.
        change = None if is_read else _note_change(verb)

        attempt = 0
        while True:
            attempt += 1
            response: httpx.Response | None = None
            failure: httpx.HTTPError | None = None
            async with shared.slots:
                try:
                    response = await shared.http.request(verb, url, **kwargs)
                except httpx.HTTPError as exc:
                    failure = exc
            if response is not None:
                again = response.status_code in RETRY_STATUSES
            else:
                again = isinstance(failure, RETRY_ERRORS)
            if not again or attempt > len(pauses):
                break
            # The only trace a read that succeeds on a later attempt leaves. No route: see _sent_changes.
            _log.warning(
                "%s got %s (attempt %d of %d); sending it again in %.1f s",
                verb,
                f"HTTP {response.status_code}" if response is not None else type(failure).__name__,
                attempt,
                len(pauses) + 1,
                pauses[attempt - 1],
            )
            # The slot is free while this request waits for its next attempt.
            await _pause(pauses[attempt - 1])

        if response is None:
            kind = type(failure).__name__
            # The address and the variable that sets it are for whoever runs the server: they go to
            # the server log. A caller can do nothing with either, so the error says what it can do.
            _log.warning(
                "no answer from the backend at %s (%s, %s); RL_BACKEND_URL names that address",
                self.settings.backend_url, kind, _tried(attempt),
            )
            if is_read:
                raise BackendError(
                    f"The Acrobat app did not answer this read ({kind}, {_tried(attempt)}). The failure is on "
                    "the app's side and is often temporary, for example when many calls arrive at once. "
                    f"{_after_failed_read()}"
                ) from failure
            raise BackendError(
                f"The Acrobat app did not answer this change ({kind}). It was sent once and is not sent again, "
                "and it may or may not have been applied: read the current state before calling again."
            ) from failure
        status = response.status_code
        if change is not None:
            change[0][change[1]] = f"{verb}, answered HTTP {status}"
        if is_read and status >= 500:
            raise BackendError(
                f"The Acrobat backend failed to answer this read (HTTP {status}, {_tried(attempt)}). "
                "The failure is on the backend's side and is often temporary, for example when many "
                f"calls arrive at once. {_after_failed_read()}",
                status=status,
            )
        if status >= 400:
            raise BackendError(f"{_format_detail(response)} [HTTP {status}]", status=status)
        return response

    async def request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
    ) -> Any:
        """Call a JSON route and return the decoded body (None for 204/empty)."""
        kwargs: dict[str, Any] = {}
        if json is not None:
            kwargs["json"] = json
        if params:
            kwargs["params"] = {k: v for k, v in params.items() if v is not None}
        if data is not None:
            kwargs["data"] = data
        if files is not None:
            kwargs["files"] = files
        response = await self._send(method, path, **kwargs)
        if response.status_code == 204 or not response.content:
            return None
        try:
            return response.json()
        except ValueError:
            return response.text

    async def get(self, path: str, **params: Any) -> Any:
        return await self.request("GET", path, params=params or None)

    async def get_bytes(self, path: str) -> tuple[bytes, str]:
        """Fetch a binary body with GET. Returns ``(bytes, content_type)``."""
        response = await self._send("GET", path)
        return response.content, response.headers.get("content-type", "")

    async def post_bytes(self, path: str) -> tuple[bytes, str]:
        """Fetch a binary body with a body-less POST (the app's export route).

        The export builds a PDF and stores nothing, so it counts as a read: it is not recorded
        as a change, and a 5xx is reported as a read the backend did not answer. Being a POST
        it is still sent exactly once.
        """
        response = await self._send("POST", path, reads_only=True)
        return response.content, response.headers.get("content-type", "")


def backend() -> BackendClient:
    return BackendClient()
