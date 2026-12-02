"""Basic auth middleware for path-based protection.

This middleware provides HTTP Basic Authentication for protected API endpoints.
It supports both environment variable bypass (AUTH_KEY) and standard Basic Auth headers.

Business Functionality:
- Protects sensitive endpoints: /api/grade, /api/sql, /api/dbchangelog, /api/seed, /api/state
- Supports AUTH_KEY environment variable for automated/CI access
- Uses constant-time comparison to prevent timing attacks
- Returns proper WWW-Authenticate headers for browser auth prompts
"""

from __future__ import annotations

import secrets
from typing import Awaitable, Callable

from fastapi import Request, Response, status

from app.config import get_settings

# Protected endpoints that require basic authentication
# These require auth: /api/docs, /api/redoc, /api/openapi.json, /api/grade, /api/seed
# STG keeps health/status public; harness state routes require authentication.
PROTECTED_PATHS = [
    "/api/state", "/api/v2/state", "/api/schema",
    "/api/grade",
    "/api/sql",
    "/api/dbchangelog",
    "/api/seed",
    "/api/docs",
    "/api/redoc",
    "/api/openapi.json",
]


async def basic_auth_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """
    Middleware to protect specific paths with basic authentication.

    This middleware checks if the request path matches any protected paths.
    It first checks if AUTH_KEY env var is set and matches valid keys (bypass).
    Otherwise, it verifies the Authorization header contains valid credentials.

    Authentication Flow:
    1. Check if basic_auth_enabled is True (skip if disabled)
    2. Check if request path matches any PROTECTED_PATHS
    3. If AUTH_KEY env var is set and valid, allow access (bypass)
    4. Otherwise, require valid Basic Auth header

    Args:
        request: The incoming FastAPI request object containing headers and path
        call_next: The next middleware or route handler in the chain

    Returns:
        Response from the next handler if authenticated, or 401 Unauthorized response
        with WWW-Authenticate header if authentication fails

    Security:
        - Uses secrets.compare_digest for constant-time comparison
        - Prevents timing attacks on credential validation
        - Returns generic error messages to avoid information leakage
    """
    settings = get_settings()

    # Skip if basic auth is disabled
    if not settings.basic_auth_enabled:
        return await call_next(request)

    # Check if path needs protection
    path = request.url.path
    needs_protection = any(path.startswith(protected_path) for protected_path in PROTECTED_PATHS)

    if not needs_protection:
        return await call_next(request)

    # Check if AUTH_KEY environment variable is set and valid (bypass basic auth)
    if settings.auth_key and settings.auth_keys:
        is_valid_auth_key = any(
            secrets.compare_digest(settings.auth_key, valid_key) for valid_key in settings.auth_keys
        )
        if is_valid_auth_key:
            # AUTH_KEY matches, bypass basic auth prompt
            return await call_next(request)

    # No valid AUTH_KEY, require basic authentication
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Basic "):
        return Response(
            status_code=status.HTTP_401_UNAUTHORIZED,
            headers={"WWW-Authenticate": 'Basic realm="API"'},
            content="Authentication required",
        )

    try:
        # Extract base64 credentials from header
        # Format: "Basic <base64_encoded_credentials>"
        encoded_credentials = auth_header.replace("Basic ", "").strip()

        # Verify credentials against valid keys using constant-time comparison
        # This prevents timing attacks
        is_valid = any(
            secrets.compare_digest(encoded_credentials, valid_key) for valid_key in settings.auth_keys
        )

        if not is_valid:
            return Response(
                status_code=status.HTTP_401_UNAUTHORIZED,
                headers={"WWW-Authenticate": 'Basic realm="API"'},
                content="Invalid credentials",
            )

    except Exception:
        return Response(
            status_code=status.HTTP_401_UNAUTHORIZED,
            headers={"WWW-Authenticate": 'Basic realm="API"'},
            content="Invalid authorization header",
        )

    # Authentication successful, continue to next handler
    return await call_next(request)


__all__ = ["basic_auth_middleware"]
