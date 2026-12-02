"""Receive sync events from the central hub."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

logger = logging.getLogger("excel.sync")

router = APIRouter(prefix="/sync", tags=["sync"])


class SyncEvent(BaseModel):
    source_app: str
    event_type: str
    entity_id: str
    data: dict[str, Any]


@router.post("/event", status_code=200)
def receive_sync_event(body: SyncEvent) -> dict[str, str]:
    """Hub delivers inter-app sync events here."""
    logger.info("sync event received: %s/%s entity=%s", body.source_app, body.event_type, body.entity_id)
    return {"status": "ok"}
