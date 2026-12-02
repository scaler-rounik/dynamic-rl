"""Path-based Basic Auth middleware for protecting sensitive API routes."""

from __future__ import annotations

import base64
import secrets
from typing import Awaitable, Callable

from fastapi import Request, Response
from starlette.responses import JSONResponse

from app.config import settings

# Paths that require authentication when BASIC_AUTH_ENABLED is true
PROTECTED_PATHS: list[str] = [
    "/api/state", "/api/v2/state", "/api/schema",
    "/api/seed",
    "/api/sql",
    "/api/grade",
    "/api/docs",
    "/api/redoc",
    "/api/openapi.json",
    "/api/dbchangelog",
]


def _is_protected_path(path: str) -> bool:
    """Check if the request path should be protected."""
    for protected in PROTECTED_PATHS:
        if path == protected or path.startswith(protected + "/"):
            return True
    return False


def _validate_basic_auth(auth_header: str) -> bool:
    """Validate Basic Auth header against configured auth key or valid keys set."""
    if not auth_header.startswith("Basic "):
        return False

    try:
        encoded_credentials = auth_header[6:]  # Remove "Basic " prefix
        # Validate it's valid base64
        base64.b64decode(encoded_credentials, validate=True)

        # Check against valid keys from config
        for valid_key in settings.valid_auth_keys:
            if secrets.compare_digest(encoded_credentials, valid_key):
                return True

        # Compare against AUTH_KEY from environment using constant-time comparison
        if settings.auth_key:
            return secrets.compare_digest(encoded_credentials, settings.auth_key)
        return False
    except Exception:
        return False


async def basic_auth_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """
    Middleware that protects sensitive paths with Basic Auth.

    Behavior:
    - If BASIC_AUTH_ENABLED is false, all requests pass through
    - If AUTH_KEY matches the Authorization header's base64 value, bypass auth
    - Otherwise, require valid Authorization: Basic <base64> header
    - Returns 401 with WWW-Authenticate header on failure
    """
    # Skip protection if basic auth is disabled
    if not settings.basic_auth_enabled:
        return await call_next(request)

    # Only protect specific paths
    if not _is_protected_path(request.url.path):
        return await call_next(request)

    # Check for Authorization header
    auth_header = request.headers.get("Authorization", "")

    # Check if AUTH_KEY is provided as a query parameter (for browser access)
    auth_key_param = request.query_params.get("auth_key", "")
    if auth_key_param:
        # Check against valid keys from config
        for valid_key in settings.valid_auth_keys:
            if secrets.compare_digest(auth_key_param, valid_key):
                return await call_next(request)
        # Check against AUTH_KEY from environment
        if settings.auth_key and secrets.compare_digest(auth_key_param, settings.auth_key):
            return await call_next(request)

    # Validate Basic Auth header
    if auth_header and _validate_basic_auth(auth_header):
        return await call_next(request)

    # Return 401 Unauthorized
    return JSONResponse(
        status_code=401,
        content={"detail": "Authentication required"},
        headers={"WWW-Authenticate": 'Basic realm="API"'},
    )
