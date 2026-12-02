"""SQL execution endpoint for RL environment."""

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import AliasChoices, BaseModel, Field
from sqlalchemy import text

from app.db.session import engine

router = APIRouter(prefix="/sql", tags=["sql"])


class SQLRequest(BaseModel):
    """Request model for SQL execution.

    Accepts either ``sql`` (CSync convention) or ``query`` (legacy) as the
    field name in the request body.
    """

    sql: str = Field(validation_alias=AliasChoices("sql", "query"))


class SQLResponse(BaseModel):
    """Response model for SQL execution."""

    success: bool
    data: list[dict[str, Any]] | None = None
    rows_affected: int | None = None
    error: str | None = None


@router.post("", response_model=SQLResponse)
async def execute_sql(request: SQLRequest) -> SQLResponse:
    """
    Execute raw SQL query against the database.

    For SELECT queries, returns the result rows.
    For INSERT/UPDATE/DELETE queries, returns rows affected count.
    """
    query = request.sql.strip()
    if not query:
        return SQLResponse(success=False, error="SQL query is empty")

    try:
        with engine.connect() as conn:
            result = conn.execute(text(query))

            # Check if it's a SELECT query (returns rows)
            if result.returns_rows:
                rows = result.fetchall()
                columns = result.keys()
                data = [dict(zip(columns, row)) for row in rows]
                conn.commit()
                return SQLResponse(success=True, data=data)
            else:
                # INSERT/UPDATE/DELETE
                rows_affected = result.rowcount
                conn.commit()
                return SQLResponse(success=True, rows_affected=rows_affected)

    except Exception as e:
        return SQLResponse(success=False, error=str(e))
