"""/api/schema endpoint for retrieving database schema."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter

from app.services import state_service

router = APIRouter(prefix="/schema", tags=["schema"], include_in_schema=False)


@router.get("")
async def get_schema() -> Dict[str, Any]:
    """Return the complete database schema."""
    return await state_service.get_schema_impl()
