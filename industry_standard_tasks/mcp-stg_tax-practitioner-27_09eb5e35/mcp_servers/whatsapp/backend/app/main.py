"""FastAPI application factory and setup."""

from __future__ import annotations

import logging
import mimetypes
import re
import sys
import time
from pathlib import Path
from typing import Awaitable, Callable, Iterator

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.datetime_override import apply_datetime_override

# Freeze datetime.utcnow() if a reference timestamp is configured in config.yaml
# (apps.<app>.reference_current_timestamp), surfaced as settings.current_date.
apply_datetime_override(settings.current_date)

from app.api.router import api_router  # noqa: E402
from app.db.session import init_db  # noqa: E402
from app.middleware.basic_auth import basic_auth_middleware  # noqa: E402

# Configure logging to use uvicorn's logger
logger = logging.getLogger("uvicorn")

# Path to backend static files
BACKEND_ROOT = Path(__file__).parent.parent
STATIC_DIR = BACKEND_ROOT / "static"
# User-uploaded documents land under backend/uploads/ and are served via
# /uploads/<file>. The directory is created on app boot if missing so a
# fresh checkout doesn't need a manual mkdir.
UPLOADS_DIR = BACKEND_ROOT / "uploads"
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)


def create_app() -> FastAPI:
    """Instantiate and configure the FastAPI application."""

    init_db()

    api_prefix = settings.api_prefix.rstrip("/")

    app = FastAPI(
        title=settings.project_name,
        version="0.1.0",
        description="RL Application",
        openapi_url=f"{api_prefix}/openapi.json",
        docs_url=None,  # Custom route below with local assets
        redoc_url=None,  # Custom route below with local assets
    )

    # Request logging middleware
    @app.middleware("http")
    async def log_requests(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        start_time = time.time()

        # Log incoming request
        print(f"INFO:\t{request.method} {request.url.path}", file=sys.stderr)
        sys.stderr.flush()

        # Process request
        response = await call_next(request)

        # Log response
        process_time = time.time() - start_time
        print(
            f"INFO:\t{request.method} {request.url.path} - "
            f"Status: {response.status_code} - "
            f"Time: {process_time:.3f}s",
            file=sys.stderr
        )
        sys.stderr.flush()

        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allow_origins,
        allow_methods=["*"],
        allow_headers=["*"],
        allow_credentials=True,
    )

    app.middleware("http")(basic_auth_middleware)

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get(f"{api_prefix}/docs", include_in_schema=False)
    async def swagger_ui_html() -> HTMLResponse:
        """Serve Swagger UI with local assets (works offline)."""
        return HTMLResponse(
            f"""
<!DOCTYPE html>
<html>
<head>
    <title>{settings.project_name} - Swagger UI</title>
    <meta charset="utf-8"/>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <link rel="stylesheet" type="text/css" href="/static/swagger-ui/swagger-ui.css">
    <link rel="stylesheet" type="text/css" href="/static/fonts/fonts.css">
</head>
<body>
    <div id="swagger-ui"></div>
    <script src="/static/swagger-ui/swagger-ui-bundle.js"></script>
    <script>
        window.onload = function() {{
            SwaggerUIBundle({{
                url: "{api_prefix}/openapi.json",
                dom_id: '#swagger-ui',
                presets: [SwaggerUIBundle.presets.apis, SwaggerUIBundle.SwaggerUIStandalonePreset],
                layout: "BaseLayout"
            }});
        }};
    </script>
</body>
</html>
            """.strip()
        )

    @app.get(f"{api_prefix}/redoc", include_in_schema=False)
    async def redoc_html() -> HTMLResponse:
        """Serve ReDoc with local assets (works offline)."""
        return HTMLResponse(
            f"""
<!DOCTYPE html>
<html>
<head>
    <title>{settings.project_name} - ReDoc</title>
    <meta charset="utf-8"/>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <link rel="stylesheet" type="text/css" href="/static/fonts/fonts.css">
    <style>body {{ margin: 0; padding: 0; }}</style>
</head>
<body>
    <redoc spec-url="{api_prefix}/openapi.json"></redoc>
    <script src="/static/redoc/redoc.standalone.js"></script>
</body>
</html>
            """.strip()
        )

    app.include_router(api_router, prefix=settings.api_prefix)

    # Mount static files for API docs (Swagger UI, ReDoc, fonts) - works offline
    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    # Custom range-aware upload endpoint — Starlette's StaticFiles does
    # technically support Range, but some browsers (notably Safari/macOS)
    # refuse to start playback on a video element unless the server
    # explicitly advertises `Accept-Ranges: bytes` AND returns 206 Partial
    # Content for the initial probe. Without this, MP4 seeking and even
    # initial playback hangs indefinitely. We override the mount with an
    # explicit route below; the route is registered BEFORE the StaticFiles
    # mount so it takes precedence.
    _RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")

    @app.get(f"{api_prefix}/uploads/{{path:path}}")
    def serve_upload(path: str, request: Request) -> Response:
        # Resolve and fence the file path inside UPLOADS_DIR. Three layers,
        # each redundant against the next so CodeQL's taint analyser can
        # see the sanitisation pattern (the resolve+relative_to dance alone
        # is safe but CodeQL flags it because it doesn't model
        # `Path.relative_to` as a sanitiser).
        if "\x00" in path:
            raise HTTPException(status_code=400, detail="invalid path")
        requested = Path(path)
        # Reject absolute paths AND any traversal segments outright before
        # touching the filesystem. This is a syntactic check — the resolve+
        # relative_to fence below is the real safety net.
        if requested.is_absolute() or ".." in requested.parts:
            raise HTTPException(status_code=404, detail="not found")
        # Reconstruct from individual parts so a stray drive letter / root
        # marker on Windows can't sneak in via Path(path) wholesale.
        safe_rel = Path(*requested.parts) if requested.parts else Path()
        uploads_root = UPLOADS_DIR.resolve()
        target = (uploads_root / safe_rel).resolve()
        try:
            target.relative_to(uploads_root)
        except ValueError as err:
            raise HTTPException(status_code=404, detail="not found") from err
        if not target.is_file():
            raise HTTPException(status_code=404, detail="not found")

        file_size = target.stat().st_size
        mime, _ = mimetypes.guess_type(str(target))
        if not mime:
            mime = "application/octet-stream"

        range_header = request.headers.get("range")
        # No Range header — serve the whole file but still advertise that
        # range requests are supported, so a subsequent seek in a media
        # element switches to 206 mode.
        if not range_header:
            def whole_iter() -> Iterator[bytes]:
                with target.open("rb") as f:
                    while True:
                        chunk = f.read(64 * 1024)
                        if not chunk:
                            break
                        yield chunk

            return StreamingResponse(
                whole_iter(),
                media_type=mime,
                headers={
                    "Content-Length": str(file_size),
                    "Accept-Ranges": "bytes",
                    # `private` — uploads sit behind the auth middleware,
                    # so we must NOT let shared caches (CDN / corporate
                    # proxies / multi-user browser profiles) store and
                    # re-serve them to other identities.
                    "Cache-Control": "private, max-age=3600",
                },
            )

        m = _RANGE_RE.match(range_header.strip())
        if not m:
            raise HTTPException(status_code=416, detail="invalid range")
        start_s, end_s = m.group(1), m.group(2)
        start = int(start_s) if start_s else 0
        end = int(end_s) if end_s else file_size - 1
        if start < 0 or end >= file_size or start > end:
            return Response(
                status_code=416,
                headers={"Content-Range": f"bytes */{file_size}"},
            )

        length = end - start + 1

        def part_iter() -> Iterator[bytes]:
            with target.open("rb") as f:
                f.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = f.read(min(64 * 1024, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                    yield chunk

        return StreamingResponse(
            part_iter(),
            status_code=206,
            media_type=mime,
            headers={
                "Content-Length": str(length),
                "Content-Range": f"bytes {start}-{end}/{file_size}",
                "Accept-Ranges": "bytes",
                # Same reasoning as the whole-file branch above — uploads
                # are auth-gated, so shared caches must not store them.
                "Cache-Control": "private, max-age=3600",
            },
        )

    # Keep the StaticFiles mount as a fallback (Starlette routes the GET
    # above before this catches; the mount still works for HEAD probes and
    # for any path the route doesn't claim).
    app.mount(
        f"{api_prefix}/uploads",
        StaticFiles(directory=str(UPLOADS_DIR)),
        name="uploads",
    )

    return app


app = create_app()


# ── GENERATED by scaler_rl_env_generator (multi-rl suite mode) — hub contract, shared by every suite ──
# Hub wiring: webhook router + hub registration. Standalone-safe (no-ops when
# CONTROL_HUB_URL is empty). Appended so the existing app setup above is never
# modified. Registration runs in a daemon thread (not a FastAPI startup hook —
# on_event/add_event_handler were removed in newer FastAPI/Starlette).
from app.api import webhook as _hub_webhook  # noqa: E402
from app.services.hub_sync import start_hub_registration as _start_hub_registration  # noqa: E402

app.include_router(_hub_webhook.router, prefix="/api")
_start_hub_registration()
