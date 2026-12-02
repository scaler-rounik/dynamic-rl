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

    status: str = Field(..., example="healthy", description="Service health status")
    timestamp: str = Field(..., example="2024-12-15T10:30:00Z", description="ISO timestamp")
    service: str = Field(..., example="ramp-clone", description="Service name")
    database: str = Field(..., example="connected", description="Database connection status")
    environment: str = Field(..., example="development", description="Environment name")
    error: Optional[str] = Field(None, example=None, description="Error message if unhealthy")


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
            status="unhealthy",
            timestamp=timestamp,
            service=service_name,
            database="disconnected",
            environment=environment,
            error=str(exc),
        )


@router.get("", summary="Return service health status (no trailing slash).", response_model=HealthResponse)
async def health_no_slash(response: Response) -> HealthResponse:
    """Health check endpoint without trailing slash - returns 200 directly to avoid 307 redirect."""
    return await _get_health_status(response)


@router.get("/", summary="Return service health status.", response_model=HealthResponse)
async def health(response: Response) -> HealthResponse:
    """Enhanced health check endpoint with database connectivity check."""
    return await _get_health_status(response)


@status_router.get("/", summary="Return service status (alias for health).", response_model=HealthResponse)
async def status_check(response: Response) -> HealthResponse:
    """Status endpoint - returns same as health check."""
    return await _get_health_status(response)

