"""Seed data router for serving JSON seed files."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException

# Seed data directory location
SEED_DATA_DIR = Path(__file__).resolve().parents[1] / "seed_data"

router = APIRouter(prefix="/seed", tags=["seed"])


@router.get("/{filename}", summary="Get seed data JSON file")
async def get_seed_file(filename: str) -> dict:
    """
    Retrieve a JSON seed data file by filename.

    Args:
        filename: The name of the JSON file to retrieve (must end with .json)

    Returns:
        The parsed JSON content of the seed file

    Raises:
        HTTPException 400: If filename doesn't end with .json
        HTTPException 404: If the seed file doesn't exist
        HTTPException 500: If the file cannot be parsed as JSON
    """
    # Validate filename ends with .json
    if not filename.endswith(".json"):
        raise HTTPException(
            status_code=400,
            detail="Filename must end with .json",
        )

    # Prevent path traversal attacks
    try:
        # Resolve the full path and ensure it's within seed_data directory
        file_path = (SEED_DATA_DIR / filename).resolve()
        file_path.relative_to(SEED_DATA_DIR.resolve())
    except ValueError as e:
        raise HTTPException(
            status_code=400,
            detail="Invalid filename - path traversal not allowed",
        ) from e

    # Check if file exists
    if not file_path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Seed file '{filename}' not found",
        )

    # Read and parse JSON
    try:
        content = file_path.read_text(encoding="utf-8")
        return json.loads(content)
    except json.JSONDecodeError as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to parse seed file as JSON: {e}",
        ) from e
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to read seed file: {e}",
        ) from e


@router.get("/", summary="List available seed files")
async def list_seed_files() -> dict[str, list[str]]:
    """
    List all available seed data files.

    Returns:
        A dictionary with a list of available seed filenames
    """
    if not SEED_DATA_DIR.exists():
        return {"files": []}

    files = [f.name for f in SEED_DATA_DIR.glob("*.json") if f.is_file()]
    return {"files": sorted(files)}
