"""FastAPI application factory and setup."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.datetime_override import apply_datetime_override

# Freeze datetime.utcnow() when a reference timestamp is configured in config.yaml
# (apps.<app>.reference_current_timestamp), surfaced as settings.current_date. Must
# run before the route modules import datetime.
apply_datetime_override(settings.current_date)

from app.api.router import api_router  # noqa: E402
from app.db.session import init_db  # noqa: E402
from app.middleware import basic_auth_middleware  # noqa: E402

# OpenAPI Tags metadata for documentation organization
OPENAPI_TAGS = [
    {
        "name": "authentication",
        "description": "User authentication endpoints. Login and session management.",
    },
    {
        "name": "users",
        "description": "User management operations. Create, read, update, and delete users.",
    },
    {
        "name": "documents",
        "description": "Document management. CRUD operations, settings, export, and sharing.",
    },
    {
        "name": "blocks",
        "description": "Document content blocks. Paragraphs, headings, lists, and other content elements.",
    },
    {
        "name": "comments",
        "description": "Document comments and annotations. Threaded discussions on document content.",
    },
    {
        "name": "folders",
        "description": "Folder management for organizing documents into hierarchical structures.",
    },
    {
        "name": "document-shares",
        "description": "Document sharing with other users. Permission management.",
    },
    {
        "name": "document-links",
        "description": "Shareable document links. Public/private link generation and management.",
    },
    {
        "name": "document-versions",
        "description": "Document version history. Track changes and restore previous versions.",
    },
    {
        "name": "bookmarks",
        "description": "Document bookmarks. Named references to locations within documents.",
    },
    {
        "name": "export",
        "description": "Document export to various formats (PDF, DOCX, HTML).",
    },
    {
        "name": "import",
        "description": "Import documents from various formats.",
    },
    {
        "name": "state",
        "description": "Database state management. Export and restore complete database snapshots.",
    },
    {
        "name": "state-v2",
        "description": "Database state management (v2 API). Same as /state with versioned endpoint.",
    },
    {
        "name": "sql",
        "description": "Direct SQL query execution. **Admin only** - use with caution.",
    },
    {
        "name": "dbchangelog",
        "description": "Database change audit log. Track all database modifications.",
    },
    {
        "name": "seed",
        "description": "Seed data endpoints. Serve JSON seed files for database initialization.",
    },
    {
        "name": "health",
        "description": "Health check endpoints. Service status and database connectivity.",
    },
    {
        "name": "status",
        "description": "Service status endpoint. Alias for health check.",
    },
    {
        "name": "grade",
        "description": "Grading system endpoints for RL environment evaluation.",
    },
]


API_DESCRIPTION = """
# MS Word Backend API

A comprehensive RESTful API for building collaborative document editing applications,
similar to Microsoft Word or Google Docs.

## Features

### Document Management
- Create, read, update, and delete documents
- Organize documents in folders
- Soft delete with restore capability
- Document duplication and templates

### Rich Text Editing
- Block-based content structure (paragraphs, headings, lists, tables)
- TipTap/ProseMirror compatible JSON format
- Version history and change tracking

### Collaboration
- Document sharing with permission levels (view, edit, admin)
- Shareable links with optional expiration
- Comments and threaded discussions
- @mentions in comments

### Page Layout
- Configurable page size and margins
- Portrait/landscape orientation
- Multi-column layouts
- Headers and footers with page-specific content
- Page borders and background colors

## Authentication

Sensitive endpoints are protected with Basic Auth. Include credentials in requests:

```bash
curl -u username:password http://localhost:8000/api/protected-endpoint
```

Or use the `auth_key` query parameter for browser access:
```
http://localhost:8000/api/docs?auth_key=<base64-credentials>
```

## Rate Limiting

No rate limiting is currently enforced. Implement appropriate limits for production.

## Error Handling

All endpoints return consistent error responses:

```json
{
  "detail": "Error message describing what went wrong"
}
```

Common HTTP status codes:
- `200` - Success
- `201` - Created
- `400` - Bad Request (validation error)
- `401` - Unauthorized (authentication required)
- `404` - Not Found
- `500` - Internal Server Error
"""


def create_app() -> FastAPI:
    """Instantiate and configure the FastAPI application."""

    init_db()

    app = FastAPI(
        title="MS Word Backend API",
        description=API_DESCRIPTION,
        version="1.0.0",
        servers=[
            {"url": "/", "description": "Current server (relative)"},
            {"url": "http://localhost:8000", "description": "Local development (port 8000)"},
            {"url": "http://localhost:8888", "description": "Docker development (port 8888)"},
            {"url": "http://localhost", "description": "Docker production (port 80)"},
        ],
        openapi_tags=OPENAPI_TAGS,
        contact={
            "name": "API Support",
            "email": "support@example.com",
        },
        license_info={
            "name": "MIT",
            "url": "https://opensource.org/licenses/MIT",
        },
        # Disable default docs - we'll create custom ones that handle auth
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )

    # Custom docs endpoint that passes auth_key to openapi.json
    @app.get("/api/docs", include_in_schema=False)
    async def custom_swagger_ui(request: Request) -> HTMLResponse:
        """Swagger UI that passes auth_key to OpenAPI spec."""
        auth_key = request.query_params.get("auth_key", "")
        openapi_url = f"/api/openapi.json?auth_key={auth_key}" if auth_key else "/api/openapi.json"
        return get_swagger_ui_html(
            openapi_url=openapi_url,
            title=f"{app.title} - Swagger UI",
            swagger_js_url="/static/swagger-ui-bundle.js",
            swagger_css_url="/static/swagger-ui.css",
            swagger_favicon_url="/static/favicon.ico",
        )

    @app.get("/api/redoc", include_in_schema=False)
    async def custom_redoc(request: Request) -> HTMLResponse:
        """ReDoc that passes auth_key to OpenAPI spec."""
        auth_key = request.query_params.get("auth_key", "")
        openapi_url = f"/api/openapi.json?auth_key={auth_key}" if auth_key else "/api/openapi.json"
        return get_redoc_html(
            openapi_url=openapi_url,
            title=f"{app.title} - ReDoc",
            redoc_js_url="/static/redoc.standalone.js",
            redoc_favicon_url="/static/favicon.ico",
            with_google_fonts=False,
        )

    # Mount static files for offline support (ReDoc JS, etc.)
    static_dir = Path(__file__).parent / "static"
    if static_dir.exists():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    # Register Basic Auth middleware for protected paths
    app.middleware("http")(basic_auth_middleware)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allow_origins,
        allow_methods=["*"],
        allow_headers=["*"],
        allow_credentials=True,
    )

    app.include_router(api_router, prefix=settings.api_prefix)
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
