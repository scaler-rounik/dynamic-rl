"""Database changelog endpoint for RL environment audit logging."""

from typing import Any

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import text

from app.db.session import engine

router = APIRouter(prefix="/dbchangelog", tags=["dbchangelog"])


class ChangeLogEntry(BaseModel):
    """Model for a single changelog entry."""

    id: int
    table_name: str
    operation: str
    old_data: str | None
    new_data: str | None
    changed_at: str


class ChangeLogResponse(BaseModel):
    """Response model for changelog queries."""

    success: bool
    changelog: list[dict[str, Any]] = []
    data: list[dict[str, Any]] = []
    error: str | None = None


@router.get("", response_model=ChangeLogResponse)
async def get_changelog(
    table_name: str | None = Query(None, description="Filter by table name"),
    operation: str | None = Query(None, description="Filter by operation (INSERT, UPDATE, DELETE)"),
    limit: int = Query(100, ge=1, le=1000, description="Maximum number of entries to return"),
    offset: int = Query(0, ge=0, description="Number of entries to skip"),
) -> ChangeLogResponse:
    """
    Get database changelog entries.

    Returns audit log of all database changes tracked by triggers.
    Supports filtering by table_name and operation type.
    """
    try:
        # Build query with optional filters
        query = "SELECT id, table_name, operation, old_data, new_data, changed_at FROM dbchangelog"
        conditions = []
        params = {}

        if table_name:
            conditions.append("table_name = :table_name")
            params["table_name"] = table_name

        if operation:
            conditions.append("operation = :operation")
            params["operation"] = operation.upper()

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        query += " ORDER BY changed_at DESC, id DESC"
        query += f" LIMIT {limit} OFFSET {offset}"

        with engine.connect() as conn:
            result = conn.execute(text(query), params)
            rows = result.fetchall()
            columns = result.keys()
            data = [dict(zip(columns, row, strict=False)) for row in rows]

            return ChangeLogResponse(success=True, changelog=data, data=data)

    except Exception as e:
        error_msg = str(e)
        # Check if table doesn't exist
        if "no such table" in error_msg.lower():
            return ChangeLogResponse(
                success=False,
                error="dbchangelog table not found. Please run the migration to create it."
            )
        return ChangeLogResponse(success=False, error=error_msg)
