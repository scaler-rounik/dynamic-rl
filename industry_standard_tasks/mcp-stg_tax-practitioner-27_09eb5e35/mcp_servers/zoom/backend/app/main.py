"""FastAPI application factory and setup."""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.datetime_override import apply_datetime_override

# Freeze datetime.utcnow() if current_date is configured in app.config.
apply_datetime_override(settings.current_date)

from app.api.router import api_router  # noqa: E402
from app.db.session import init_db  # noqa: E402
from app.middleware.basic_auth import basic_auth_middleware  # noqa: E402

# Configure logging to use uvicorn's logger
logger = logging.getLogger("uvicorn")

# Path to backend static files
BACKEND_ROOT = Path(__file__).parent.parent
STATIC_DIR = BACKEND_ROOT / "static"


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
    async def log_requests(request: Request, call_next):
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

    return app


app = create_app()
