"""Health check endpoints."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Response, status
from sqlalchemy import text

from app.config import settings
from app.db.session import SessionLocal

router = APIRouter(prefix="/health", tags=["health"], include_in_schema=False)


@router.get("", summary="Return service health status (no trailing slash).")
@router.get("/", summary="Return service health status.")
async def health(response: Response) -> dict[str, str | None]:
    """Enhanced health check endpoint with database connectivity check."""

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

