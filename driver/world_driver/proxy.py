"""`wd proxy`: a local reverse proxy in front of a clone that makes open pages follow the world live.

Everything passes through untouched (method, headers, cookies, redirects, streamed bodies, websockets such
as Next's HMR). Only HTML pages are changed: they are fetched uncompressed and get one
`<script src="/__wd/live.js"></script>`. The proxy also serves `/__wd/version` (the latest change-log id,
cached ~1 s) and `/__wd/live.js`. It never adds visible UI.

It also remembers the reads the website itself makes that are not plain GETs: GraphQL queries (not mutations) and
POST endpoints named like reads (Uber's ride list is `POST /api/go/graphql {"operationName": "Products", ...}`).
They go to clones/<clone>/web_reads.json, and `wd check` replays them as reads (a call that turns out to write is
undone and never used as evidence).

And it remembers example writes the website makes (POST/PUT/PATCH/DELETE with a JSON body: booking a ride, rating an
order) in clones/<clone>/web_writes.json, at most 2 per endpoint, with passwords, tokens and card numbers blanked. The
oracle drafter reads them: they show values the API docs do not explain (Uber's ride request carries the trip's phase
durations, which its grader checks).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import aiohttp
from aiohttp import web

from .client import _basic_token

SCRIPT_TAG = b'<script src="/__wd/live.js"></script>'
LIVE_JS = (Path(__file__).parent / "live.js").read_bytes()
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
       "transfer-encoding", "upgrade", "host", "content-length"}
VERSION_TTL = 1.0
# A POST endpoint named like a read: /api/getStoreV1, /api/eats/searchStoresV2, /api/rider/listTrips, ...
POST_READ = re.compile(r"/(get|search|list|fetch|load|find|lookup|query)[A-Z_][^/]*$|/(get|search|list)$")
GRAPHQL = re.compile(r"/graphql/?$")
WEB_READS_MAX = 80


def read_like(path: str, body: Any) -> str | None:
    """The operation name of a read the website made through POST (a GraphQL query, or a POST named like a read);
    None for anything that may write."""
    if not isinstance(body, dict):
        return None
    if GRAPHQL.search(path):
        query = str(body.get("query") or "").lstrip()
        if query.startswith("mutation") or not body.get("operationName"):
            return None
        return str(body["operationName"])
    if POST_READ.search(path):
        return path.rsplit("/", 1)[-1]
    return None


PER_OP = 3  # a search box sends one read per keystroke: keep only the newest few of each operation
WRITES_PER_PATH = 2
SECRET_KEY = re.compile(r"pass(word|code)?|token|secret|card_?num|cardnumber|cvv|cvc|ssn|otp|^pin$", re.I)
ID_SEGMENT = re.compile(r"^(\d+|[0-9a-f]{8,}|[0-9a-f-]{32,36})$", re.I)


def redact(value: Any) -> Any:
    """Blank anything that looks like a secret before it is written to a file in this repo."""
    if isinstance(value, dict):
        return {k: ("***" if SECRET_KEY.search(str(k)) and v not in (None, "") else redact(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value


def path_shape(path: str) -> str:
    """/api/rider/trips/4f2c.../cancel -> /api/rider/trips/{id}/cancel (to group examples by endpoint)."""
    return "/".join("{id}" if ID_SEGMENT.match(seg) else seg for seg in path.split("/"))


def remember_write(record: Path, method: str, path: str, body: Any, status: int) -> None:
    """Add one example write to web_writes.json (the newest WRITES_PER_PATH per method and endpoint shape)."""
    try:
        items = json.loads(record.read_text()) if record.exists() else []
        items.append({"method": method, "path": path, "shape": path_shape(path), "status": status,
                      "body": redact(body), "seen": time.strftime("%Y-%m-%dT%H:%M:%S")})
        seen: dict[tuple[str, str], int] = {}
        kept = []
        for x in reversed(items):
            k = (x.get("method", ""), x.get("shape", ""))
            seen[k] = seen.get(k, 0) + 1
            if seen[k] <= WRITES_PER_PATH:
                kept.append(x)
        tmp = record.with_suffix(".tmp")
        tmp.write_text(json.dumps(list(reversed(kept))[-60:], indent=1))
        tmp.replace(record)
    except (OSError, ValueError):  # a read-only mount (the Docker view) or a broken file: recording is optional
        pass


def keep_latest(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: dict[tuple[str, str], int] = {}
    out = []
    for x in reversed(items):
        k = (x.get("path", ""), x.get("op", ""))
        seen[k] = seen.get(k, 0) + 1
        if seen[k] <= PER_OP:
            out.append(x)
    return list(reversed(out))


def remember_read(record: Path, path: str, body: dict[str, Any], op: str) -> None:
    """Add one read to web_reads.json (deduplicated by path, operation and variables; at most WEB_READS_MAX)."""
    key = hashlib.sha256(json.dumps([path, op, body.get("variables", body)], sort_keys=True,
                                    default=str).encode()).hexdigest()[:16]
    try:
        items = json.loads(record.read_text()) if record.exists() else []
        if any(x.get("key") == key for x in items):
            return
        items.append({"key": key, "path": path, "op": op, "body": body,
                      "seen": time.strftime("%Y-%m-%dT%H:%M:%S")})
        items = keep_latest(items)
        tmp = record.with_suffix(".tmp")
        tmp.write_text(json.dumps(items[-WEB_READS_MAX:], indent=1))
        tmp.replace(record)
    except (OSError, ValueError):  # a read-only mount (the Docker view) or a broken file: recording is optional
        pass


def inject(html: bytes) -> bytes:
    """Add the live script once: before </head>, else after <body ...>, else at the end."""
    if SCRIPT_TAG in html:
        return html
    lower = html.lower()
    at = lower.find(b"</head>")
    if at < 0:
        body = lower.find(b"<body")
        at = lower.find(b">", body) + 1 if body >= 0 else len(html)
    return html[:at] + SCRIPT_TAG + html[at:]


class LiveProxy:
    def __init__(self, upstream: str, refresh: str = "focus", auth: Any = "none", record: Path | None = None):
        self.record = record  # clones/<clone>/web_reads.json: the website's own POST reads (see the module doc)
        self.upstream = upstream.rstrip("/")
        self.up = urlsplit(self.upstream)
        self.refresh = refresh
        token = _basic_token(auth)
        self.auth_headers = {"Authorization": f"Basic {token}"} if token else {}
        self._version: tuple[float, Any] = (0.0, None)
        self.session: aiohttp.ClientSession | None = None

    async def _session(self) -> aiohttp.ClientSession:
        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession(auto_decompress=False, timeout=aiohttp.ClientTimeout(total=None))
        return self.session

    # ── our two endpoints ──────────────────────────────────────────────────
    async def version(self, request: web.Request) -> web.Response:
        stamp, value = self._version
        if time.monotonic() - stamp > VERSION_TTL:
            try:
                s = await self._session()
                # Only the world's own changes count: the person's clicks and reads (mark-read, drafts) already show
                # on their page, and counting them would reload it after everything they do. Max id plus count, so
                # a reset (rows removed) is a change too.
                sql = ("SELECT COALESCE(MAX(id), 0) AS m, COUNT(*) AS n FROM dbchangelog "
                       "WHERE author LIKE 'world:%'")
                async with s.post(self.upstream + "/api/sql", headers={**self.auth_headers, "Accept-Encoding": "identity"},
                                  json={"sql": sql}) as r:
                    body = json.loads(await r.read())
                row = (body.get("data") or [{}])[0]
                value = f"{row.get('m')}:{row.get('n')}" if row else None
            except (aiohttp.ClientError, ValueError, asyncio.TimeoutError):
                value = None
            self._version = (time.monotonic(), value)
        return web.json_response({"version": value, "mode": self.refresh}, headers={"Cache-Control": "no-store"})

    async def live_js(self, request: web.Request) -> web.Response:
        return web.Response(body=LIVE_JS, content_type="application/javascript", headers={"Cache-Control": "no-store"})

    # ── pass-through ───────────────────────────────────────────────────────
    def _out_headers(self, upstream_headers: Any, request: web.Request) -> list[tuple[str, str]]:
        out = []
        for k, v in upstream_headers.items():
            if k.lower() in HOP:
                continue
            if k.lower() == "location" and v.startswith(self.upstream):
                v = f"{request.scheme}://{request.host}{v[len(self.upstream):]}"
            out.append((k, v))
        return out

    async def handle(self, request: web.Request) -> web.StreamResponse:
        if request.path == "/__wd/version":
            return await self.version(request)
        if request.path == "/__wd/live.js":
            return await self.live_js(request)
        if request.headers.get("Upgrade", "").lower() == "websocket":
            return await self.websocket(request)
        headers = {k: v for k, v in request.headers.items() if k.lower() not in HOP}
        headers["Host"] = self.up.netloc
        wants_html = request.method == "GET" and "text/html" in request.headers.get("Accept", "")
        if wants_html:
            headers["Accept-Encoding"] = "identity"
        s = await self._session()
        data: Any = request.content if request.body_exists else None
        op, sent, is_write = None, None, False
        if self.record is not None and request.method in ("POST", "PUT", "PATCH", "DELETE") and \
                request.body_exists and "json" in request.headers.get("Content-Type", ""):
            data = await request.read()  # small JSON bodies only reach here; forwarded unchanged
            try:
                sent = json.loads(data)
                op = read_like(request.path, sent) if request.method == "POST" else None
                is_write = op is None and request.path.startswith("/api/") and not request.path.startswith("/api/sql")
            except ValueError:
                op = None
        async with s.request(request.method, self.upstream + request.path_qs, headers=headers, data=data,
                             allow_redirects=False) as resp:
            if op and resp.status < 400 and self.record is not None:
                remember_read(self.record, request.path, sent, op)
            elif is_write and resp.status < 400 and self.record is not None:
                remember_write(self.record.with_name("web_writes.json"), request.method, request.path, sent,
                               resp.status)
            out_headers = self._out_headers(resp.headers, request)
            ctype = resp.headers.get("Content-Type", "")
            if "text/html" in ctype and not resp.headers.get("Content-Encoding"):
                body = inject(await resp.read())
                response = web.Response(status=resp.status, body=body)
                for k, v in out_headers:
                    response.headers.add(k, v)
                return response
            response = web.StreamResponse(status=resp.status)
            for k, v in out_headers:
                response.headers.add(k, v)
            if resp.headers.get("Content-Length") and not resp.headers.get("Transfer-Encoding"):
                response.content_length = int(resp.headers["Content-Length"])
            await response.prepare(request)
            async for chunk in resp.content.iter_any():
                await response.write(chunk)
            await response.write_eof()
            return response

    async def websocket(self, request: web.Request) -> web.StreamResponse:
        protocols = [p.strip() for p in request.headers.get("Sec-WebSocket-Protocol", "").split(",") if p.strip()]
        server = web.WebSocketResponse(protocols=protocols)
        await server.prepare(request)
        scheme = "wss" if self.up.scheme == "https" else "ws"
        s = await self._session()
        fwd = {k: v for k, v in request.headers.items()
               if k.lower() in ("cookie", "origin", "user-agent", "authorization")}
        async with s.ws_connect(f"{scheme}://{self.up.netloc}{request.path_qs}", headers=fwd,
                                protocols=protocols) as client:

            async def pump(src: Any, dst: Any) -> None:
                async for msg in src:
                    if msg.type == aiohttp.WSMsgType.TEXT:
                        await dst.send_str(msg.data)
                    elif msg.type == aiohttp.WSMsgType.BINARY:
                        await dst.send_bytes(msg.data)
                    else:
                        break

            await asyncio.wait([asyncio.ensure_future(pump(server, client)), asyncio.ensure_future(pump(client, server))],
                               return_when=asyncio.FIRST_COMPLETED)
        await server.close()
        return server

    def app(self) -> web.Application:
        app = web.Application(client_max_size=1024 ** 3)
        app.router.add_route("*", "/{tail:.*}", self.handle)

        async def close(_app: web.Application) -> None:
            if self.session:
                await self.session.close()

        app.on_cleanup.append(close)
        return app


def bind_host() -> str:
    """127.0.0.1, except inside a container (WD_BIND_HOST=0.0.0.0, set by the Docker view) where the published port
    must reach it."""
    return os.environ.get("WD_BIND_HOST") or "127.0.0.1"


def _record_path(entry: Any) -> Path | None:
    d = getattr(entry, "dir", None)
    return Path(d) / "web_reads.json" if d else None


def serve(entry: Any, refresh: str, port: int) -> None:
    web.run_app(LiveProxy(entry.url, refresh, entry.auth, record=_record_path(entry)).app(), host=bind_host(),
                port=port, print=None)


def serve_in_thread(entry: Any, world: Any, port: int, stop: threading.Event) -> threading.Thread:
    """Run the proxy beside the engine (wd run --port)."""

    def main() -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        runner = web.AppRunner(LiveProxy(entry.url, world.refresh, entry.auth, record=_record_path(entry)).app())
        loop.run_until_complete(runner.setup())
        loop.run_until_complete(web.TCPSite(runner, "127.0.0.1", port).start())

        async def wait_stop() -> None:
            while not stop.is_set():
                await asyncio.sleep(0.5)

        loop.run_until_complete(wait_stop())
        loop.run_until_complete(runner.cleanup())

    thread = threading.Thread(target=main, name="wd-proxy", daemon=True)
    thread.start()
    return thread
