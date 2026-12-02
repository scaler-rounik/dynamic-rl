"""Schema API route.

Returns the database state schema describing tables and their columns.
The grader uses this endpoint to discover which tables/columns are expected.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict

from fastapi import APIRouter, HTTPException

logger = logging.getLogger(__name__)

BACKEND_ROOT = Path(__file__).resolve().parents[2]
STATE_SCHEMA_PATH = BACKEND_ROOT / "data" / "state_schema.json"

router = APIRouter(prefix="/schema", tags=["schema"])


@router.get("")
async def get_schema() -> Dict[str, Any]:
    """Return the persisted state schema.

    The schema mirrors the SQLite database structure (table_name -> list of columns)
    and is consumed by the grader to validate exported state payloads.

    The grader expects a top-level `schema` key; the underlying file uses `state`
    historically, so we expose both for backwards compatibility.
    """
    try:
        raw = json.loads(STATE_SCHEMA_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        logger.exception("State schema file not found at %s", STATE_SCHEMA_PATH)
        raise HTTPException(status_code=500, detail="State schema file not found")
    except json.JSONDecodeError:
        logger.exception("Invalid state schema JSON at %s", STATE_SCHEMA_PATH)
        raise HTTPException(status_code=500, detail="Invalid state schema JSON")

    schema_body = raw.get("schema") if isinstance(raw, dict) else None
    if not isinstance(schema_body, dict):
        schema_body = raw.get("state") if isinstance(raw, dict) else None
    if not isinstance(schema_body, dict):
        schema_body = raw if isinstance(raw, dict) else {}

    return {"schema": schema_body, "state": schema_body}
