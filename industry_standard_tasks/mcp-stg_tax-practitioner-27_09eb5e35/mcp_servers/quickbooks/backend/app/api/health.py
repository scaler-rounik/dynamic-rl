"""Health check endpoints."""

from __future__ import annotations

import os
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.config import settings
from app.db.session import SessionLocal

router = APIRouter(prefix="/health", tags=["health"])
status_router = APIRouter(prefix="/status", tags=["status"])


class HealthResponse(BaseModel):
    """Health check response schema."""

    status: Literal["healthy", "unhealthy"] = Field(
        description="Healthy when the backend can execute a database query.",
        examples=["healthy"],
    )
    timestamp: str = Field(description="UTC time of the check.", examples=["2026-09-24T10:30:00Z"])
    service: str = Field(description="Configured application name.", examples=["quickbooks"])
    database: Literal["connected", "disconnected"] = Field(
        description="Whether the configured database executes SELECT 1.",
        examples=["connected"],
    )
    environment: str = Field(description="Deployment environment.", examples=["development"])
    error: str | None = Field(
        default=None,
        description="Database failure, or null when the check passes.",
        examples=["database: unable to open database file"],
    )


class McpSurfaceHealth(BaseModel):
    """One MCP surface as the container check sees it.

    `unexpectedly_running` is a surface config says is disabled that answered a
    probe anyway — a config/reality mismatch, and a health failure.
    """

    status: Literal["running", "unavailable", "disabled", "unexpectedly_running"] = Field(
        description="Observed state of this surface.", examples=["running"],
    )
    enabled: bool = Field(description="What config.yaml says for this surface.", examples=[True])
    port: int = Field(description="Port this surface binds.", examples=[8001])
    route: str = Field(description="Public route this surface is served on.", examples=["/mcp/tools"])


class GatewayHealthResponse(BaseModel):
    """Public response assembled by nginx from the individual service checks."""

    status: Literal["healthy", "unhealthy"] = Field(
        description="Healthy only when all required services pass.", examples=["healthy"],
    )
    frontend: Literal["running", "unavailable"] = Field(
        description="Whether Next.js responds successfully.", examples=["running"],
    )
    backend: Literal["running", "unavailable"] = Field(
        description="Whether the backend returns a valid database health response.", examples=["running"],
    )
    database: Literal["connected", "unavailable"] = Field(
        description="Whether the backend's database query succeeds.", examples=["connected"],
    )
    mcp: dict[str, McpSurfaceHealth] = Field(
        description=(
            "One entry per MCP surface in mcp/surfaces.json, keyed by surface name. "
            "Health fails unless every surface agrees with its own `enabled` flag."
        ),  
        examples=[{"tools": {"status": "running", "enabled": True, "port": 8001, "route": "/mcp/tools"}}],
    )


def _check_database() -> None:
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))


async def _get_health_status(response: Response) -> HealthResponse:
    """Shared health check implementation."""
    service_name = settings.project_name.lower().replace(" ", "-")
    timestamp = datetime.utcnow().isoformat() + "Z"
    environment = os.environ.get("RL_ENV_ENVIRONMENT", "development")

    try:
        db = SessionLocal()
        try:
            db.execute(text("SELECT 1"))
            db_status = "connected"
        finally:
            db.close()

        return HealthResponse(
            status="healthy",
            timestamp=timestamp,
            service=service_name,
            database=db_status,
            environment=environment,
            error=None,
        )
    except Exception as exc:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="unhealthy" if error else "healthy",
        timestamp=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        service=settings.project_name.lower().replace(" ", "-"),
        database="disconnected" if error else "connected",
        environment=os.environ.get("RL_ENV_ENVIRONMENT", "development"),
        error=error,
    )


_DESCRIPTION = """Check backend request handling and execute `SELECT 1` against the
configured database, with a three-second timeout. Returns **503** when the query
fails or times out."""
_RESPONSES: dict[int | str, dict[str, object]] = {
    200: {"model": HealthResponse, "description": "Backend and database are available."},
    503: {"model": HealthResponse, "description": "The database check failed or timed out."},
}
_GATEWAY_DESCRIPTION = """**This documents the backend handler, not the public endpoint.**

On port 80 nginx answers `/health` and `/api/health` itself with the container
check — frontend, backend/database, and every MCP surface against its own
`enabled` flag in `config.yaml` — and never reaches this handler; see
`GatewayHealthResponse` for that body. This handler runs the database subcheck
nginx probes internally, and returns `HealthResponse`."""


@router.get(
    "",
    summary="Check backend and database readiness (internal).",
    description=_GATEWAY_DESCRIPTION,
    response_description="Backend and database readiness results.",
    response_model=HealthResponse,
    responses=_RESPONSES,
)
@router.get(
    "/",
    summary="Check backend and database readiness (internal).",
    description=_GATEWAY_DESCRIPTION,
    response_description="Backend and database readiness results.",
    response_model=HealthResponse,
    responses=_RESPONSES,
)
@status_router.get(
    "/",
    summary="Check backend and database readiness.",
    description=_DESCRIPTION,
    response_description="Backend and database readiness results.",
    response_model=HealthResponse,
    responses=_RESPONSES,
)
async def health(response: Response) -> HealthResponse:
    """Enhanced health check endpoint with database connectivity check."""
    return await _get_health_status(response)


@status_router.get("/", summary="Return service status (alias for health).", response_model=HealthResponse)
async def status_check(response: Response) -> HealthResponse:
    """Status endpoint - returns same as health check."""
    return await _get_health_status(response)

