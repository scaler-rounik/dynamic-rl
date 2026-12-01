from __future__ import annotations

import asyncio
import gzip

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestServer

from world_driver.proxy import SCRIPT_TAG, LiveProxy, inject

PAGE = b"<!DOCTYPE html><html><head><title>Clone</title></head><body><p>hi</p></body></html>"


def upstream_app() -> web.Application:
    async def page(request: web.Request) -> web.Response:
        resp = web.Response(body=PAGE, content_type="text/html")
        if "gzip" in request.headers.get("Accept-Encoding", ""):
            resp = web.Response(body=gzip.compress(PAGE), content_type="text/html",
                                headers={"Content-Encoding": "gzip"})
        resp.set_cookie("a", "1")
        resp.set_cookie("b", "2")
        return resp

    async def data(request: web.Request) -> web.Response:
        return web.json_response({"items": [1, 2, 3]})

    async def blob(request: web.Request) -> web.Response:
        return web.Response(body=gzip.compress(b"x" * 1000), headers={"Content-Encoding": "gzip",
                                                                       "Content-Type": "application/octet-stream"})

    async def redirect(request: web.Request) -> web.Response:
        raise web.HTTPFound(f"http://{request.host}/page")

    async def sql(request: web.Request) -> web.Response:
        body = await request.json()
        assert "dbchangelog" in body["sql"] and "world:" in body["sql"]  # only the world's changes count
        return web.json_response({"success": True, "data": [{"m": 7, "n": 3}]})

    async def echo(request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        async for msg in ws:
            await ws.send_str("echo:" + msg.data)
        return ws

    async def post(request: web.Request) -> web.Response:
        return web.json_response({"got": await request.json()}, status=201)

    app = web.Application()
    app.add_routes([web.get("/page", page), web.get("/api/data", data), web.get("/blob", blob),
                    web.get("/redir", redirect), web.post("/api/sql", sql), web.get("/ws", echo),
                    web.post("/api/things", post)])
    return app


def test_inject_once_before_head_end():
    out = inject(PAGE)
    assert out.count(SCRIPT_TAG) == 1 and out.index(SCRIPT_TAG) < out.index(b"</head>")
    assert inject(out) == out
    assert SCRIPT_TAG in inject(b"<html><body>x</body></html>")


def test_proxy_passes_everything_and_injects_only_html():
    async def scenario() -> None:
        up = TestServer(upstream_app())
        await up.start_server()
        proxy = LiveProxy(f"http://{up.host}:{up.port}", refresh="reload")
        front = TestServer(proxy.app())
        await front.start_server()
        base = f"http://{front.host}:{front.port}"
        async with aiohttp.ClientSession(auto_decompress=False) as s:
            async with s.get(base + "/page", headers={"Accept": "text/html", "Accept-Encoding": "gzip"}) as r:
                html = await r.read()
                assert r.status == 200 and html.count(SCRIPT_TAG) == 1 and b"<p>hi</p>" in html
                assert "Content-Encoding" not in r.headers  # asked upstream for identity
                assert sorted(c.key for c in r.cookies.values()) == ["a", "b"]
            async with s.get(base + "/api/data") as r:
                assert await r.json() == {"items": [1, 2, 3]}
            async with s.get(base + "/blob", headers={"Accept-Encoding": "gzip"}) as r:
                raw = await r.read()
                assert r.headers["Content-Encoding"] == "gzip" and gzip.decompress(raw) == b"x" * 1000
            async with s.get(base + "/redir", allow_redirects=False) as r:
                assert r.status == 302 and r.headers["Location"] == f"{base}/page"
            async with s.post(base + "/api/things", json={"x": 1}) as r:
                assert r.status == 201 and await r.json() == {"got": {"x": 1}}
            async with s.get(base + "/__wd/version") as r:
                assert await r.json() == {"version": "7:3", "mode": "reload"}
                assert r.headers["Cache-Control"] == "no-store"
            async with s.get(base + "/__wd/live.js") as r:
                js = await r.text()
                assert "visibilitychange" in js and "invalidateQueries" in js and "\"online\"" in js
            async with s.ws_connect(base + "/ws") as ws:
                await ws.send_str("ping")
                assert (await ws.receive()).data == "echo:ping"
        await front.close()
        await up.close()

    asyncio.run(scenario())
