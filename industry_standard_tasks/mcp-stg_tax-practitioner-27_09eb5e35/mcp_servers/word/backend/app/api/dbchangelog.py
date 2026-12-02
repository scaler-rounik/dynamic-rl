"""Database changelog endpoint for RL environment audit logging.

Returns data in the specified format with nested details object containing
operation, table, rowid, and old_values/new_values for INSERT/UPDATE/DELETE.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.db.session import engine

router = APIRouter(prefix="/dbchangelog", tags=["dbchangelog"])


class ChangelogDetails(BaseModel):
    """Nested details object for changelog entries."""

    operation: str
    table: str
    rowid: int | None = None
    old_values: dict[str, Any] | None = None
    new_values: dict[str, Any] | None = None


class ChangelogEntry(BaseModel):
    """Model for a single changelog entry matching the specification."""

    id: str
    changeId: str | None = None
    author: str | None = None
    filename: str | None = None
    dateExecuted: str | None = None
    orderExecuted: int | None = None
    description: str | None = None
    tag: str | None = None
    checksum: str | None = None
    deploymentId: str | None = None
    rollbackSql: str | None = None
    liquibaseVersion: str | None = None
    contexts: str | None = None
    labels: str | None = None
    createdAt: str | None = None
    updatedAt: str | None = None
    details: ChangelogDetails


class PaginationInfo(BaseModel):
    """Pagination metadata."""

    total: int
    limit: int | None = None
    offset: int


class ChangelogResponse(BaseModel):
    """Response model for changelog queries - matches specification."""

    changelog: list[ChangelogEntry]
    pagination: PaginationInfo


class ChangeLogStatsResponse(BaseModel):
    """Response model for changelog statistics."""

    success: bool
    statistics: dict[str, Any] | None = None
    error: str | None = None


class CreateChangeLogRequest(BaseModel):
    """Request model for creating a changelog entry."""

    table_name: str = Field(..., description="Name of the table that changed")
    operation: str = Field(..., description="Operation type: INSERT, UPDATE, DELETE")
    rowid: str | None = Field(None, description="Row identifier")
    old_data: dict[str, Any] | None = Field(
        None, description="Old data (for UPDATE/DELETE)"
    )
    new_data: dict[str, Any] | None = Field(
        None, description="New data (for INSERT/UPDATE)"
    )
    author: str | None = Field(None, description="Author of the change")
    description: str | None = Field(None, description="Description of the change")
    tag: str | None = Field("audit", description="Tag for classification")


class UpdateChangeLogRequest(BaseModel):
    """Request model for updating a changelog entry."""

    table_name: str | None = Field(None, description="Name of the table that changed")
    operation: str | None = Field(
        None, description="Operation type: INSERT, UPDATE, DELETE"
    )
    rowid: str | None = Field(None, description="Row identifier")
    old_data: dict[str, Any] | None = Field(None, description="Old data")
    new_data: dict[str, Any] | None = Field(None, description="New data")


class MessageResponse(BaseModel):
    """Simple message response."""

    success: bool
    message: str
    data: dict[str, Any] | None = None


# ============================================================================
# Helper Functions
# ============================================================================


def _to_iso8601(date_str: str | None) -> str | None:
    """Convert 'YYYY-MM-DD HH:MM:SS' to 'YYYY-MM-DDTHH:MM:SS.000Z' ISO 8601 format."""
    if not date_str:
        return None
    # Already in ISO format
    if "T" in date_str:
        return date_str
    # Convert space-separated format to ISO 8601
    try:
        # Parse the date string
        dt = datetime.strptime(date_str, "%Y-%m-%d %H:%M:%S")
        # Return ISO 8601 format with milliseconds and Z suffix
        return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    except ValueError:
        # If parsing fails, return original
        return date_str


def _generate_hash_id(
    table: str, operation: str, rowid: str | None, timestamp: str | None
) -> str:
    """Generate MD5 hash ID from components."""
    # Create a unique string from components
    components = f"{table}_{operation}_{rowid or 'none'}_{timestamp or 'none'}"
    # Generate MD5 hash
    return hashlib.md5(components.encode()).hexdigest()


def _datetime_to_epoch(date_str: str | None) -> int:
    """Convert datetime string to Unix epoch timestamp."""
    if not date_str:
        return int(datetime.now().timestamp())
    try:
        if "T" in date_str:
            # ISO format
            dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
        else:
            # Space-separated format
            dt = datetime.strptime(date_str, "%Y-%m-%d %H:%M:%S")
        return int(dt.timestamp())
    except ValueError:
        return int(datetime.now().timestamp())


def _generate_change_id(
    table: str, operation: str, rowid: str | None, timestamp: str | None
) -> str:
    """Generate descriptive change ID like 'documents_insert_123_1764006538'."""
    op_lower = operation.lower()
    epoch = _datetime_to_epoch(timestamp)
    row_part = rowid if rowid else "none"
    return f"{table}_{op_lower}_{row_part}_{epoch}"


def _extract_identifier(
    operation: str,
    old_values: dict[str, Any] | None,
    new_values: dict[str, Any] | None,
) -> str:
    """Extract meaningful identifier (id or name/title) for description."""
    # For DELETE, use old_values; for INSERT/UPDATE, prefer new_values
    values = old_values if operation == "DELETE" else (new_values or old_values)
    if not values:
        return "unknown"

    # Try to get a meaningful identifier
    # Priority: id, then name/title/email for readability
    row_id = values.get("id")
    name = values.get("name") or values.get("title") or values.get("email")

    if name and row_id:
        return str(name)
    elif row_id:
        return str(row_id)
    elif name:
        return str(name)
    return "unknown"


def _generate_description(
    operation: str,
    table: str,
    old_values: dict[str, Any] | None,
    new_values: dict[str, Any] | None,
) -> str:
    """Generate structured description like 'INSERT on documents: 14217134'."""
    identifier = _extract_identifier(operation, old_values, new_values)

    # For UPDATE, show old -> new if different
    if operation == "UPDATE" and old_values and new_values:
        old_id = _extract_identifier("DELETE", old_values, None)
        new_id = _extract_identifier("INSERT", None, new_values)
        if old_id != new_id:
            return f"{operation} on {table}: {old_id} -> {new_id}"

    return f"{operation} on {table}: {identifier}"


def _parse_rowid(rowid_str: str | None) -> int | None:
    """Parse rowid string to integer."""
    if not rowid_str:
        return None
    try:
        return int(rowid_str)
    except (ValueError, TypeError):
        return None


def _transform_row_to_entry(row: dict[str, Any]) -> ChangelogEntry:
    """Transform a database row to the ChangelogEntry format matching specification."""
    # Parse JSON fields
    old_values = None
    new_values = None

    if row.get("old_data"):
        try:
            old_values = (
                json.loads(row["old_data"])
                if isinstance(row["old_data"], str)
                else row["old_data"]
            )
        except json.JSONDecodeError:
            old_values = None

    if row.get("new_data"):
        try:
            new_values = (
                json.loads(row["new_data"])
                if isinstance(row["new_data"], str)
                else row["new_data"]
            )
        except json.JSONDecodeError:
            new_values = None

    # Extract core fields
    table_name = row.get("table_name", "")
    operation = row.get("operation", "")
    raw_rowid = row.get("rowid")

    # If rowid not in database, try to extract from old_values/new_values
    if not raw_rowid:
        values = new_values if operation != "DELETE" else old_values
        if values and "id" in values:
            raw_rowid = str(values["id"])

    # Use date_executed if available, fall back to changed_at for backward compatibility
    raw_date = row.get("date_executed") or row.get("changed_at")

    # Generate hash ID if not already a hash (use original id for hash generation)
    db_id = row.get("id", "")
    hash_id = row.get("change_id") or _generate_hash_id(
        table_name, operation, raw_rowid, raw_date
    )

    # Generate change_id if not present
    change_id = row.get("change_id") or _generate_change_id(
        table_name, operation, raw_rowid, raw_date
    )

    # Default author to "System Trigger" if not set
    author = row.get("author") or "System Trigger"

    # Use db id as order_executed if not set
    order_executed = row.get("order_executed")
    if order_executed is None and db_id:
        try:
            order_executed = int(db_id)
        except (ValueError, TypeError):
            order_executed = None

    # Generate structured description if not present or too simple
    db_description = row.get("description")
    if not db_description or db_description in (
        f"Insert into {table_name} table",
        f"Update in {table_name} table",
        f"Delete from {table_name} table",
    ):
        description = _generate_description(operation, table_name, old_values, new_values)
    else:
        description = db_description

    # Build details object with parsed rowid as integer
    details = ChangelogDetails(
        operation=operation,
        table=table_name,
        rowid=_parse_rowid(raw_rowid),
        old_values=old_values,
        new_values=new_values,
    )

    # Convert dates to ISO 8601 format
    date_executed = _to_iso8601(raw_date)
    created_at = _to_iso8601(row.get("created_at"))
    updated_at = _to_iso8601(row.get("updated_at"))

    return ChangelogEntry(
        id=hash_id,
        changeId=change_id,
        author=author,
        filename=row.get("filename"),
        dateExecuted=date_executed,
        orderExecuted=order_executed,
        description=description,
        tag=row.get("tag") or "audit",
        checksum=row.get("checksum"),
        deploymentId=row.get("deployment_id"),
        rollbackSql=row.get("rollback_sql"),
        liquibaseVersion=row.get("liquibase_version"),
        contexts=row.get("contexts"),
        labels=row.get("labels"),
        createdAt=created_at,
        updatedAt=updated_at,
        details=details,
    )


# ============================================================================
# GET Endpoints
# ============================================================================


@router.get("", response_model=ChangelogResponse)
async def get_changelog(
    table_name: str | None = Query(None, description="Filter by table name"),
    operation: str | None = Query(
        None, description="Filter by operation (INSERT, UPDATE, DELETE)"
    ),
    date_from: str | None = Query(
        None, alias="dateFrom", description="Filter from date (ISO format)"
    ),
    date_to: str | None = Query(
        None, alias="dateTo", description="Filter to date (ISO format)"
    ),
    order_by: str = Query("desc", alias="orderBy", description="Sort order: asc or desc"),
    limit: int = Query(100, ge=1, le=1000, description="Maximum number of entries to return"),
    offset: int = Query(0, ge=0, description="Number of entries to skip"),
) -> ChangelogResponse:
    """
    Get database changelog entries with advanced filtering.

    Returns audit log of all database changes tracked by triggers.
    Supports filtering by table_name, operation type, and date range.

    Response format follows specification with nested details object.
    """
    try:
        # Build query with all columns including new ones
        query = """
            SELECT id, change_id, author, filename, date_executed, order_executed,
                   description, tag, checksum, deployment_id, rollback_sql,
                   liquibase_version, contexts, labels, created_at, updated_at,
                   table_name, operation, rowid, old_data, new_data, changed_at
            FROM dbchangelog
        """
        conditions = []
        params: dict[str, Any] = {}

        if table_name:
            conditions.append("table_name = :table_name")
            params["table_name"] = table_name

        if operation:
            conditions.append("operation = :operation")
            params["operation"] = operation.upper()

        if date_from:
            conditions.append(
                "(date_executed >= :date_from OR changed_at >= :date_from)"
            )
            params["date_from"] = date_from

        if date_to:
            conditions.append("(date_executed <= :date_to OR changed_at <= :date_to)")
            params["date_to"] = date_to

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        # Order direction
        order_direction = "ASC" if order_by.lower() == "asc" else "DESC"
        query += f" ORDER BY COALESCE(date_executed, changed_at) {order_direction}, id {order_direction}"
        query += f" LIMIT {limit} OFFSET {offset}"

        # Get total count for pagination
        count_query = "SELECT COUNT(*) as total FROM dbchangelog"
        if conditions:
            count_query += " WHERE " + " AND ".join(conditions)

        with engine.connect() as conn:
            # Get data
            result = conn.execute(text(query), params)
            rows = result.fetchall()
            columns = result.keys()

            # Transform rows to changelog entries
            changelog_entries = []
            for row in rows:
                row_dict = dict(zip(columns, row, strict=False))
                entry = _transform_row_to_entry(row_dict)
                changelog_entries.append(entry)

            # Get total count
            count_result = conn.execute(text(count_query), params)
            total = count_result.scalar() or 0

            return ChangelogResponse(
                changelog=changelog_entries,
                pagination=PaginationInfo(
                    total=total,
                    limit=limit,
                    offset=offset,
                ),
            )

    except Exception as e:
        error_msg = str(e)
        if "no such table" in error_msg.lower():
            return ChangelogResponse(
                changelog=[],
                pagination=PaginationInfo(total=0, limit=limit, offset=offset),
            )
        # For other errors, return empty response
        return ChangelogResponse(
            changelog=[],
            pagination=PaginationInfo(total=0, limit=limit, offset=offset),
        )


@router.get("/stats", response_model=ChangeLogStatsResponse)
async def get_changelog_stats() -> ChangeLogStatsResponse:
    """
    Get database changelog statistics.

    Returns aggregate statistics about changelog entries including:
    - Total entries count
    - Breakdown by table name
    - Breakdown by operation type
    - Recent activity (last 24 hours)
    """
    try:
        with engine.connect() as conn:
            # Total entries
            total_result = conn.execute(text("SELECT COUNT(*) FROM dbchangelog"))
            total_entries = total_result.scalar() or 0

            # By table name
            by_table_result = conn.execute(
                text("""
                    SELECT table_name, COUNT(*) as count
                    FROM dbchangelog
                    GROUP BY table_name
                    ORDER BY count DESC
                    LIMIT 10
                """)
            )
            by_table = [
                {"table": row[0], "count": row[1]} for row in by_table_result.fetchall()
            ]

            # By operation
            by_operation_result = conn.execute(
                text("""
                    SELECT operation, COUNT(*) as count
                    FROM dbchangelog
                    GROUP BY operation
                    ORDER BY count DESC
                """)
            )
            by_operation = [
                {"operation": row[0], "count": row[1]}
                for row in by_operation_result.fetchall()
            ]

            # Recent activity (last 24 hours by hour)
            recent_activity_result = conn.execute(
                text("""
                    SELECT
                        strftime('%Y-%m-%d %H:00', COALESCE(date_executed, changed_at)) as hour,
                        COUNT(*) as count
                    FROM dbchangelog
                    WHERE COALESCE(date_executed, changed_at) >= datetime('now', '-24 hours')
                    GROUP BY strftime('%Y-%m-%d %H:00', COALESCE(date_executed, changed_at))
                    ORDER BY hour DESC
                """)
            )
            recent_activity = [
                {"hour": row[0], "count": row[1]}
                for row in recent_activity_result.fetchall()
            ]

            return ChangeLogStatsResponse(
                success=True,
                statistics={
                    "totalEntries": total_entries,
                    "byTable": by_table,
                    "byOperation": by_operation,
                    "recentActivity": recent_activity,
                },
            )

    except Exception as e:
        error_msg = str(e)
        if "no such table" in error_msg.lower():
            return ChangeLogStatsResponse(
                success=False,
                error="dbchangelog table not found. Please run the migration to create it.",
            )
        return ChangeLogStatsResponse(success=False, error=error_msg)


@router.get("/{entry_id}", response_model=ChangelogResponse)
async def get_changelog_entry(entry_id: int) -> ChangelogResponse:
    """Get a single changelog entry by ID."""
    try:
        with engine.connect() as conn:
            result = conn.execute(
                text("""
                    SELECT id, change_id, author, filename, date_executed, order_executed,
                           description, tag, checksum, deployment_id, rollback_sql,
                           liquibase_version, contexts, labels, created_at, updated_at,
                           table_name, operation, rowid, old_data, new_data, changed_at
                    FROM dbchangelog WHERE id = :id
                """),
                {"id": entry_id},
            )
            row = result.fetchone()

            if not row:
                return ChangelogResponse(
                    changelog=[],
                    pagination=PaginationInfo(total=0, limit=1, offset=0),
                )

            columns = result.keys()
            row_dict = dict(zip(columns, row, strict=False))
            entry = _transform_row_to_entry(row_dict)

            return ChangelogResponse(
                changelog=[entry],
                pagination=PaginationInfo(total=1, limit=1, offset=0),
            )

    except Exception as e:
        return ChangelogResponse(
            changelog=[],
            pagination=PaginationInfo(total=0, limit=1, offset=0),
        )


# ============================================================================
# POST Endpoint
# ============================================================================


@router.post("", response_model=MessageResponse)
async def create_changelog_entry(request: CreateChangeLogRequest) -> MessageResponse:
    """
    Create a new changelog entry.

    This allows manual creation of audit log entries.
    Typically, entries are created automatically by database triggers.
    """
    # Validate operation
    if request.operation.upper() not in ("INSERT", "UPDATE", "DELETE"):
        raise HTTPException(
            status_code=400,
            detail="Invalid operation. Must be INSERT, UPDATE, or DELETE.",
        )

    try:
        old_data_str = json.dumps(request.old_data) if request.old_data else None
        new_data_str = json.dumps(request.new_data) if request.new_data else None

        # Generate a change_id
        change_id = str(uuid.uuid4())

        with engine.connect() as conn:
            # Insert the entry with new fields
            conn.execute(
                text("""
                    INSERT INTO dbchangelog (
                        change_id, table_name, operation, rowid, old_data, new_data,
                        date_executed, tag, description, author, created_at, updated_at
                    )
                    VALUES (
                        :change_id, :table_name, :operation, :rowid, :old_data, :new_data,
                        datetime('now'), :tag, :description, :author, datetime('now'), datetime('now')
                    )
                """),
                {
                    "change_id": change_id,
                    "table_name": request.table_name,
                    "operation": request.operation.upper(),
                    "rowid": request.rowid,
                    "old_data": old_data_str,
                    "new_data": new_data_str,
                    "tag": request.tag or "audit",
                    "description": request.description,
                    "author": request.author,
                },
            )
            conn.commit()

            # Fetch the last inserted entry
            result = conn.execute(
                text("""
                    SELECT id, change_id, author, filename, date_executed, order_executed,
                           description, tag, checksum, deployment_id, rollback_sql,
                           liquibase_version, contexts, labels, created_at, updated_at,
                           table_name, operation, rowid, old_data, new_data
                    FROM dbchangelog ORDER BY id DESC LIMIT 1
                """)
            )
            row = result.fetchone()
            if row:
                columns = result.keys()
                entry = dict(zip(columns, row, strict=False))
                return MessageResponse(
                    success=True,
                    message="Changelog entry created successfully",
                    data=entry,
                )

            return MessageResponse(
                success=True,
                message="Changelog entry created successfully",
            )

    except json.JSONDecodeError as e:
        raise HTTPException(
            status_code=400, detail="Invalid JSON in old_data or new_data"
        ) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


# ============================================================================
# PUT Endpoint
# ============================================================================


@router.put("/{entry_id}", response_model=MessageResponse)
async def update_changelog_entry(
    entry_id: int, request: UpdateChangeLogRequest
) -> MessageResponse:
    """
    Update an existing changelog entry.

    Note: Modifying audit logs should be done with caution.
    """
    try:
        # Build update query dynamically
        updates = ["updated_at = datetime('now')"]
        params: dict[str, Any] = {"id": entry_id}

        if request.table_name is not None:
            updates.append("table_name = :table_name")
            params["table_name"] = request.table_name

        if request.operation is not None:
            if request.operation.upper() not in ("INSERT", "UPDATE", "DELETE"):
                raise HTTPException(
                    status_code=400,
                    detail="Invalid operation. Must be INSERT, UPDATE, or DELETE.",
                )
            updates.append("operation = :operation")
            params["operation"] = request.operation.upper()

        if request.rowid is not None:
            updates.append("rowid = :rowid")
            params["rowid"] = request.rowid

        if request.old_data is not None:
            params["old_data"] = json.dumps(request.old_data)
            updates.append("old_data = :old_data")

        if request.new_data is not None:
            params["new_data"] = json.dumps(request.new_data)
            updates.append("new_data = :new_data")

        query = f"UPDATE dbchangelog SET {', '.join(updates)} WHERE id = :id"

        with engine.connect() as conn:
            # Check if entry exists
            check_result = conn.execute(
                text("SELECT id FROM dbchangelog WHERE id = :id"),
                {"id": entry_id},
            )
            if not check_result.fetchone():
                raise HTTPException(
                    status_code=404,
                    detail=f"Changelog entry with id {entry_id} not found",
                )

            conn.execute(text(query), params)
            conn.commit()

            # Fetch updated entry
            result = conn.execute(
                text("""
                    SELECT id, change_id, author, filename, date_executed, order_executed,
                           description, tag, checksum, deployment_id, rollback_sql,
                           liquibase_version, contexts, labels, created_at, updated_at,
                           table_name, operation, rowid, old_data, new_data
                    FROM dbchangelog WHERE id = :id
                """),
                {"id": entry_id},
            )
            row = result.fetchone()
            if row:
                columns = result.keys()
                entry = dict(zip(columns, row, strict=False))
                return MessageResponse(
                    success=True,
                    message="Changelog entry updated successfully",
                    data=entry,
                )

            return MessageResponse(
                success=True,
                message="Changelog entry updated successfully",
            )

    except json.JSONDecodeError as e:
        raise HTTPException(
            status_code=400, detail="Invalid JSON in old_data or new_data"
        ) from e
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


# ============================================================================
# DELETE Endpoints
# ============================================================================


@router.delete("", response_model=MessageResponse)
async def delete_all_changelog_entries(
    confirm: bool = Query(
        False, description="Set to true to confirm deletion of all entries"
    ),
) -> MessageResponse:
    """
    Delete all changelog entries.

    WARNING: This will permanently delete all audit log entries.
    Use with extreme caution. Requires confirm=true query parameter.
    """
    if not confirm:
        raise HTTPException(
            status_code=400,
            detail="Deletion not confirmed. Add ?confirm=true to delete all entries.",
        )

    try:
        with engine.connect() as conn:
            result = conn.execute(text("DELETE FROM dbchangelog"))
            conn.commit()
            deleted_count = result.rowcount

            return MessageResponse(
                success=True,
                message=f"All {deleted_count} changelog entries deleted successfully",
                data={"deletedCount": deleted_count},
            )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.delete("/{entry_id}", response_model=MessageResponse)
async def delete_changelog_entry(entry_id: int) -> MessageResponse:
    """Delete a single changelog entry by ID."""
    try:
        with engine.connect() as conn:
            # Check if entry exists
            check_result = conn.execute(
                text("SELECT id FROM dbchangelog WHERE id = :id"),
                {"id": entry_id},
            )
            if not check_result.fetchone():
                raise HTTPException(
                    status_code=404,
                    detail=f"Changelog entry with id {entry_id} not found",
                )

            conn.execute(
                text("DELETE FROM dbchangelog WHERE id = :id"), {"id": entry_id}
            )
            conn.commit()

            return MessageResponse(
                success=True,
                message=f"Changelog entry {entry_id} deleted successfully",
            )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
