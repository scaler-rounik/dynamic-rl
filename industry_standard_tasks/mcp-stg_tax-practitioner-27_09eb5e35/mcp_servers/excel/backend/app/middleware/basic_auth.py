"""Basic auth gate for the protected API paths, from config.yaml `basic_auth`.

`basic_auth.enabled` and `basic_auth.keys` were read into settings but nothing
enforced them, so /api/sql, /api/grade and /api/dbchangelog answered anyone.
Health and state stay public: the hub reads /api/state without credentials.
"""

from __future__ import annotations

import secrets
from typing import Callable

from fastapi import Request, Response, status

from app.config import get_settings

PROTECTED_PATHS = (
    "/api/state", "/api/v2/state", "/api/schema",
    "/api/grade",
    "/api/sql",
    "/api/dbchangelog",
    "/api/seed",
    "/api/docs",
    "/api/redoc",
    "/api/openapi.json",
)


def _unauthorized(message: str) -> Response:
    return Response(
        status_code=status.HTTP_401_UNAUTHORIZED,
        headers={"WWW-Authenticate": 'Basic realm="API"'},
        content=message,
    )


async def basic_auth_middleware(request: Request, call_next: Callable) -> Response:
    """Require a valid Basic credential on PROTECTED_PATHS when auth is enabled."""
    settings = get_settings()
    if not settings.basic_auth_enabled or not request.url.path.startswith(PROTECTED_PATHS):
        return await call_next(request)

    header = request.headers.get("Authorization", "")
    if not header.startswith("Basic "):
        return _unauthorized("Authentication required")
    supplied = header[len("Basic "):].strip()
    if not any(secrets.compare_digest(supplied, key) for key in settings.auth_keys):
        return _unauthorized("Invalid credentials")
    return await call_next(request)


__all__ = ["basic_auth_middleware"]
