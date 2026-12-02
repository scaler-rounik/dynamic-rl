"""Seed endpoint for retrieving pre-configured state data from JSON files.

This endpoint serves pre-saved state data from JSON files stored in the seed_data directory.
It's used for initializing the application with predefined states or test data.

Business Functionality:
- Provides access to pre-configured application state snapshots
- For Salesforce, supports seed_service_cloud.json and seed_sales_cloud.json
- For SAP, supports state.json and other custom seed files
- Enables quick environment setup and testing scenarios
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/seed", tags=["seed"])

# Directory where seed JSON files are stored
SEED_DATA_DIR = Path(__file__).resolve().parents[1] / "seed_data"


@router.get(
    "/{filename}",
    summary="Get seed data from a JSON file",
    description="""
    Retrieves pre-saved state data from a JSON file.

    This endpoint serves pre-configured application states for environment initialization.

    **Supported files:**
    - `state.json` - Complete SAP CRM state snapshot from /api/v2/state
    - `seed_service_cloud.json` - Salesforce Service Cloud seed data
    - `seed_sales_cloud.json` - Salesforce Sales Cloud seed data
    - Any custom `.json` file placed in the seed_data directory

    **Security:**
    - Path traversal protection ensures files are read only from seed_data directory
    - Only `.json` files are allowed
    """,
    responses={
        200: {
            "description": "Successfully retrieved seed data",
            "content": {
                "application/json": {
                    "example": {"schema": [], "state": {"accounts": [], "contacts": []}}
                }
            },
        },
        400: {
            "description": "Invalid filename (must end with .json) or invalid path",
            "content": {
                "application/json": {"example": {"detail": "Filename must end with .json"}}
            },
        },
        404: {
            "description": "Seed data file not found",
            "content": {
                "application/json": {
                    "example": {"detail": "Seed data file 'unknown.json' not found"}
                }
            },
        },
        500: {
            "description": "Server error reading or parsing the file",
            "content": {
                "application/json": {
                    "example": {"detail": "Failed to parse JSON file 'invalid.json'"}
                }
            },
        },
    },
)
async def get_seed_data(filename: str) -> dict[str, Any]:
    """
    Get seed data from a JSON file.

    This endpoint serves pre-saved state data from JSON files.
    For example:
    - /api/seed/state.json returns the pre-saved state.json
    - /api/seed/seed_service_cloud.json returns Salesforce Service Cloud data
    - /api/seed/seed_sales_cloud.json returns Salesforce Sales Cloud data

    Args:
        filename: The name of the JSON file to retrieve (e.g., "state.json").
                  Must end with .json extension.

    Returns:
        Dict containing the state data from the JSON file.

    Raises:
        HTTPException: 400 if filename doesn't end with .json or path is invalid
        HTTPException: 404 if the file doesn't exist
        HTTPException: 500 if file cannot be read or parsed
    """
    # Validate filename ends with .json
    if not filename.endswith(".json"):
        raise HTTPException(status_code=400, detail="Filename must end with .json")

    # Construct the full file path
    file_path = SEED_DATA_DIR / filename

    # Security check: ensure file is within seed data directory (prevent path traversal)
    try:
        file_path.resolve().relative_to(SEED_DATA_DIR.resolve())
    except ValueError as e:
        raise HTTPException(status_code=400, detail="Invalid file path") from e

    # Check if file exists
    if not file_path.exists():
        raise HTTPException(status_code=404, detail=f"Seed data file '{filename}' not found")

    # Read and return the JSON file
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise HTTPException(status_code=500, detail=f"Failed to parse JSON file '{filename}'") from e
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"Failed to read file '{filename}'") from e

    if not isinstance(data, dict):
        raise HTTPException(
            status_code=500,
            detail=f"Seed data file '{filename}' must contain a top-level JSON object",
        )
    return data


__all__ = ["router"]
