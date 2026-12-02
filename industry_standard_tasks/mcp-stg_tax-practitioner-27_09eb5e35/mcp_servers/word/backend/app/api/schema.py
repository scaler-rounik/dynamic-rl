"""Schema API.

Endpoint to return the database schema (tables, columns, types) without any row data.
"""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter

from app.services.state_service import get_schema_impl

router = APIRouter(prefix="/schema", tags=["Schema"], include_in_schema=True)


@router.get(
    "",
    summary="Get database schema",
    description="Returns the complete database schema with table and column information. No row data is included.",
)
async def get_schema() -> Dict[str, Any]:
    """Return the database schema (tables, columns, types) without any row data."""
    return await get_schema_impl()
