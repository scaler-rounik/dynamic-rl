"""`wd proxy`: a local reverse proxy in front of a clone that makes open pages follow the world live.

Everything passes through untouched (method, headers, cookies, redirects, streamed bodies, websockets such
as Next's HMR). Only HTML pages are changed: they are fetched uncompressed and get one
`<script src="/__wd/live.js"></script>`. The proxy also serves `/__wd/version` (the latest change-log id,
cached ~1 s) and `/__wd/live.js`. It never adds visible UI.
"""

from __future__ import annotations

import asyncio
import json
import os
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
    def __init__(self, upstream: str, refresh: str = "focus", auth: Any = "none"):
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
        data = request.content if request.body_exists else None
        async with s.request(request.method, self.upstream + request.path_qs, headers=headers, data=data,
                             allow_redirects=False) as resp:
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


def serve(entry: Any, refresh: str, port: int) -> None:
    web.run_app(LiveProxy(entry.url, refresh, entry.auth).app(), host=bind_host(), port=port, print=None)


def serve_in_thread(entry: Any, world: Any, port: int, stop: threading.Event) -> threading.Thread:
    """Run the proxy beside the engine (wd run --port)."""

    def main() -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        runner = web.AppRunner(LiveProxy(entry.url, world.refresh, entry.auth).app())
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
