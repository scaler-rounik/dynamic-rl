"""HTTP client for the QuickBooks backend's public feature routes.

Every tool, reads included, goes through the same FastAPI routes the web UI calls,
so validation, derived fields and cascades are the backend's own. No credential is
sent: the feature routes need none, and the harness routes (state, schema, sql, ...)
are refused here before a request is made. So is any path that, once httpx and the
proxy in front of the backend have decoded it and resolved '.' / '..', would leave its
feature route (``config.route_problem``): it is checked on the URL httpx builds and
again, by a request hook, on every request httpx sends, redirects included. Tools
encode the free text they put into a path (``tools._common.path_text``); ids are
integers. Failures are turned into ``ToolError``
with the backend's message, never a raw exception or a Pydantic dump, and no
message names the backend's address or the variable that configures it.

A model can fire dozens of tool calls at once. So ``request`` - the one function
everything goes through - lets at most ``MAX_IN_FLIGHT`` requests be in flight for
this process (the others wait their turn; waiting is not an error) and repeats a
read (GET) that the backend failed to answer. A write is never repeated: it may
already have been applied.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from contextvars import ContextVar
from typing import Any

import httpx
from mcp.server.fastmcp.exceptions import ToolError

from quickbooks_mcp import config

logger = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(120.0, connect=10.0)
# Backend requests in flight at once, for the whole server process.
MAX_IN_FLIGHT = 6
# A GET is tried again after these pauses (seconds) when the backend answers with one of
# RETRY_STATUS or the connection fails: four attempts in all.
RETRY_DELAYS = (0.3, 1.0, 2.5)
RETRY_STATUS = frozenset({500, 502, 503, 504})
_RETRY_ERRORS = (httpx.NetworkError, httpx.ConnectTimeout, httpx.RemoteProtocolError)
_client: httpx.AsyncClient | None = None
_slots: tuple[asyncio.AbstractEventLoop, asyncio.Semaphore] | None = None
_pause = asyncio.sleep
# Set once the current tool call (each runs in its own task) has sent a write: a read that
# fails after that must not invite the caller to repeat the whole call.
_write_sent: ContextVar[bool] = ContextVar("quickbooks_mcp_write_sent", default=False)
_on_write: list[Callable[[], None]] = []


def on_write(callback: Callable[[], None]) -> None:
    """Register a callback run after every non-GET request (used to drop cached reads)."""
    _on_write.append(callback)


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(timeout=_TIMEOUT, follow_redirects=True,
                                    event_hooks={"request": [_check_outgoing]})
    return _client


class RouteRefused(ToolError):
    """A request was stopped because its path is not a plain feature route."""


def _refuse_route(url: httpx.URL) -> None:
    """Refuse ``url`` unless the path really sent is a plain feature route (``config.route_problem``).

    It looks at the path httpx sends (dot segments already resolved, escapes kept), decodes it
    the way the proxy in front of the backend does, and refuses a harness or hub route or a
    path that could become another route. The path is not repeated in the message.
    """
    base_path = httpx.URL(config.backend_url()).raw_path.decode("ascii", "replace").split("?", 1)[0].rstrip("/")
    problem = config.route_problem(url.raw_path.decode("ascii", "replace"), base_path)
    if problem is not None:
        raise RouteRefused(f"Refusing to call this route: {problem}. The MCP server only calls the app's "
                           "feature routes; ids come from tool results.")


async def _check_outgoing(request: httpx.Request) -> None:
    """httpx request hook: the last look at every request leaving, a redirect it follows included."""
    _refuse_route(request.url)


def _in_flight() -> asyncio.Semaphore:
    """The process-wide limit on concurrent backend requests (one per event loop, of which a server has one)."""
    global _slots
    loop = asyncio.get_running_loop()
    if _slots is None or _slots[0] is not loop:
        _slots = (loop, asyncio.Semaphore(MAX_IN_FLIGHT))
    return _slots[1]


def _format_detail(detail: Any) -> str:
    """Flatten FastAPI error bodies into one readable line."""
    if detail is None:
        return ""
    if isinstance(detail, str):
        return detail
    if isinstance(detail, list):
        parts: list[str] = []
        for item in detail:
            if isinstance(item, dict) and "msg" in item:
                loc = [str(p) for p in item.get("loc", []) if p not in ("body", "query", "path")]
                where = ".".join(loc)
                msg = str(item["msg"])
                parts.append(f"{where}: {msg}" if where else msg)
            else:
                parts.append(str(item))
        return "; ".join(parts)
    if isinstance(detail, dict):
        for key in ("message", "detail", "error"):
            if key in detail and isinstance(detail[key], (str, list, dict)):
                return _format_detail(detail[key])
        return ", ".join(f"{k}: {v}" for k, v in detail.items())
    return str(detail)


def _scrub(text: str) -> str:
    """Remove the backend's address from a message (an error body may echo a URL)."""
    base = config.backend_url()
    return text.replace(base, "<backend>") if base else text


