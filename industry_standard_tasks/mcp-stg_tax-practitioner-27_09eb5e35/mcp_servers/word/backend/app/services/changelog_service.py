"""Changelog retrieval service.

Business Functionality:
- Provides unified logic for fetching and formatting changelog entries
- Used by both the /api/dbchangelog endpoint and the grader
- Ensures consistent changelog format across all consumers
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import engine


def format_author(author: str) -> str:
    """Transform 'system' author to 'System Trigger' for display."""
    if author == "system":
        return "System Trigger"
    return author


def parse_details(
    details_str: str | None,
    table_name: str | None = None,
    operation: str | None = None,
    row_id: str | None = None,
    old_data: str | None = None,
    new_data: str | None = None,
) -> Dict[str, Any] | None:
    """
    Parse changelog details from DB columns and JSON string.

    Combines separate columns (table_name, operation, rowid, old_data, new_data)
    to create the details object.

    Args:
        details_str: Legacy JSON string containing details (for backward compatibility)
        table_name: Table name from separate column
        operation: Operation type from separate column (INSERT, UPDATE, DELETE)
        row_id: Row ID from separate column
        old_data: JSON string of old values
        new_data: JSON string of new values

    Returns:
        Dict with operation, table, rowid, old_values, new_values or None
    """
    # Build details from separate columns (preferred)
    if table_name and operation:
        # Parse old_data and new_data JSON strings
        old_values = None
        new_values = None

        if old_data:
            try:
                old_values = json.loads(old_data) if isinstance(old_data, str) else old_data
            except (json.JSONDecodeError, TypeError):
                pass

        if new_data:
            try:
                new_values = json.loads(new_data) if isinstance(new_data, str) else new_data
            except (json.JSONDecodeError, TypeError):
                pass

        # Convert row_id to int
        rowid_int: int | None = None
        if row_id:
            try:
                rowid_int = int(row_id)
            except (ValueError, TypeError):
                rowid_int = 0

        return {
            "operation": operation,
            "table": table_name,
            "rowid": rowid_int,
            "old_values": old_values,
            "new_values": new_values,
        }

    # Fallback: try to parse from details JSON (legacy format)
    if not details_str:
        return None

    try:
        parsed = json.loads(details_str)
        if "operation" in parsed and "table" in parsed:
            # Get rowid and convert to int
            rowid_val = parsed.get("rowid", parsed.get("primary_key", 0))
            try:
                rowid_int = int(rowid_val)
            except (ValueError, TypeError):
                rowid_int = 0
            return {
                "operation": parsed.get("operation", ""),
                "table": parsed.get("table", ""),
                "rowid": rowid_int,
                "old_values": parsed.get("old_values", parsed.get("old_data")),
                "new_values": parsed.get("new_values", parsed.get("new_data")),
            }
        return None
    except (json.JSONDecodeError, TypeError):
        return None


def changelog_entry_to_dict(row: Dict[str, Any]) -> Dict[str, Any]:
    """
    Convert a database row to a dictionary in the API format.

    This is the single source of truth for changelog entry format.
    Used by both the API endpoint and the grader.

    Args:
        row: Database row as dict

    Returns:
        Dict matching the API response format with camelCase keys
    """
    # Get fields from row
    table_name = row.get("table_name")
    operation = row.get("operation")
    rowid = row.get("rowid")
    old_data = row.get("old_data")
    new_data = row.get("new_data")

    # Parse details - pass None for details_str since we're using separate columns
    details = parse_details(
        None,
        table_name=table_name,
        operation=operation,
        row_id=rowid,
        old_data=old_data,
        new_data=new_data,
    )

    return {
        "id": str(row.get("id", "")),
        "changeId": row.get("change_id"),
        "author": format_author(row.get("author") or "system"),
        "filename": row.get("filename"),
        "dateExecuted": row.get("date_executed"),
        "orderExecuted": row.get("order_executed"),
        "description": row.get("description"),
        "tag": row.get("tag"),
        "checksum": row.get("checksum"),
        "deploymentId": row.get("deployment_id"),
        "rollbackSql": row.get("rollback_sql"),
        "details": details,
        "liquibaseVersion": row.get("liquibase_version"),
        "contexts": row.get("contexts"),
        "labels": row.get("labels"),
        "createdAt": row.get("created_at"),
        "updatedAt": row.get("updated_at"),
    }


def get_changelog_entries(
    db: Session,
    *,
    limit: int | None = None,
    offset: int | None = None,
    order_desc: bool = False,
) -> Dict[str, Any]:
    """
    Fetch changelog entries from the database.

    Returns entries in the standard API format with changelog list and pagination.
    This is the primary function for retrieving changelog data.

    Args:
        db: Database session
        limit: Maximum number of entries to return
        offset: Number of entries to skip
        order_desc: If True, order by date descending (newest first)

    Returns:
        Dict with "changelog" list and "pagination" metadata
    """
    import logging
    logger = logging.getLogger(__name__)
    
    try:
        # Build query for counting
        count_query = text("SELECT COUNT(*) as total FROM dbchangelog")

        # Build query for fetching entries
        order_clause = "ORDER BY date_executed DESC, order_executed DESC" if order_desc else "ORDER BY date_executed ASC, order_executed ASC"

        query = f"""
            SELECT
                id, change_id, author, filename, date_executed, order_executed,
                description, tag, checksum, deployment_id, rollback_sql,
                liquibase_version, contexts, labels, created_at, updated_at,
                table_name, operation, rowid, old_data, new_data
            FROM dbchangelog
            {order_clause}
        """

        # Add pagination
        if limit is not None:
            query += f" LIMIT {limit}"
        if offset is not None:
            query += f" OFFSET {offset}"

        # Execute queries using the engine directly (matching current pattern)
        with engine.connect() as conn:
            # Get total count
            count_result = conn.execute(count_query)
            total = count_result.scalar() or 0

            # Get entries
            result = conn.execute(text(query))
            rows = result.mappings().all()

        # Convert to response format
        changelog = [changelog_entry_to_dict(dict(row)) for row in rows]
        
        logger.info(f"get_changelog_entries: fetched {len(changelog)} entries (total: {total})")

        return {
            "changelog": changelog,
            "pagination": {
                "total": total,
                "limit": limit,
                "offset": offset or 0,
            }
        }
    except Exception as e:
        # Log the error for debugging
        logger.error(f"get_changelog_entries failed: {type(e).__name__}: {e}")
        # Return empty changelog on error - allows graceful degradation
        return {
            "changelog": [],
            "pagination": {
                "total": 0,
                "limit": limit,
                "offset": offset or 0,
            }
        }


__all__ = [
    "format_author",
    "parse_details",
    "changelog_entry_to_dict",
    "get_changelog_entries",
]
