"""Health check endpoints."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Response, status
from sqlalchemy import text

from app.config import settings
from app.db.session import SessionLocal

router = APIRouter(prefix="/health", tags=["health"])


def _health_check(response: Response) -> dict[str, str | None]:
    """Shared health check logic with database connectivity check."""
    service_name = settings.project_name.lower().replace(" ", "-")
    timestamp = datetime.utcnow().isoformat() + "Z"
    environment = settings.environment

    try:
        db = SessionLocal()
        try:
            db.execute(text("SELECT 1"))
            db_status = "connected"
        finally:
            db.close()

        return {
            "status": "healthy",
            "timestamp": timestamp,
            "service": service_name,
            "database": db_status,
            "environment": environment,
            "error": None,
        }
    except Exception as exc:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "unhealthy",
            "timestamp": timestamp,
            "service": service_name,
            "database": "disconnected",
            "environment": environment,
            "error": str(exc),
        }


@router.get("", summary="Return service health status.")
async def health(response: Response) -> dict[str, str | None]:
    """Health check endpoint with database connectivity check."""
    return _health_check(response)


@router.get("/status", summary="Return service health status (alias).")
async def health_status(response: Response) -> dict[str, str | None]:
    """Health check endpoint (alias for /)."""
    return _health_check(response)


@router.get("/config", summary="Return application configuration.")
async def get_config() -> dict[str, int | str]:
    """Return public application configuration values."""
    return {
        "default_user_id": settings.default_user_id,
        "project_name": settings.project_name,
    }
