"""Direct SQL execution endpoint for database access."""

from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import DbSession

router = APIRouter(prefix="/sql", tags=["sql"])


class SQLRequest(BaseModel):
    """Request schema for SQL execution."""

    sql: str = Field(..., description="The SQL query to execute", min_length=1)
    params: list[Any] = Field(
        default_factory=list,
        description="Optional parameters for parameterized queries",
    )


class SQLResponse(BaseModel):
    """Response schema for successful SQL execution."""

    success: bool = Field(True, description="Whether the query executed successfully")
    data: list[dict[str, Any]] | None = Field(
        None, description="Results for SELECT queries, null for write queries"
    )
    affectedRows: int | None = Field(
        None, description="Number of rows affected by write queries"
    )
    rowCount: int | None = Field(
        None, description="Number of rows returned by read queries"
    )
    executionTime: int = Field(..., description="Query execution time in milliseconds")
    queryType: str = Field(..., description="The type of query executed")


class SQLErrorResponse(BaseModel):
    """Response schema for SQL execution errors."""

    success: bool = Field(False, description="Always false for errors")
    error: str = Field(..., description="Error message")
    details: str | None = Field(None, description="Detailed error information")
    executionTime: int = Field(..., description="Query execution time in milliseconds")


@router.post("", response_model=SQLResponse)
async def execute_sql(
    request: SQLRequest,
    db: Session = DbSession,
) -> dict[str, Any]:
    """
    Execute raw SQL queries on the database.

    Supports both read (SELECT) and write (INSERT, UPDATE, DELETE) operations.

    Request body:
    {
      "sql": "SELECT * FROM documents WHERE id = :id",
      "params": [16012515]  // Optional parameters for parameterized queries
    }

    Response:
    {
      "success": true,
      "data": [...],
      "rowCount": 10,
      "executionTime": 45,
      "queryType": "SELECT"
    }
    """
    start_time = time.time()

    try:
        # Validate SQL query
        trimmed_sql = request.sql.strip()

        if not trimmed_sql:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "success": False,
                    "error": "SQL query cannot be empty",
                    "executionTime": int((time.time() - start_time) * 1000),
                },
            )

        # Determine query type based on the first keyword
        query_type_str = trimmed_sql.split()[0].upper()
        is_read_query = query_type_str in ("SELECT", "WITH", "PRAGMA")
        is_write_query = query_type_str in (
            "INSERT",
            "UPDATE",
            "DELETE",
            "CREATE",
            "DROP",
            "ALTER",
            "TRUNCATE",
        )

        if not is_read_query and not is_write_query:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "success": False,
                    "error": "Unsupported query type",
                    "details": f'Query type "{query_type_str}" is not supported. '
                    "Supported: SELECT, INSERT, UPDATE, DELETE, CREATE, DROP, ALTER, TRUNCATE, PRAGMA",
                    "executionTime": int((time.time() - start_time) * 1000),
                },
            )

        # Convert positional parameters to named parameters for SQLAlchemy
        # SQLite uses :1, :2, etc. or named params like :id, :name
        sql_text = text(trimmed_sql)

        # Execute query based on type
        if is_read_query:
            # Execute read query
            if request.params:
                # For positional params, convert to dict with numeric keys
                if isinstance(request.params, list):
                    params_dict = {str(i + 1): v for i, v in enumerate(request.params)}
                    result = db.execute(sql_text, params_dict)
                else:
                    result = db.execute(sql_text, request.params)
            else:
                result = db.execute(sql_text)

            # Fetch all results and convert to list of dicts
            rows = result.fetchall()
            data = [dict(row._mapping) for row in rows]
            row_count = len(data)

            execution_time = int((time.time() - start_time) * 1000)

            return {
                "success": True,
                "data": data,
                "rowCount": row_count,
                "executionTime": execution_time,
                "queryType": query_type_str,
            }
        else:
            # Execute write query
            if request.params:
                # For positional params, convert to dict with numeric keys
                if isinstance(request.params, list):
                    params_dict = {str(i + 1): v for i, v in enumerate(request.params)}
                    write_result = db.execute(sql_text, params_dict)
                else:
                    write_result = db.execute(sql_text, request.params)
            else:
                write_result = db.execute(sql_text)

            db.commit()

            # Get affected rows count (rowcount exists on CursorResult at runtime)
            affected_rows = write_result.rowcount  # type: ignore[attr-defined]

            execution_time = int((time.time() - start_time) * 1000)

            return {
                "success": True,
                "data": None,
                "affectedRows": affected_rows,
                "executionTime": execution_time,
                "queryType": query_type_str,
            }

    except HTTPException:
        # Re-raise HTTP exceptions as-is
        raise
    except Exception as e:
        # Rollback transaction on error
        db.rollback()

        execution_time = int((time.time() - start_time) * 1000)
        error_message = str(e)

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": "Database query failed",
                "details": error_message,
                "executionTime": execution_time,
            },
        ) from e


@router.get("", response_model=dict[str, Any])
async def get_sql_info() -> dict[str, Any]:
    """
    Provide information about the SQL endpoint.

    Returns documentation and usage examples for the SQL execution endpoint.
    """
    return {
        "endpoint": "/api/sql",
        "method": "POST",
        "description": "Execute raw SQL queries on the database",
        "usage": {
            "body": {
                "sql": "string (required) - The SQL query to execute",
                "params": "array (optional) - Parameters for parameterized queries",
            },
            "examples": [
                {
                    "description": "Select all documents",
                    "request": {
                        "sql": "SELECT * FROM documents LIMIT 10",
                    },
                },
                {
                    "description": "Select with parameters (positional)",
                    "request": {
                        "sql": "SELECT * FROM documents WHERE id = :1",
                        "params": [16012515],
                    },
                },
                {
                    "description": "Insert a new document",
                    "request": {
                        "sql": "INSERT INTO documents (id, title, owner_id) VALUES (:1, :2, :3)",
                        "params": [99999999, "My Document", 1],
                    },
                },
                {
                    "description": "Update document title",
                    "request": {
                        "sql": "UPDATE documents SET title = :1 WHERE id = :2",
                        "params": ["Updated Title", 16012515],
                    },
                },
                {
                    "description": "Delete a document",
                    "request": {
                        "sql": "DELETE FROM documents WHERE id = :1",
                        "params": [99999999],
                    },
                },
                {
                    "description": "Get table schema",
                    "request": {
                        "sql": "PRAGMA table_info(documents)",
                    },
                },
            ],
        },
        "supportedQueryTypes": {
            "read": ["SELECT", "WITH", "PRAGMA"],
            "write": ["INSERT", "UPDATE", "DELETE", "CREATE", "DROP", "ALTER", "TRUNCATE"],
        },
        "response": {
            "success": "boolean - Whether the query executed successfully",
            "data": "array|null - Results for SELECT queries, null for write queries",
            "affectedRows": "number - Number of rows affected by write queries",
            "rowCount": "number - Number of rows returned by read queries",
            "executionTime": "number - Query execution time in milliseconds",
            "queryType": "string - The type of query executed",
        },
        "parameterization": {
            "note": "Use positional parameters with :1, :2, etc. for SQLite",
            "example": {
                "sql": "SELECT * FROM documents WHERE owner_id = :1 AND is_deleted = :2",
                "params": [1, 0],
            },
        },
    }