def _error_message(method: str, path: str, response: httpx.Response, attempts: int = 1) -> str:
    detail = ""
    try:
        body = response.json()
    except ValueError:
        body = None
    if isinstance(body, dict):
        detail = _format_detail(body.get("detail", body))
    elif body is not None:
        detail = _format_detail(body)
    if not detail:
        detail = (response.text or "").strip()[:500] or response.reason_phrase
    status = response.status_code
    if status == 404:
        kind = "not found"
    elif status in (400, 409, 422):
        kind = "rejected by the backend"
    elif status in (401, 403):
        kind = "refused by the backend"
    else:
        kind = "failed"
    message = f"{method} {path} {kind} (HTTP {status}): {detail}"
    if status >= 500 and method.upper() == "GET":
        message += f". The backend failed to answer this read ({attempts} attempt{'s' if attempts != 1 else ''}). "
        if _write_sent.get():
            message += ("This call had already sent a write to the backend before the read failed: "
                        "look at what was saved before repeating it.")
        else:
            message += "The same call can be tried again."
    elif status >= 500:
        message += (". The backend hit an internal error while saving; check with a read tool whether anything "
                    "was saved before trying again.")
    return _scrub(message)


def _refuse_protected(path: str) -> None:
    low = path.lower()
    for protected in config.PROTECTED_PATHS:
        if low == protected or low.startswith(protected + "/") or low.startswith(protected + "?"):
            raise ToolError(f"Internal error: the MCP server does not call the harness route /api{protected}.")


async def request(
    method: str,
    path: str,
    *,
    params: dict[str, Any] | None = None,
    json: Any = None,
    missing_ok: bool = False,
) -> Any:
    """Call ``/api<path>`` on the backend and return the decoded JSON body (or None).

    With ``missing_ok`` an HTTP 404 returns ``None`` instead of raising.

    At most ``MAX_IN_FLIGHT`` requests are in flight at once; the others wait. A GET that
    gets HTTP 500 / 502 / 503 / 504 or a connection error is tried again after each of
    ``RETRY_DELAYS``. POST, PUT, PATCH and DELETE are sent exactly once.
    """
    _refuse_protected(path)
    try:
        # A query or fragment never belongs in the path: query values go through ``params``.
        url = None if ("?" in path or "#" in path) else httpx.URL(f"{config.backend_url()}/api{path}")
    except httpx.InvalidURL:
        url = None
    if url is None:
        raise RouteRefused("Refusing to call this route: a path segment holds a character that no route or id "
                           "has. The MCP server only calls the app's feature routes; ids come from tool results.")
    _refuse_route(url)
    if params:
        params = {key: value for key, value in params.items() if value is not None}
    is_read = method.upper() == "GET"
    if not is_read:
        _write_sent.set(True)
    delays = RETRY_DELAYS if is_read else ()
    attempts = 0
    try:
        while True:
            response: httpx.Response | None = None
            failure: httpx.HTTPError | None = None
            async with _in_flight():
                try:
                    response = await _get_client().request(method, url, params=params or None, json=json)
                except httpx.HTTPError as exc:
                    failure = exc
            attempts += 1
            if response is not None:
                again = response.status_code in RETRY_STATUS
            else:
                again = isinstance(failure, _RETRY_ERRORS)
            if not again or attempts > len(delays):
                break
            pause = delays[attempts - 1]
            logger.warning("GET %s: %s on attempt %d, trying again in %.1f s", path,
                           f"HTTP {response.status_code}" if response is not None else type(failure).__name__,
                           attempts, pause)
            # The pause is spent outside the limit, so a request that is waiting can take the place.
            await _pause(pause)
    finally:
        if not is_read:
            for callback in _on_write:
                callback()
    if response is None:
        tried = f" after {attempts} attempts" if attempts > 1 else ""
        if is_read:
            hint = "The app may still be starting or briefly unavailable; the same call can be tried again shortly."
        else:
            hint = ("The write may or may not have reached the app: check with a read tool before repeating it.")
        raise ToolError(
            f"Could not reach the QuickBooks app ({type(failure).__name__}){tried}. {hint}"
        ) from None
    if response.status_code == 404 and missing_ok:
        return None
    if response.status_code >= 400:
        raise ToolError(_error_message(method, path, response, attempts))
    if response.status_code == 204 or not response.content:
        return None
    try:
        return response.json()
    except ValueError:
        return response.text


async def get(path: str, **params: Any) -> Any:
    return await request("GET", path, params=params)


async def post(path: str, body: Any = None, **params: Any) -> Any:
    return await request("POST", path, json=body, params=params)


async def put(path: str, body: Any = None, **params: Any) -> Any:
    return await request("PUT", path, json=body, params=params)


async def patch(path: str, body: Any = None, **params: Any) -> Any:
    return await request("PATCH", path, json=body, params=params)


async def delete(path: str, **params: Any) -> Any:
    return await request("DELETE", path, params=params)
