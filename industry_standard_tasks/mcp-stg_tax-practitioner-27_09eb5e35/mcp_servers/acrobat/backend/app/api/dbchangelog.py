"""
Database Changelog API
======================

The Database Changelog API provides a comprehensive audit trail for tracking all modifications
made to the database, including schema migrations, seed data operations, and manual data changes.
This API enables teams to maintain visibility into database evolution over time, facilitating
debugging, compliance auditing, and rollback operations.

Overview
--------

The Changelog API implements a full CRUD interface for managing changelog entries. Each entry
represents a discrete database change event and captures essential metadata including the change
author, execution timestamp, affected tables, and optional rollback instructions.

This service is inspired by database migration tools like Liquibase and Flyway, providing similar
tracking capabilities through a RESTful interface rather than file-based configuration.

Base URL
--------
All endpoints are available under: `/api/dbchangelog`

Use Cases
---------
- **Migration Tracking**: Record when database migrations are applied to track schema evolution.
- **Seed Data Auditing**: Log initial data population and subsequent data seeding operations.
- **Change Compliance**: Maintain an audit trail for regulatory compliance requirements.
- **Debugging**: Trace database state changes when investigating production issues.
- **Rollback Planning**: Store rollback SQL for disaster recovery scenarios.

Authentication
--------------
This API is protected by HTTP Basic Auth when basic auth is enabled (default in this project).

Rate Limits
-----------
No rate limits are currently enforced on this API.

Error Handling
--------------
All endpoints return standard HTTP status codes:
- 200: Success
- 400: Bad Request (invalid parameters)
- 404: Not Found (resource does not exist)
- 409: Conflict (duplicate change_id)
- 422: Unprocessable Entity (validation failure)
- 500: Internal Server Error
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, text
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models.dbchangelog import DbChangelog
from app.schemas._base import UtcModel

router = APIRouter(prefix="/dbchangelog", tags=["dbchangelog"])


# =============================================================================
# Pydantic Schemas - Request/Response Models
# =============================================================================


class ChangelogDetails(BaseModel):
    """
    Represents structured metadata about a specific database change operation.

    The ChangelogDetails object provides machine-readable context about what was
    modified during a database change. This information enables programmatic
    querying and filtering of the changelog based on specific tables, operations,
    or data values. The entire object is serialized as JSON and stored in the
    parent changelog entry's `details` field.

    This schema follows a flexible design pattern where all fields are optional,
    allowing consumers to include only the metadata relevant to their use case.
    However, for maximum utility, it is recommended to always populate the `table`
    and `operation` fields at minimum.

    JSON Representation
    -------------------
    The following example shows a fully-populated ChangelogDetails object:

    ```json
    {
        "table": "users",
        "operation": "INSERT",
        "affected_rows": 100,
        "old_values": {"status": "active"},
        "new_values": {"status": "inactive"},
        "extra": {"migration_version": "1.0.0"}
    }
    ```

    Usage Notes
    -----------
    - For INSERT operations: Populate `table`, `operation`, `affected_rows`, and optionally `new_values`.
    - For UPDATE operations: Include `old_values` and `new_values` to track what changed.
    - For DELETE operations: Include `old_values` to record the deleted data.
    - The `extra` field can hold any custom metadata your application requires.
    """

    table: Optional[str] = Field(
        None,
        description=(
            "The name of the database table that was modified by this change. "
            "This field enables filtering changelog entries by specific tables, which is "
            "particularly useful for tracking changes to critical business entities. "
            "The value should match the exact table name as it appears in the database schema. "
            "Examples include 'users', 'transactions', 'bills', 'accounts', etc."
        ),
        examples=["users", "transactions", "bills"],
    )
    operation: Optional[str] = Field(
        None,
        description=(
            "The type of database operation that was performed. This field categorizes "
            "the nature of the change and enables filtering by operation type. "
            "Standard SQL operations are supported: "
            "INSERT (adding new rows), "
            "UPDATE (modifying existing rows), "
            "DELETE (removing rows), "
            "CREATE (creating tables/indexes), "
            "ALTER (modifying schema), "
            "DROP (removing database objects), "
            "TRUNCATE (removing all rows from a table). "
            "Custom operation types may also be used for application-specific tracking."
        ),
        examples=["INSERT", "UPDATE", "DELETE", "CREATE", "ALTER"],
    )
    affected_rows: Optional[int] = Field(
        None,
        description=(
            "The total number of database rows that were affected by this change operation. "
            "For INSERT operations, this represents the count of newly created rows. "
            "For UPDATE operations, this indicates how many existing rows were modified. "
            "For DELETE operations, this shows the number of rows that were removed. "
            "This metric is valuable for understanding the scope and impact of each change, "
            "and can be used to identify high-impact operations during auditing. "
            "The value must be a non-negative integer (0 or greater)."
        ),
        ge=0,
        examples=[1, 50, 100, 10000],
    )
    old_values: Optional[Dict[str, Any]] = Field(
        None,
        description=(
            "A dictionary containing the previous field values before the change was applied. "
            "This is primarily used for UPDATE and DELETE operations to maintain a record "
            "of the original data state. The dictionary keys correspond to column names, "
            "and the values represent the data that existed prior to the modification. "
            "For UPDATE operations, comparing old_values with new_values reveals exactly "
            "what changed. For DELETE operations, this field preserves the deleted data "
            "for potential recovery or auditing purposes. "
            "Note: Only include relevant columns, not the entire row if unnecessary."
        ),
        examples=[{"status": "active", "email": "old@example.com", "updated_at": "2025-01-01T00:00:00Z"}],
    )
    new_values: Optional[Dict[str, Any]] = Field(
        None,
        description=(
            "A dictionary containing the new field values after the change was applied. "
            "This is used for INSERT and UPDATE operations to record the resulting data state. "
            "For INSERT operations, this captures the complete data of the newly created row(s). "
            "For UPDATE operations, this shows the modified values (compare with old_values "
            "to see the delta). The dictionary keys correspond to column names, and the values "
            "represent the current data after the modification was committed. "
            "Including this field enables point-in-time data reconstruction during audits."
        ),
        examples=[{"status": "inactive", "email": "new@example.com", "updated_at": "2025-12-12T16:00:00Z"}],
    )
    extra: Optional[Dict[str, Any]] = Field(
        None,
        description=(
            "A flexible dictionary for storing additional custom metadata that doesn't fit "
            "into the standard fields. This field allows applications to extend the changelog "
            "with domain-specific information without modifying the schema. "
            "Common use cases include: "
            "tracking migration versions ('migration_version': '1.0.0'), "
            "recording trigger sources ('triggered_by': 'cron_job'), "
            "storing correlation IDs ('request_id': 'abc-123'), "
            "linking to external systems ('jira_ticket': 'DB-1234'), "
            "or any other contextual data relevant to your auditing requirements. "
            "The structure of this object is entirely defined by the consumer."
        ),
        examples=[{"migration_version": "1.0.0", "triggered_by": "cron_job", "jira_ticket": "DB-1234"}],
    )


class ChangelogEntry(UtcModel):
    """
    Represents a single database changelog entry containing complete audit information.

    A ChangelogEntry is the core data structure of the Changelog API, capturing all relevant
    metadata about a database modification event. Each entry serves as a permanent record
    that enables teams to understand what changed, when it changed, who made the change,
    and how to reverse it if necessary.

    This resource is returned by GET operations and contains both system-generated fields
    (like `id` and `date_executed`) and user-provided fields (like `change_id` and `description`).

    Fields Overview
    ---------------

    | Field | Type | Required | Description |
    |-------|------|----------|-------------|
    | id | integer | Output only | Auto-generated primary key |
    | change_id | string | Required | Unique business identifier |
    | author | string | Required | Person or system that made the change |
    | filename | string | Optional | Source file path |
    | date_executed | datetime | Output only | When the change was recorded |
    | order_executed | integer | Required | Sequence number within a batch |
    | description | string | Required | Human-readable explanation |
    | tag | string | Optional | Category label |
    | checksum | string | Optional | Content verification hash |
    | deployment_id | string | Optional | Associated deployment |
    | rollback_sql | string | Optional | SQL to undo the change |
    | details | object | Optional | Structured metadata (see ChangelogDetails) |
    | contexts | string | Optional | Environment contexts |
    | labels | string | Optional | Additional classification labels |

    JSON Representation
    -------------------
    The following example shows a fully-populated ChangelogEntry:

    ```json
    {
        "id": 1,
        "change_id": "users_insert_001",
        "author": "system",
        "filename": "migrations/001_create_users.sql",
        "date_executed": "2025-12-12T16:36:26.783223",
        "order_executed": 1,
        "description": "Initial user seed data - populates the users table with default admin accounts",
        "tag": "seed",
        "checksum": "a1b2c3d4e5f6789012345678901234567890abcd",
        "deployment_id": "deploy-2025-12-12-v1.0.0",
        "rollback_sql": "DELETE FROM users WHERE created_by = 'seed';",
        "details": {
            "table": "users",
            "operation": "INSERT",
            "affected_rows": 100
        },
        "contexts": "production,staging",
        "labels": "critical,user-data,compliance-required"
    }
    ```
    """

    id: int = Field(
        ...,
        description=(
            "Output only. The unique numeric identifier assigned to this changelog entry by the system. "
            "This value is auto-generated when the entry is created and cannot be modified. "
            "The ID serves as the primary key in the database and is used to reference specific "
            "entries in GET, PUT, and DELETE operations. IDs are assigned sequentially and are "
            "guaranteed to be unique within the changelog table. Use this field when you need "
            "to retrieve, update, or delete a specific changelog entry."
        ),
        examples=[1, 42, 100, 15678],
    )
    change_id: str = Field(
        ...,
        description=(
            "A unique business identifier for this change, defined by the caller. "
            "Unlike the system-generated `id`, the `change_id` is provided by the client and must "
            "be unique across all changelog entries. This field serves as an idempotency key - "
            "attempting to create a duplicate `change_id` will result in a 409 Conflict error. "
            "Recommended naming convention: `{table}_{operation}_{sequence}` (e.g., 'users_insert_001'). "
            "For migrations, consider including the version number (e.g., 'migration_v1.2.0'). "
            "This identifier enables clients to safely retry failed create operations without "
            "risking duplicate entries. Maximum length: 255 characters."
        ),
        examples=["users_insert_001", "migration_v1.0.0", "seed_bills_batch1", "hotfix_2025_12_12_001"],
    )
    author: str = Field(
        ...,
        description=(
            "The identity of the user, service, or automated process that initiated this database change. "
            "This field is critical for audit trails and accountability. The value can be: "
            "a username (e.g., 'john.doe'), "
            "an email address (e.g., 'admin@company.com'), "
            "a service account name (e.g., 'migration-service'), "
            "or a system identifier (e.g., 'cron-job-daily-sync'). "
            "For automated changes, use a descriptive service name that identifies the originating system. "
            "For manual changes, use the authenticated user's identifier. "
            "This field is searchable and can be used to filter changelog entries by author. "
            "Maximum length: 255 characters."
        ),
        examples=["system", "admin", "migration-service", "john.doe@company.com", "cron-job-nightly"],
    )
    filename: Optional[str] = Field(
        None,
        description=(
            "The file system path or name of the source file that triggered this database change. "
            "This field provides traceability back to the code or script that generated the change, "
            "which is invaluable when debugging issues or understanding the origin of modifications. "
            "Common examples include: "
            "migration files (e.g., 'migrations/001_create_users.sql'), "
            "seed scripts (e.g., 'seeds/initial_data.py'), "
            "or database scripts (e.g., 'scripts/backfill_user_emails.sql'). "
            "For changes made through application code, this could reference the source file "
            "(e.g., 'src/services/user_service.py:line_142'). "
            "This field is optional but highly recommended for maintaining a complete audit trail. "
            "Maximum length: 500 characters."
        ),
        examples=["migrations/001_create_users.sql", "seeds/initial_data.py", "scripts/backfill_emails.sql"],
    )
    date_executed: datetime = Field(
        ...,
        description=(
            "Output only. The timestamp indicating when this changelog entry was created and the "
            "associated database change was recorded. This value is automatically set by the system "
            "to the current UTC time at the moment of entry creation and cannot be modified after "
            "the fact. The timestamp is stored with microsecond precision and returned in ISO 8601 "
            "format (e.g., '2025-12-12T16:36:26.783223'). Use this field for: "
            "chronological ordering of changes, "
            "filtering entries by date range, "
            "identifying when specific changes were applied, "
            "and auditing the timeline of database modifications. "
            "Note: This reflects when the changelog entry was recorded, which may differ slightly "
            "from when the actual database change was committed."
        ),
    )
    order_executed: int = Field(
        ...,
        description=(
            "The execution sequence number that determines the order of this change within a batch. "
            "When multiple changes are applied together as part of a single deployment or migration, "
            "this field ensures they are recorded and can be replayed in the correct order. "
            "Lower numbers indicate earlier execution (e.g., order 1 runs before order 2). "
            "This is particularly important for maintaining referential integrity - for example, "
            "a table must be created before data can be inserted into it. "
            "The value must be a non-negative integer (0 or greater). "
            "Within a single batch or deployment, each entry should have a unique order_executed value. "
            "For standalone changes not part of a batch, use 1 as the default value."
        ),
        ge=0,
        examples=[1, 2, 3, 10, 100],
    )
    description: str = Field(
        ...,
        description=(
            "A human-readable explanation of what this database change accomplishes. "
            "The description should be clear, concise, and informative enough for someone "
            "unfamiliar with the change to understand its purpose and impact. "
            "Best practices for writing descriptions: "
            "1) Start with an action verb (e.g., 'Add', 'Create', 'Update', 'Remove', 'Migrate'). "
            "2) Specify what is being changed (e.g., 'index on email column'). "
            "3) Optionally include why (e.g., 'to improve query performance'). "
            "Good examples: "
            "'Create users table with core identity fields', "
            "'Add composite index on (user_id, created_at) for transaction queries', "
            "'Migrate legacy billing data from v1 to v2 schema format'. "
            "Avoid vague descriptions like 'Fix bug' or 'Update data'. "
            "This field is required and has no maximum length, but aim for clarity over verbosity."
        ),
        examples=[
            "Create users table with core identity and authentication fields",
            "Add composite index on (user_id, created_at) for faster transaction queries",
            "Migrate legacy billing data from v1 to v2 schema format",
            "Seed initial admin user accounts for system bootstrap",
        ],
    )
    tag: Optional[str] = Field(
        None,
        description=(
            "A categorical label for grouping and filtering related changelog entries. "
            "Tags provide a high-level classification of the change type, making it easy to "
            "query all entries of a particular category. Commonly used tag values include: "
            "'migration' - Schema changes and version upgrades. "
            "'seed' - Initial or supplementary data population. "
            "'hotfix' - Emergency production fixes. "
            "'rollback' - Changes that revert previous modifications. "
            "'manual' - Ad-hoc changes made outside normal processes. "
            "'cleanup' - Maintenance operations like removing obsolete data. "
            "'backfill' - Retroactively populating data for existing records. "
            "While you can use any string value, maintaining a consistent set of tags across "
            "your organization improves the utility of changelog queries. "
            "Maximum length: 100 characters. Only one tag per entry; use 'labels' for multiple classifications."
        ),
        examples=["migration", "seed", "hotfix", "rollback", "manual", "cleanup", "backfill"],
    )
    checksum: Optional[str] = Field(
        None,
        description=(
            "A cryptographic hash or checksum of the change content, used to verify integrity. "
            "The checksum serves two primary purposes: "
            "1) Detecting unauthorized modifications - if the checksum doesn't match, the change "
            "may have been tampered with after initial recording. "
            "2) Identifying duplicate content - two changes with the same checksum contain identical SQL. "
            "Common formats include MD5 (32 characters), SHA-1 (40 characters), or SHA-256 (64 characters). "
            "For migration tools like Liquibase or Flyway, this typically contains the hash of the "
            "migration file content. For programmatic changes, compute a hash of the relevant SQL or data. "
            "Format recommendation: include the algorithm prefix (e.g., 'sha256:abc123...'). "
            "Maximum length: 64 characters."
        ),
        examples=["md5:d41d8cd98f00b204e9800998ecf8427e", "sha256:a1b2c3d4e5f6...", "8743b52063cd84097a65d1633f5c74f5"],
    )
    deployment_id: Optional[str] = Field(
        None,
        description=(
            "An identifier linking this changelog entry to a specific deployment, release, or CI/CD pipeline run. "
            "This field creates a connection between database changes and application releases, enabling teams to: "
            "1) Identify all database changes associated with a particular deployment. "
            "2) Correlate database issues with specific release versions. "
            "3) Audit which deployment introduced a particular change. "
            "Common formats include: "
            "date-based identifiers (e.g., 'deploy-2025-12-12'), "
            "semantic versions (e.g., 'release-v1.2.0'), "
            "Git references (e.g., 'commit-abc123' or 'pr-1234'), "
            "or CI/CD run IDs (e.g., 'github-actions-run-12345'). "
            "Use whatever format aligns with your organization's release tracking conventions. "
            "Maximum length: 100 characters."
        ),
        examples=["deploy-2025-12-12", "release-v1.2.0", "pr-1234", "github-actions-run-56789"],
    )
    rollback_sql: Optional[str] = Field(
        None,
        description=(
            "SQL statement(s) that can be executed to reverse this database change and restore the previous state. "
            "Providing rollback SQL is a critical best practice for production database changes, enabling rapid "
            "recovery if a change causes unexpected issues. Guidelines for rollback SQL: "
            "1) For INSERT operations: 'DELETE FROM table WHERE condition' to remove inserted rows. "
            "2) For UPDATE operations: 'UPDATE table SET column = old_value WHERE condition'. "
            "3) For DELETE operations: 'INSERT INTO table VALUES (...)' to restore deleted rows. "
            "4) For CREATE TABLE: 'DROP TABLE IF EXISTS table_name'. "
            "5) For ALTER TABLE ADD COLUMN: 'ALTER TABLE table_name DROP COLUMN column_name'. "
            "Multiple statements should be separated by semicolons. Ensure the rollback SQL is tested "
            "and verified before production deployment. For complex changes, consider wrapping in a transaction. "
            "This field has no maximum length to accommodate complex rollback procedures."
        ),
        examples=[
            "DELETE FROM users WHERE created_by = 'seed';",
            "DROP INDEX IF EXISTS idx_users_email;",
            "ALTER TABLE users DROP COLUMN IF EXISTS middle_name;",
        ],
    )
    details: Optional[Dict[str, Any]] = Field(
        None,
        description=(
            "A structured JSON object containing additional machine-readable metadata about this change. "
            "The details field enables rich querying capabilities beyond the standard fields. "
            "While the structure is flexible, the following standard fields are recommended: "
            "'table' (string): The name of the affected database table. "
            "'operation' (string): The type of operation (INSERT, UPDATE, DELETE, CREATE, ALTER, DROP). "
            "'affected_rows' (integer): The number of rows affected by the change. "
            "'old_values' (object): Previous values for UPDATE/DELETE operations. "
            "'new_values' (object): New values for INSERT/UPDATE operations. "
            "'extra' (object): Any additional custom metadata. "
            "See the ChangelogDetails schema for complete field documentation. "
            "The API supports filtering by fields within this object (e.g., ?table=users&operation=INSERT). "
            "Stored as a JSON string internally; automatically parsed when returned in responses."
        ),
    )
    contexts: Optional[str] = Field(
        None,
        description=(
            "A comma-separated list of execution contexts or environments where this change applies. "
            "Contexts allow you to tag changes with environmental scope, enabling filtered views of "
            "changes relevant to specific deployment targets. Common context values include: "
            "'production' - Changes applied to the live production database. "
            "'staging' - Changes in the pre-production staging environment. "
            "'development' - Changes in local or shared development databases. "
            "'test' - Changes applied during automated testing. "
            "'qa' - Changes in quality assurance environments. "
            "Multiple contexts are separated by commas without spaces (e.g., 'staging,production'). "
            "This differs from 'tag' which categorizes the type of change; contexts describe where "
            "the change was applied. Maximum length: 500 characters."
        ),
        examples=["production", "staging,production", "development", "test,qa,staging"],
    )
    labels: Optional[str] = Field(
        None,
        description=(
            "A comma-separated list of freeform labels for flexible categorization beyond the single 'tag' field. "
            "Labels enable multi-dimensional classification of changelog entries. While 'tag' provides "
            "the primary category, labels add supplementary classifications. Example use cases: "
            "Marking sensitive changes: 'pii-data,security-review-required'. "
            "Indicating impact: 'high-impact,requires-downtime'. "
            "Tracking compliance: 'sox-compliant,audit-trail'. "
            "Identifying teams: 'team-billing,reviewed-by-dba'. "
            "Flagging status: 'tested,verified,production-ready'. "
            "Multiple labels are separated by commas without spaces. "
            "Labels are stored as a single string; consider consistent naming conventions across your organization. "
            "Maximum length: 500 characters."
        ),
        examples=["critical,user-data", "schema-change,reviewed", "pii-data,compliance-required", "team-billing,high-impact"],
    )

    class Config:
        from_attributes = True


class ChangelogListResponse(BaseModel):
    """
    Response for listing changelog entries.

    Contains paginated list of changelog entries with metadata.

    JSON representation:
    ```json
    {
        "changelog": [...],
        "pagination": {
            "total": 100,
            "limit": 10,
            "offset": 0
        }
    }
    ```
    """

    changelog: List[ChangelogEntry] = Field(
        ...,
        description="Array of changelog entries matching the query criteria. "
        "Ordered by date_executed (descending by default).",
    )
    pagination: Dict[str, Any] = Field(
        ...,
        description="Pagination metadata. Contains: "
        "'total' (total matching entries), "
        "'limit' (max entries per page), "
        "'offset' (number of entries skipped).",
    )


class StatsByTag(BaseModel):
    """Count of entries grouped by tag."""

    tag: str = Field(..., description="The tag value")
    count: int = Field(..., description="Number of entries with this tag")


class StatsByOperation(BaseModel):
    """Count of entries grouped by operation type."""

    operation: str = Field(..., description="The operation type (INSERT, UPDATE, etc.)")
    count: int = Field(..., description="Number of entries with this operation")


class StatsByTable(BaseModel):
    """Count of entries grouped by table name."""

    table: str = Field(..., description="The table name")
    count: int = Field(..., description="Number of entries affecting this table")


class RecentActivity(BaseModel):
    """Hourly activity count for recent changes."""

    hour: str = Field(..., description="Hour in format 'YYYY-MM-DD HH:00'")
    count: int = Field(..., description="Number of changes in this hour")


class ChangelogStatistics(BaseModel):
    """
    Aggregated statistics about changelog entries.

    Provides summary counts and breakdowns for monitoring and analytics.

    JSON representation:
    ```json
    {
        "totalEntries": 150,
        "byTag": [{"tag": "seed", "count": 50}, {"tag": "migration", "count": 100}],
        "byOperation": [{"operation": "INSERT", "count": 120}],
        "byTable": [{"table": "users", "count": 30}],
        "recentActivity": [{"hour": "2025-12-12 16:00", "count": 5}]
    }
    ```
    """

    totalEntries: int = Field(..., description="Total number of changelog entries")
    byTag: List[Dict[str, Any]] = Field(
        ..., description="Count of entries grouped by tag"
    )
    byOperation: List[Dict[str, Any]] = Field(
        ..., description="Count of entries grouped by operation type (from details.operation)"
    )
    byTable: List[Dict[str, Any]] = Field(
        ..., description="Top 10 tables by change count (from details.table)"
    )
    recentActivity: List[Dict[str, Any]] = Field(
        ..., description="Hourly activity for the last 24 hours"
    )


class ChangelogStatsResponse(BaseModel):
    """Response wrapper for changelog statistics."""

    statistics: ChangelogStatistics = Field(..., description="Changelog statistics")


class ChangelogCreateRequest(BaseModel):
    """
    The request body for creating a new changelog entry.

    Use this resource to record a new database change in the changelog. The request must include
    all required fields and may optionally include additional metadata fields for richer audit trails.

    Required Fields
    ---------------
    The following fields must be provided in every create request:

    | Field | Type | Description |
    |-------|------|-------------|
    | change_id | string | Unique business identifier for this change (1-255 chars) |
    | author | string | Identity of who/what made the change (1-255 chars) |
    | description | string | Human-readable explanation of the change |
    | order_executed | integer | Execution sequence number (>= 0) |

    Optional Fields
    ---------------
    Additional fields for comprehensive audit trails:

    | Field | Type | Description |
    |-------|------|-------------|
    | filename | string | Path to the source file (max 500 chars) |
    | tag | string | Category label: migration, seed, hotfix, etc. (max 100 chars) |
    | checksum | string | Content hash for verification (max 64 chars) |
    | deployment_id | string | Associated deployment identifier (max 100 chars) |
    | rollback_sql | string | SQL statements to reverse this change |
    | details | object | Structured metadata (see ChangelogDetails) |
    | contexts | string | Comma-separated environment contexts (max 500 chars) |
    | labels | string | Comma-separated classification labels (max 500 chars) |

    HTTP Request
    ------------
    ```
    POST /api/dbchangelog
    Content-Type: application/json

    {
        "change_id": "users_insert_001",
        "author": "system",
        "description": "Initial user seed data",
        "order_executed": 1,
        ...
    }
    ```

    Response
    --------
    On success, returns HTTP 200 with the created ChangelogEntry including the auto-generated
    `id` and `date_executed` fields.

    Error Codes
    -----------
    - 409 Conflict: The provided change_id already exists. Use a unique identifier.
    - 422 Unprocessable Entity: Required fields are missing or invalid.

    JSON Representation
    -------------------
    ```json
    {
        "change_id": "users_insert_001",
        "author": "system",
        "description": "Initial user seed data - creates default admin accounts for system bootstrap",
        "order_executed": 1,
        "filename": "seeds/users.py",
        "tag": "seed",
        "details": {
            "table": "users",
            "operation": "INSERT",
            "affected_rows": 100
        },
        "contexts": "production",
        "labels": "critical,user-data"
    }
    ```
    """

    change_id: str = Field(
        ...,
        description=(
            "Required. A unique business identifier for this changelog entry. "
            "This field serves as an idempotency key - the system will reject any request "
            "that attempts to create a duplicate change_id with HTTP 409 Conflict. "
            "This design allows clients to safely retry failed requests without creating duplicates. "
            "Recommended naming conventions: "
            "'{table}_{operation}_{sequence}' for data changes (e.g., 'users_insert_001'), "
            "'{type}_v{version}' for migrations (e.g., 'migration_v1.2.0'), "
            "'{scope}_{date}_{sequence}' for hotfixes (e.g., 'billing_2025_12_12_001'). "
            "Must be between 1 and 255 characters. Must be unique across all entries."
        ),
        min_length=1,
        max_length=255,
        examples=["users_insert_001", "migration_v1.0.0", "seed_transactions_batch1"],
    )
    author: str = Field(
        ...,
        description=(
            "Required. The identity of the user, service, or automated process responsible for this change. "
            "This field is essential for audit trails and accountability. "
            "Acceptable values include: "
            "usernames (e.g., 'john.doe'), "
            "email addresses (e.g., 'admin@company.com'), "
            "service accounts (e.g., 'migration-service'), "
            "system identifiers (e.g., 'cron-nightly-sync'). "
            "For automated pipelines, use a descriptive name that identifies the process. "
            "Must be between 1 and 255 characters."
        ),
        min_length=1,
        max_length=255,
        examples=["system", "admin", "migration-service", "john.doe@company.com"],
    )
    description: str = Field(
        ...,
        description=(
            "Required. A clear, human-readable explanation of what this database change accomplishes. "
            "The description should enable someone unfamiliar with the change to understand its purpose. "
            "Writing guidelines: "
            "1) Start with an action verb (Create, Add, Update, Remove, Migrate, Seed). "
            "2) Specify the target (table name, index, column). "
            "3) Include context about why if relevant. "
            "Good examples: "
            "'Create users table with core identity and authentication fields', "
            "'Add composite index on (user_id, created_at) to optimize transaction queries', "
            "'Seed initial admin accounts for system bootstrap'. "
            "Avoid vague descriptions. Minimum 1 character; no maximum length."
        ),
        min_length=1,
        examples=[
            "Create users table with authentication fields",
            "Add index on email column for faster lookups",
            "Seed initial admin user accounts",
        ],
    )
    order_executed: int = Field(
        ...,
        description=(
            "Required. The execution sequence number for this change within a batch or deployment. "
            "When multiple changes are applied together, this field determines their order. "
            "Lower numbers execute first (e.g., order 1 runs before order 2). "
            "This is critical for maintaining referential integrity - a table must exist before "
            "data can be inserted, an index must be created on an existing column, etc. "
            "For standalone changes not part of a batch, use 1 as the default value. "
            "Must be a non-negative integer (0 or greater)."
        ),
        ge=0,
        examples=[1, 2, 3, 10],
    )
    filename: Optional[str] = Field(
        None,
        description=(
            "Optional. The path or name of the source file that contains or triggered this change. "
            "Providing this field creates traceability from the changelog entry back to source code, "
            "which is invaluable for debugging and code review. "
            "Examples: 'migrations/001_create_users.sql', 'seeds/initial_data.py', "
            "'scripts/backfill_user_emails.sql', 'src/services/user_service.py'. "
            "Maximum length: 500 characters."
        ),
        max_length=500,
        examples=["migrations/001_create_users.sql", "seeds/initial_data.py"],
    )
    tag: Optional[str] = Field(
        None,
        description=(
            "Optional. A category label for grouping related changelog entries. "
            "Recommended tag values: "
            "'migration' - Schema version changes. "
            "'seed' - Data population operations. "
            "'hotfix' - Emergency production fixes. "
            "'rollback' - Changes that revert previous modifications. "
            "'manual' - Ad-hoc changes outside normal processes. "
            "'cleanup' - Maintenance operations. "
            "'backfill' - Retroactive data population. "
            "Maximum length: 100 characters. Use 'labels' for multiple classifications."
        ),
        max_length=100,
        examples=["migration", "seed", "hotfix", "rollback"],
    )
    checksum: Optional[str] = Field(
        None,
        description=(
            "Optional. A cryptographic hash of the change content for integrity verification. "
            "Used to detect if a change has been modified after recording. "
            "Common formats: MD5 (32 chars), SHA-1 (40 chars), SHA-256 (64 chars). "
            "Recommended format: include algorithm prefix (e.g., 'sha256:abc123...'). "
            "Maximum length: 64 characters."
        ),
        max_length=64,
        examples=["sha256:a1b2c3d4e5f6", "md5:d41d8cd98f00b204"],
    )
    deployment_id: Optional[str] = Field(
        None,
        description=(
            "Optional. An identifier linking this change to a specific deployment or release. "
            "Enables querying all database changes associated with a particular deployment. "
            "Common formats: 'deploy-YYYY-MM-DD', 'release-vX.Y.Z', 'pr-1234', 'commit-abc123'. "
            "Maximum length: 100 characters."
        ),
        max_length=100,
        examples=["deploy-2025-12-12", "release-v1.2.0", "pr-1234"],
    )
    rollback_sql: Optional[str] = Field(
        None,
        description=(
            "Optional but highly recommended. SQL statement(s) to reverse this change. "
            "Providing rollback SQL enables rapid recovery if a change causes issues. "
            "Guidelines: "
            "INSERT -> 'DELETE FROM table WHERE condition', "
            "UPDATE -> 'UPDATE table SET col = old_value WHERE condition', "
            "CREATE TABLE -> 'DROP TABLE IF EXISTS table_name', "
            "ADD COLUMN -> 'ALTER TABLE DROP COLUMN column_name'. "
            "Separate multiple statements with semicolons. No maximum length."
        ),
        examples=[
            "DELETE FROM users WHERE created_by = 'seed';",
            "DROP INDEX IF EXISTS idx_email;",
        ],
    )
    details: Optional[Dict[str, Any]] = Field(
        None,
        description=(
            "Optional. A structured JSON object with machine-readable metadata about the change. "
            "Enables advanced filtering by table name, operation type, etc. "
            "Recommended structure: { 'table': 'users', 'operation': 'INSERT', 'affected_rows': 100 }. "
            "See ChangelogDetails schema for standard fields. "
            "Any valid JSON object is accepted."
        ),
        examples=[
            {"table": "users", "operation": "INSERT", "affected_rows": 100},
            {"table": "bills", "operation": "UPDATE", "affected_rows": 5, "old_values": {"status": "pending"}},
        ],
    )
    contexts: Optional[str] = Field(
        None,
        description=(
            "Optional. Comma-separated list of execution environments or contexts. "
            "Tags the change with where it was applied: 'production', 'staging', 'development', 'test'. "
            "Multiple contexts: 'staging,production'. No spaces between values. "
            "Maximum length: 500 characters."
        ),
        max_length=500,
        examples=["production", "staging,production", "development"],
    )
    labels: Optional[str] = Field(
        None,
        description=(
            "Optional. Comma-separated list of freeform labels for additional classification. "
            "Unlike 'tag' (single value), labels allow multi-dimensional categorization. "
            "Examples: 'critical,user-data', 'pii,compliance-required', 'team-billing,reviewed'. "
            "No spaces between values. Maximum length: 500 characters."
        ),
        max_length=500,
        examples=["critical,user-data", "pii,compliance-required"],
    )


class ChangelogUpdateRequest(BaseModel):
    """
    The request body for updating an existing changelog entry.

    Use this resource to modify the metadata of a previously recorded changelog entry.
    Only fields included in the request body will be updated; omitted fields retain their
    current values. This enables partial updates without requiring the complete entry.

    Update Behavior
    ---------------
    - Fields present in the request body are updated to the new value.
    - Fields omitted from the request body remain unchanged.
    - To clear a field, provide an empty string "" (for string fields) or null may work for some fields.
    - The `id` field is required to identify which entry to update.
    - The `change_id` cannot be modified (it is immutable after creation).
    - The `date_executed` cannot be modified (it is system-generated).

    Required Fields
    ---------------

    | Field | Type | Description |
    |-------|------|-------------|
    | id | integer | The database ID of the entry to update |

    Optional Fields (all update the corresponding entry field)
    ----------------------------------------------------------

    | Field | Type | Description |
    |-------|------|-------------|
    | author | string | New author value (max 255 chars) |
    | filename | string | New source file path (max 500 chars) |
    | description | string | New human-readable description |
    | tag | string | New category tag (max 100 chars) |
    | checksum | string | New content hash (max 64 chars) |
    | deployment_id | string | New deployment identifier (max 100 chars) |
    | rollback_sql | string | New rollback SQL statements |
    | details | object | New structured metadata (replaces entire object) |
    | contexts | string | New execution contexts (max 500 chars) |
    | labels | string | New classification labels (max 500 chars) |

    HTTP Request
    ------------
    ```
    PUT /api/dbchangelog
    Content-Type: application/json

    {
        "id": 42,
        "description": "Updated description with more details",
        "tag": "hotfix"
    }
    ```

    Response
    --------
    On success, returns HTTP 200 with the complete updated ChangelogEntry, including
    both the modified fields and unchanged fields.

    Error Codes
    -----------
    - 404 Not Found: No changelog entry exists with the specified ID.
    - 422 Unprocessable Entity: The required `id` field is missing or invalid.

    Example: Partial Update
    -----------------------
    To update only the tag and description of entry #42:

    ```json
    {
        "id": 42,
        "tag": "hotfix",
        "description": "Emergency fix for user authentication bug"
    }
    ```

    All other fields (author, filename, details, etc.) remain unchanged.

    Example: Update Details Object
    ------------------------------
    To replace the entire details object:

    ```json
    {
        "id": 42,
        "details": {
            "table": "users",
            "operation": "UPDATE",
            "affected_rows": 150,
            "new_values": {"status": "active"}
        }
    }
    ```

    Note: The details field is replaced entirely, not merged with existing values.
    """

    id: int = Field(
        ...,
        description=(
            "Required. The unique numeric ID of the changelog entry to update. "
            "This is the system-generated primary key returned when the entry was created. "
            "The ID must reference an existing entry in the changelog table; if no entry exists "
            "with the specified ID, the request will fail with HTTP 404 Not Found. "
            "Use the GET /api/dbchangelog endpoint to find the ID of the entry you want to update."
        ),
        examples=[1, 42, 100, 15678],
    )
    author: Optional[str] = Field(
        None,
        description=(
            "Optional. The new value for the author field. "
            "Use this to correct or update the identity of who made the change. "
            "If omitted, the current author value remains unchanged. "
            "Maximum length: 255 characters."
        ),
        max_length=255,
        examples=["admin", "migration-service", "corrected-username@company.com"],
    )
    filename: Optional[str] = Field(
        None,
        description=(
            "Optional. The new value for the filename field. "
            "Updates the path or name of the source file associated with this change. "
            "If omitted, the current filename value remains unchanged. "
            "Maximum length: 500 characters."
        ),
        max_length=500,
        examples=["migrations/002_add_index.sql", "scripts/fix_user_data.py"],
    )
    description: Optional[str] = Field(
        None,
        description=(
            "Optional. The new human-readable description for this changelog entry. "
            "Use this to clarify, correct, or expand the original description. "
            "The description should clearly explain what the change does and why. "
            "If omitted, the current description remains unchanged."
        ),
        examples=[
            "Updated: Add composite index for performance optimization",
            "Corrected description: This change modifies billing data, not user data",
        ],
    )
    tag: Optional[str] = Field(
        None,
        description=(
            "Optional. The new category tag for this changelog entry. "
            "Use this to reclassify the change into a different category. "
            "Common values: 'migration', 'seed', 'hotfix', 'rollback', 'manual'. "
            "If omitted, the current tag remains unchanged. "
            "Maximum length: 100 characters."
        ),
        max_length=100,
        examples=["hotfix", "rollback", "verified"],
    )
    checksum: Optional[str] = Field(
        None,
        description=(
            "Optional. The new checksum value for content verification. "
            "Use this to update the hash if the underlying content was corrected. "
            "If omitted, the current checksum remains unchanged. "
            "Maximum length: 64 characters."
        ),
        max_length=64,
        examples=["sha256:updated_hash_value", "md5:new_checksum"],
    )
    deployment_id: Optional[str] = Field(
        None,
        description=(
            "Optional. The new deployment or release identifier. "
            "Use this to associate the change with a different deployment. "
            "If omitted, the current deployment_id remains unchanged. "
            "Maximum length: 100 characters."
        ),
        max_length=100,
        examples=["deploy-2025-12-13", "release-v1.2.1", "hotfix-emergency-001"],
    )
    rollback_sql: Optional[str] = Field(
        None,
        description=(
            "Optional. The new SQL statement(s) to reverse this change. "
            "Use this to add, correct, or improve the rollback procedure. "
            "If omitted, the current rollback_sql remains unchanged. "
            "No maximum length - can accommodate complex rollback scripts."
        ),
        examples=[
            "DROP INDEX IF EXISTS idx_email;",
            "DELETE FROM users WHERE created_at > '2025-12-12';",
        ],
    )
    details: Optional[Dict[str, Any]] = Field(
        None,
        description=(
            "Optional. The new structured metadata object for this change. "
            "IMPORTANT: This field performs a complete replacement, not a merge. "
            "The entire existing details object will be replaced with the provided value. "
            "To update a single field within details while preserving others, you must "
            "include all desired fields in the new object. "
            "If omitted, the current details remain unchanged."
        ),
        examples=[
            {"table": "users", "operation": "UPDATE", "affected_rows": 5},
            {"table": "bills", "operation": "DELETE", "affected_rows": 100, "reason": "cleanup"},
        ],
    )
    contexts: Optional[str] = Field(
        None,
        description=(
            "Optional. The new comma-separated list of execution contexts. "
            "Use this to update which environments this change applies to. "
            "If omitted, the current contexts remain unchanged. "
            "Maximum length: 500 characters."
        ),
        max_length=500,
        examples=["production", "staging,production", "all-environments"],
    )
    labels: Optional[str] = Field(
        None,
        description=(
            "Optional. The new comma-separated list of classification labels. "
            "Use this to update the categorization of this change. "
            "If omitted, the current labels remain unchanged. "
            "Maximum length: 500 characters."
        ),
        max_length=500,
        examples=["verified,production-ready", "needs-review,high-priority"],
    )


class ChangelogDeleteResponse(BaseModel):
    """
    Response for delete operations.

    JSON representation:
    ```json
    {
        "message": "Changelog entry deleted successfully",
        "deleted_count": 1
    }
    ```
    """

    message: str = Field(
        ...,
        description="Human-readable success message.",
        examples=["Changelog entry deleted successfully"],
    )
    deleted_count: Optional[int] = Field(
        None,
        description="Number of entries deleted. Only present for bulk delete operations.",
        examples=[1, 50],
    )


class ChangelogCreateResponse(BaseModel):
    """
    Response for create operations.

    JSON representation:
    ```json
    {
        "message": "Changelog entry created successfully",
        "changelog": {...}
    }
    ```
    """

    message: str = Field(
        ...,
        description="Human-readable success message.",
    )
    changelog: ChangelogEntry = Field(
        ...,
        description="The newly created changelog entry.",
    )


class ChangelogUpdateResponse(BaseModel):
    """
    Response for update operations.

    JSON representation:
    ```json
    {
        "message": "Changelog entry updated successfully",
        "changelog": {...}
    }
    ```
    """

    message: str = Field(
        ...,
        description="Human-readable success message.",
    )
    changelog: ChangelogEntry = Field(
        ...,
        description="The updated changelog entry.",
    )


class ChangelogGetResponse(BaseModel):
    """
    Response for getting a single changelog entry.

    JSON representation:
    ```json
    {
        "changelog": {...}
    }
    ```
    """

    changelog: ChangelogEntry = Field(
        ...,
        description="The requested changelog entry.",
    )


# =============================================================================
# Helper Functions
# =============================================================================


def _model_to_dict(entry: DbChangelog) -> Dict[str, Any]:
    """Convert a DbChangelog model to a dictionary with camelCase fields and hash-based id."""
    import hashlib
    
    # Generate hash-based id from change_id (MD5 hash, 32 hex characters)
    id_hash = hashlib.md5(entry.change_id.encode()).hexdigest()
    
    # Parse details JSON if present
    details = None
    if entry.details:
        try:
            details = json.loads(entry.details)
        except json.JSONDecodeError:
            details = entry.details
    
    # Convert to camelCase format matching desired response structure
    result = {
        "id": id_hash,
        "changeId": entry.change_id,
        "author": entry.author,
        "filename": entry.filename,
        "dateExecuted": entry.date_executed.isoformat() + "Z" if entry.date_executed else None,
        "orderExecuted": entry.order_executed,
        "description": entry.description,
        "tag": entry.tag,
        "checksum": entry.checksum,
        "deploymentId": entry.deployment_id,
        "rollbackSql": entry.rollback_sql,
        "details": details,
        "liquibaseVersion": entry.liquibase_version,
        "contexts": entry.contexts,
        "labels": entry.labels,
        "createdAt": entry.created_at.isoformat() + "Z" if entry.created_at else None,
        "updatedAt": entry.updated_at.isoformat() + "Z" if entry.updated_at else None,
    }

    return result


# =============================================================================
# API Endpoints
# =============================================================================


@router.get(
    "",
    response_model=None,  # Returns ChangelogListResponse or ChangelogStatsResponse based on ?stats param
    summary="List changelog entries",
    description="""
Retrieves a paginated list of database changelog entries with comprehensive filtering and sorting options.

This endpoint is the primary method for querying the changelog. It supports filtering by multiple criteria,
pagination for large result sets, and can optionally return aggregated statistics instead of individual entries.

## HTTP Request

```
GET /api/dbchangelog
```

## Query Parameters

All query parameters are optional. When no parameters are provided, the endpoint returns all changelog
entries sorted by `date_executed` in descending order (newest first).

### Filtering Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| tag | string | No | Filter by tag value. Returns only entries where the `tag` field exactly matches the provided value. Example: `?tag=seed` returns all seed operations. |
| author | string | No | Filter by author. Returns only entries created by the specified author. Exact match is required. Example: `?author=system`. |
| table | string | No | Filter by affected table name. Queries the `details.table` JSON field. Returns entries that modified the specified table. Example: `?table=users`. |
| operation | string | No | Filter by operation type. Queries the `details.operation` JSON field. Valid values: INSERT, UPDATE, DELETE, CREATE, ALTER, DROP. Example: `?operation=INSERT`. |
| changeIdPrefix | string | No | Filter by change_id prefix. Returns entries where `change_id` starts with the specified string. Useful for finding related changes. Example: `?changeIdPrefix=users_` returns all user-related changes. |
| dateFrom | string | No | Filter by minimum date. Returns entries executed on or after this timestamp. Format: ISO 8601 (e.g., `2025-12-01T00:00:00Z` or `2025-12-01`). |
| dateTo | string | No | Filter by maximum date. Returns entries executed on or before this timestamp. Format: ISO 8601. |

### Pagination Parameters

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| limit | integer | No | None (all) | Maximum number of entries to return. Valid range: 1-1000. When not specified, returns all matching entries. |
| offset | integer | No | 0 | Number of entries to skip before returning results. Use with `limit` for pagination. |
| orderBy | string | No | desc | Sort direction for `date_executed`. Values: `asc` (oldest first) or `desc` (newest first). |

### Statistics Mode

| Parameter | Type | Description |
|-----------|------|-------------|
| stats | string | When set to `true`, returns aggregated statistics instead of individual entries. See Statistics Response section below. |

## Response Body

### Standard Response (ChangelogListResponse)

When `stats` is not set to `true`, the response contains:

| Field | Type | Description |
|-------|------|-------------|
| changelog | array | Array of ChangelogEntry objects matching the query criteria. Each entry contains the full changelog record. |
| pagination | object | Pagination metadata with `total` (total matching entries), `limit` (requested limit or null), and `offset` (number skipped). |

### Statistics Response (ChangelogStatsResponse)

When `?stats=true` is provided, the response contains aggregated statistics:

| Field | Type | Description |
|-------|------|-------------|
| statistics.totalEntries | integer | Total count of all changelog entries. |
| statistics.byTag | array | Breakdown of entry counts grouped by tag value. |
| statistics.byOperation | array | Breakdown of entry counts grouped by operation type (from details.operation). |
| statistics.byTable | array | Top 10 tables by change count (from details.table). |
| statistics.recentActivity | array | Hourly entry counts for the last 24 hours. |

## Example Requests

**Get all entries:**
```
GET /api/dbchangelog
```

**Filter by tag with pagination:**
```
GET /api/dbchangelog?tag=seed&limit=10&offset=0
```

**Find changes to a specific table:**
```
GET /api/dbchangelog?table=users&operation=INSERT
```

**Get entries within a date range:**
```
GET /api/dbchangelog?dateFrom=2025-12-01&dateTo=2025-12-31&orderBy=asc
```

**Get statistics:**
```
GET /api/dbchangelog?stats=true
```

## Error Responses

| Code | Description |
|------|-------------|
| 400 | Bad Request - Invalid query parameter value (e.g., malformed ISO 8601 date). |
| 500 | Internal Server Error - Database query failed. |
    """,
    responses={
        200: {
            "description": "Successfully retrieved changelog entries or statistics. The response format depends on whether the `stats` parameter is set to `true`.",
            "content": {
                "application/json": {
                    "examples": {
                        "list_response": {
                            "summary": "Standard list response with pagination",
                            "description": "Returns an array of changelog entries matching the query criteria along with pagination metadata.",
                            "value": {
                                "changelog": [
                                    {
                                        "id": 1,
                                        "change_id": "users_insert_001",
                                        "author": "system",
                                        "filename": "seeds/users.py",
                                        "date_executed": "2025-12-12T16:36:26.783223",
                                        "order_executed": 1,
                                        "description": "Initial user seed data",
                                        "tag": "seed",
                                        "checksum": "sha256:a1b2c3d4",
                                        "deployment_id": "deploy-2025-12-12",
                                        "rollback_sql": "DELETE FROM users WHERE created_by = 'seed';",
                                        "details": {"table": "users", "operation": "INSERT", "affected_rows": 100},
                                        "contexts": "production",
                                        "labels": "critical,user-data"
                                    }
                                ],
                                "pagination": {"total": 1, "limit": 10, "offset": 0},
                            },
                        },
                        "statistics_response": {
                            "summary": "Statistics response when ?stats=true",
                            "description": "Returns aggregated statistics about all changelog entries.",
                            "value": {
                                "statistics": {
                                    "totalEntries": 150,
                                    "byTag": [
                                        {"tag": "seed", "count": 80},
                                        {"tag": "migration", "count": 50},
                                        {"tag": "hotfix", "count": 20}
                                    ],
                                    "byOperation": [
                                        {"operation": "INSERT", "count": 100},
                                        {"operation": "UPDATE", "count": 40},
                                        {"operation": "DELETE", "count": 10}
                                    ],
                                    "byTable": [
                                        {"table": "users", "count": 50},
                                        {"table": "transactions", "count": 40},
                                        {"table": "bills", "count": 30}
                                    ],
                                    "recentActivity": [
                                        {"hour": "2025-12-12 16:00", "count": 15},
                                        {"hour": "2025-12-12 15:00", "count": 8}
                                    ],
                                }
                            },
                        },
                        "empty_response": {
                            "summary": "Empty result set",
                            "description": "Returned when no entries match the query criteria.",
                            "value": {
                                "changelog": [],
                                "pagination": {"total": 0, "limit": None, "offset": 0}
                            },
                        },
                    }
                }
            },
        },
        400: {
            "description": "Bad Request - One or more query parameters contain invalid values.",
            "content": {
                "application/json": {
                    "example": {
                        "detail": "Invalid dateFrom format. Use ISO 8601 format (e.g., '2025-12-01T00:00:00Z')."
                    }
                }
            },
        },
    },
)
async def get_changelog(
    tag: Optional[str] = Query(
        None,
        description="Filter by tag. Returns only entries with this exact tag value.",
        examples=["seed", "migration", "hotfix"],
    ),
    author: Optional[str] = Query(
        None,
        description="Filter by author. Returns only entries created by this author.",
        examples=["system", "admin"],
    ),
    table: Optional[str] = Query(
        None,
        description="Filter by table name (from details.table JSON field). "
        "Returns entries that affected this specific table.",
        examples=["users", "bills", "transactions"],
    ),
    operation: Optional[str] = Query(
        None,
        description="Filter by operation type (from details.operation JSON field). "
        "Supported values: INSERT, UPDATE, DELETE, CREATE, ALTER, DROP.",
        examples=["INSERT", "UPDATE", "DELETE"],
    ),
    change_id_prefix: Optional[str] = Query(
        None,
        alias="changeIdPrefix",
        description="Filter by change_id prefix. Returns entries where change_id starts with this value.",
        examples=["users_", "migration_v1"],
    ),
    date_from: Optional[str] = Query(
        None,
        alias="dateFrom",
        description="Filter entries executed on or after this date. "
        "Format: ISO 8601 (e.g., '2025-12-01T00:00:00Z' or '2025-12-01').",
        examples=["2025-12-01T00:00:00Z", "2025-12-01"],
    ),
    date_to: Optional[str] = Query(
        None,
        alias="dateTo",
        description="Filter entries executed on or before this date. "
        "Format: ISO 8601.",
        examples=["2025-12-31T23:59:59Z"],
    ),
    limit: Optional[int] = Query(
        None,
        description="Maximum number of entries to return. "
        "If not specified, returns all matching entries.",
        ge=1,
        le=1000,
        examples=[10, 50, 100],
    ),
    offset: Optional[int] = Query(
        0,
        description="Number of entries to skip for pagination. Default: 0.",
        ge=0,
        examples=[0, 10, 100],
    ),
    order_by: Literal["asc", "desc"] = Query(
        "desc",
        alias="orderBy",
        description="Sort order by date_executed. 'desc' (newest first) or 'asc' (oldest first). Default: 'desc'.",
    ),
    stats: Optional[str] = Query(
        None,
        description="Set to 'true' to return aggregated statistics instead of individual entries.",
        examples=["true"],
    ),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """List changelog entries with filtering and pagination."""
    # Return statistics if requested
    if stats == "true":
        return _get_statistics(db)

    # Build base query
    query = db.query(DbChangelog)

    # Apply filters
    if tag:
        query = query.filter(DbChangelog.tag == tag)

    if author:
        query = query.filter(DbChangelog.author == author)

    if change_id_prefix:
        query = query.filter(DbChangelog.change_id.like(f"{change_id_prefix}%"))

    if date_from:
        try:
            from_dt = datetime.fromisoformat(date_from.replace("Z", "+00:00"))
            query = query.filter(DbChangelog.date_executed >= from_dt)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="Invalid dateFrom format. Use ISO 8601 format (e.g., '2025-12-01T00:00:00Z').",
            ) from None

    if date_to:
        try:
            to_dt = datetime.fromisoformat(date_to.replace("Z", "+00:00"))
            query = query.filter(DbChangelog.date_executed <= to_dt)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="Invalid dateTo format. Use ISO 8601 format.",
            ) from None

    # Filter by table or operation (requires JSON extraction for SQLite)
    if table or operation:
        conditions = []
        params: Dict[str, Any] = {}

        if table:
            conditions.append("json_extract(details, '$.table') = :table_filter")
            params["table_filter"] = table

        if operation:
            conditions.append("json_extract(details, '$.operation') = :operation_filter")
            params["operation_filter"] = operation

        if conditions:
            query = query.filter(text(" AND ".join(conditions)).bindparams(**params))

    # Get total count before pagination
    total = query.count()

    # Apply ordering
    if order_by == "desc":
        query = query.order_by(desc(DbChangelog.date_executed), desc(DbChangelog.order_executed))
    else:
        query = query.order_by(DbChangelog.date_executed, DbChangelog.order_executed)

    # Apply pagination
    if limit:
        query = query.limit(limit)
    if offset:
        query = query.offset(offset)

    # Execute query
    entries = query.all()

    # Convert to response format
    changelog = [_model_to_dict(entry) for entry in entries]

    return {
        "changelog": changelog,
        "pagination": {
            "total": total,
            "limit": limit,
            "offset": offset or 0,
        },
    }


def _get_statistics(db: Session) -> Dict[str, Any]:
    """Get changelog statistics."""
    total_entries = db.query(func.count(DbChangelog.id)).scalar() or 0

    by_tag_query = (
        db.query(DbChangelog.tag, func.count(DbChangelog.id).label("count"))
        .filter(DbChangelog.tag.isnot(None))
        .group_by(DbChangelog.tag)
        .all()
    )
    by_tag = [{"tag": row[0], "count": row[1]} for row in by_tag_query]

    by_operation_raw = db.execute(
        text("""
            SELECT json_extract(details, '$.operation') as operation, COUNT(*) as count
            FROM dbchangelog
            WHERE details IS NOT NULL
              AND json_extract(details, '$.operation') IS NOT NULL
            GROUP BY json_extract(details, '$.operation')
        """)
    ).fetchall()
    by_operation = [{"operation": row[0], "count": row[1]} for row in by_operation_raw]

    by_table_raw = db.execute(
        text("""
            SELECT json_extract(details, '$.table') as "table", COUNT(*) as count
            FROM dbchangelog
            WHERE details IS NOT NULL
              AND json_extract(details, '$.table') IS NOT NULL
            GROUP BY json_extract(details, '$.table')
            ORDER BY count DESC
            LIMIT 10
        """)
    ).fetchall()
    by_table = [{"table": row[0], "count": row[1]} for row in by_table_raw]

    recent_activity_raw = db.execute(
        text("""
            SELECT strftime('%Y-%m-%d %H:00', date_executed) as hour, COUNT(*) as count
            FROM dbchangelog
            WHERE date_executed >= datetime('now', '-24 hours')
            GROUP BY strftime('%Y-%m-%d %H:00', date_executed)
            ORDER BY hour DESC
        """)
    ).fetchall()
    recent_activity = [{"hour": row[0], "count": row[1]} for row in recent_activity_raw]

    return {
        "statistics": {
            "totalEntries": total_entries,
            "byTag": by_tag,
            "byOperation": by_operation,
            "byTable": by_table,
            "recentActivity": recent_activity,
        }
    }


@router.post(
    "",
    response_model=ChangelogCreateResponse,
    summary="Create a changelog entry",
    description="""
Creates a new changelog entry to record a database modification event.

Use this method to add a new entry to the database changelog whenever a database change occurs.
Each entry serves as a permanent audit record that captures what changed, when, who made the change,
and how to reverse it if necessary.

## HTTP Request

```
POST /api/dbchangelog
Content-Type: application/json
```

## Request Body

The request body must be a JSON object containing the changelog entry data.
See the ChangelogCreateRequest schema for the complete field specification.

### Required Fields

| Field | Type | Validation | Description |
|-------|------|------------|-------------|
| change_id | string | 1-255 chars, unique | Business identifier for this change. Must be unique across all entries. If a duplicate is provided, the request fails with HTTP 409. |
| author | string | 1-255 chars | Identity of the user, service, or process that made the change. |
| description | string | 1+ chars | Human-readable explanation of what the change does. |
| order_executed | integer | >= 0 | Execution sequence number within a batch of related changes. |

### Optional Fields

| Field | Type | Validation | Description |
|-------|------|------------|-------------|
| filename | string | max 500 chars | Path to the source file that triggered this change. |
| tag | string | max 100 chars | Category label (e.g., 'migration', 'seed', 'hotfix'). |
| checksum | string | max 64 chars | Hash of the change content for verification. |
| deployment_id | string | max 100 chars | Associated deployment or release identifier. |
| rollback_sql | string | no limit | SQL statement(s) to reverse this change. |
| details | object | valid JSON | Structured metadata (table, operation, affected_rows, etc.). |
| contexts | string | max 500 chars | Comma-separated environment contexts. |
| labels | string | max 500 chars | Comma-separated classification labels. |

## Response Body

On success, returns a JSON object containing:

| Field | Type | Description |
|-------|------|-------------|
| message | string | Confirmation message: "Changelog entry created successfully" |
| changelog | object | The complete ChangelogEntry that was created, including auto-generated `id` and `date_executed` fields. |

## Idempotency

The `change_id` field serves as an idempotency key. If you attempt to create an entry with a `change_id`
that already exists, the request will fail with HTTP 409 Conflict. This design allows clients to safely
retry failed requests without risking duplicate entries.

## Example Request

```json
{
    "change_id": "users_insert_001",
    "author": "migration-service",
    "description": "Create initial admin user accounts for system bootstrap",
    "order_executed": 1,
    "filename": "seeds/users.py",
    "tag": "seed",
    "details": {
        "table": "users",
        "operation": "INSERT",
        "affected_rows": 5
    },
    "contexts": "production",
    "labels": "critical,user-data"
}
```

## Example Response

```json
{
    "message": "Changelog entry created successfully",
    "changelog": {
        "id": 42,
        "change_id": "users_insert_001",
        "author": "migration-service",
        "filename": "seeds/users.py",
        "date_executed": "2025-12-12T16:36:26.783223",
        "order_executed": 1,
        "description": "Create initial admin user accounts for system bootstrap",
        "tag": "seed",
        "checksum": null,
        "deployment_id": null,
        "rollback_sql": null,
        "details": {"table": "users", "operation": "INSERT", "affected_rows": 5},
        "contexts": "production",
        "labels": "critical,user-data"
    }
}
```

## Error Responses

| Code | Description | Resolution |
|------|-------------|------------|
| 409 | Conflict - A changelog entry with this change_id already exists. | Use a unique change_id value, or update the existing entry using PUT. |
| 422 | Unprocessable Entity - Required fields are missing or field validation failed. | Check that all required fields (change_id, author, description, order_executed) are provided with valid values. |
    """,
    responses={
        200: {
            "description": "Changelog entry created successfully. Returns the complete entry with auto-generated fields.",
            "content": {
                "application/json": {
                    "example": {
                        "message": "Changelog entry created successfully",
                        "changelog": {
                            "id": 42,
                            "change_id": "users_insert_001",
                            "author": "system",
                            "filename": "seeds/users.py",
                            "date_executed": "2025-12-12T16:36:26.783223",
                            "order_executed": 1,
                            "description": "Initial user seed data",
                            "tag": "seed",
                            "details": {"table": "users", "operation": "INSERT", "affected_rows": 100}
                        }
                    }
                }
            },
        },
        409: {
            "description": "Conflict - The provided change_id already exists in the changelog.",
            "content": {
                "application/json": {
                    "example": {
                        "detail": "Change with ID 'users_insert_001' already exists. Use a unique change_id or update the existing entry."
                    }
                }
            },
        },
        422: {
            "description": "Unprocessable Entity - Request validation failed due to missing or invalid fields.",
            "content": {
                "application/json": {
                    "example": {
                        "detail": [
                            {"loc": ["body", "change_id"], "msg": "field required", "type": "value_error.missing"}
                        ]
                    }
                }
            },
        },
    },
)
async def create_changelog(
    request: ChangelogCreateRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Create a new changelog entry."""
    existing = db.query(DbChangelog).filter(DbChangelog.change_id == request.change_id).first()
    if existing:
        raise HTTPException(
            status_code=409,
            detail=f"Change with ID '{request.change_id}' already exists. "
            "Use a unique change_id or update the existing entry.",
        )

    details_str = json.dumps(request.details) if request.details else None

    entry = DbChangelog(
        change_id=request.change_id,
        author=request.author,
        filename=request.filename,
        order_executed=request.order_executed,
        description=request.description,
        tag=request.tag,
        checksum=request.checksum,
        deployment_id=request.deployment_id,
        rollback_sql=request.rollback_sql,
        details=details_str,
        contexts=request.contexts,
        labels=request.labels,
    )

    db.add(entry)
    db.commit()
    db.refresh(entry)

    return {
        "message": "Changelog entry created successfully",
        "changelog": _model_to_dict(entry),
    }


@router.put(
    "",
    response_model=ChangelogUpdateResponse,
    summary="Update a changelog entry",
    description="""
Updates an existing changelog entry with new field values.

Use this method to modify the metadata of a previously recorded changelog entry. This is a partial update
operation - only fields included in the request body are modified; omitted fields retain their current values.

## HTTP Request

```
PUT /api/dbchangelog
Content-Type: application/json
```

## Request Body

The request body must be a JSON object containing the `id` of the entry to update and any fields to modify.
See the ChangelogUpdateRequest schema for complete field specifications.

### Required Fields

| Field | Type | Validation | Description |
|-------|------|------------|-------------|
| id | integer | must exist | The database ID of the changelog entry to update. This is the auto-generated primary key, not the change_id. |

### Optional Fields (Partial Update)

Any of the following fields can be included to update their values:

| Field | Type | Validation | Description |
|-------|------|------------|-------------|
| author | string | max 255 chars | New author value. |
| filename | string | max 500 chars | New source file path. |
| description | string | min 1 char | New description text. |
| tag | string | max 100 chars | New category tag. |
| checksum | string | max 64 chars | New content checksum. |
| deployment_id | string | max 100 chars | New deployment identifier. |
| rollback_sql | string | no limit | New rollback SQL statements. |
| details | object | valid JSON | New structured metadata. **Note:** This replaces the entire details object. |
| contexts | string | max 500 chars | New execution contexts (comma-separated). |
| labels | string | max 500 chars | New classification labels (comma-separated). |

## Immutable Fields

The following fields cannot be modified after creation:

| Field | Reason |
|-------|--------|
| change_id | Serves as immutable business identifier and idempotency key. |
| date_executed | System-generated timestamp must remain accurate for audit purposes. |
| order_executed | Execution order is fixed at creation time. |

## Update Semantics

- **Partial Update:** Only fields present in the request body are modified.
- **Null vs Omitted:** Omitting a field leaves it unchanged. Setting a string field to `""` (empty string) clears it.
- **Details Replacement:** The `details` field is completely replaced, not merged. Include all desired fields.

## Response Body

On success, returns a JSON object containing:

| Field | Type | Description |
|-------|------|-------------|
| message | string | Confirmation message: "Changelog entry updated successfully" |
| changelog | object | The complete ChangelogEntry with all current values (both modified and unchanged fields). |

## Example Request

Update the tag and description of entry #42:

```json
{
    "id": 42,
    "tag": "hotfix",
    "description": "Emergency fix for user authentication - corrected password validation logic"
}
```

## Example Response

```json
{
    "message": "Changelog entry updated successfully",
    "changelog": {
        "id": 42,
        "change_id": "users_auth_fix_001",
        "author": "admin",
        "filename": "patches/auth_fix.sql",
        "date_executed": "2025-12-12T16:36:26.783223",
        "order_executed": 1,
        "description": "Emergency fix for user authentication - corrected password validation logic",
        "tag": "hotfix",
        "checksum": null,
        "deployment_id": null,
        "rollback_sql": null,
        "details": {"table": "users", "operation": "UPDATE"},
        "contexts": "production",
        "labels": "critical,security"
    }
}
```

## Error Responses

| Code | Description | Resolution |
|------|-------------|------------|
| 404 | Not Found - No changelog entry exists with the specified ID. | Verify the ID is correct using GET /api/dbchangelog to list entries. |
| 422 | Unprocessable Entity - The required `id` field is missing or invalid. | Ensure the request body includes a valid integer `id` field. |
    """,
    responses={
        200: {
            "description": "Changelog entry updated successfully. Returns the complete updated entry.",
            "content": {
                "application/json": {
                    "example": {
                        "message": "Changelog entry updated successfully",
                        "changelog": {
                            "id": 42,
                            "change_id": "users_insert_001",
                            "author": "system",
                            "description": "Updated description",
                            "tag": "hotfix",
                            "date_executed": "2025-12-12T16:36:26.783223"
                        }
                    }
                }
            },
        },
        404: {
            "description": "Not Found - No changelog entry exists with the specified ID.",
            "content": {
                "application/json": {
                    "example": {"detail": "Changelog entry with ID 999 not found."}
                }
            },
        },
        422: {
            "description": "Unprocessable Entity - Request validation failed.",
            "content": {
                "application/json": {
                    "example": {
                        "detail": [{"loc": ["body", "id"], "msg": "field required", "type": "value_error.missing"}]
                    }
                }
            },
        },
    },
)
async def update_changelog(
    request: ChangelogUpdateRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Update an existing changelog entry."""
    entry = db.query(DbChangelog).filter(DbChangelog.id == request.id).first()
    if not entry:
        raise HTTPException(
            status_code=404,
            detail=f"Changelog entry with ID {request.id} not found.",
        )

    if request.author is not None:
        entry.author = request.author
    if request.filename is not None:
        entry.filename = request.filename
    if request.description is not None:
        entry.description = request.description
    if request.tag is not None:
        entry.tag = request.tag
    if request.checksum is not None:
        entry.checksum = request.checksum
    if request.deployment_id is not None:
        entry.deployment_id = request.deployment_id
    if request.rollback_sql is not None:
        entry.rollback_sql = request.rollback_sql
    if request.details is not None:
        entry.details = json.dumps(request.details)
    if request.contexts is not None:
        entry.contexts = request.contexts
    if request.labels is not None:
        entry.labels = request.labels

    db.commit()
    db.refresh(entry)

    return {
        "message": "Changelog entry updated successfully",
        "changelog": _model_to_dict(entry),
    }


@router.delete(
    "",
    response_model=ChangelogDeleteResponse,
    summary="Delete changelog entries",
    description="""
Deletes one or more changelog entries from the database.

Use this method to remove changelog entries that are no longer needed. The method supports two modes:
deleting a single entry by ID, or bulk-deleting all entries.

## HTTP Request

**Delete single entry:**
```
DELETE /api/dbchangelog?id={entry_id}
```

**Delete all entries (CAUTION):**
```
DELETE /api/dbchangelog?all=true
```

## Query Parameters

One of the following parameters must be provided:

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| id | integer | Conditional | The database ID of the specific changelog entry to delete. This is the auto-generated primary key. |
| all | string | Conditional | When set to the string value `"true"`, deletes ALL changelog entries. **This action is irreversible.** |

**Note:** You must provide either `id` OR `all=true`. Providing neither results in HTTP 400 Bad Request.

## Response Body

On success, returns a JSON object containing:

| Field | Type | Description |
|-------|------|-------------|
| message | string | Confirmation message describing what was deleted. |
| deleted_count | integer | (Only for bulk delete) The number of entries that were deleted. |

## Single Entry Deletion

When deleting a single entry by ID:

**Request:**
```
DELETE /api/dbchangelog?id=42
```

**Response:**
```json
{
    "message": "Changelog entry deleted successfully"
}
```

If the specified ID does not exist, returns HTTP 404 Not Found.

## Bulk Deletion

⚠️ **WARNING:** Bulk deletion is a destructive operation that cannot be undone. All changelog history will be permanently lost.

**Request:**
```
DELETE /api/dbchangelog?all=true
```

**Response:**
```json
{
    "message": "All 150 changelog entries deleted successfully",
    "deleted_count": 150
}
```

## Use Cases

**Single deletion:**
- Removing an incorrectly created entry
- Cleaning up test data during development
- Removing entries for rolled-back changes

**Bulk deletion (use with extreme caution):**
- Resetting the changelog in development/test environments
- Preparing for a fresh database state
- Never recommended in production without backup

## Error Responses

| Code | Description | Resolution |
|------|-------------|------------|
| 400 | Bad Request - Neither `id` nor `all=true` was provided. | Include either `?id={entry_id}` or `?all=true` in the request. |
| 404 | Not Found - No entry exists with the specified ID. | Verify the ID using GET /api/dbchangelog. |
    """,
    responses={
        200: {
            "description": "Entry or entries deleted successfully.",
            "content": {
                "application/json": {
                    "examples": {
                        "single_delete": {
                            "summary": "Single entry deleted",
                            "value": {"message": "Changelog entry deleted successfully"}
                        },
                        "bulk_delete": {
                            "summary": "All entries deleted",
                            "value": {
                                "message": "All 150 changelog entries deleted successfully",
                                "deleted_count": 150
                            }
                        }
                    }
                }
            },
        },
        400: {
            "description": "Bad Request - Missing required parameter.",
            "content": {
                "application/json": {
                    "example": {
                        "detail": "Missing required parameter: 'id'. Provide an entry ID to delete, or use '?all=true' to delete all entries."
                    }
                }
            },
        },
        404: {
            "description": "Not Found - No entry exists with the specified ID.",
            "content": {
                "application/json": {
                    "example": {"detail": "Changelog entry with ID 999 not found."}
                }
            },
        },
    },
)
async def delete_changelog(
    id: Optional[int] = Query(
        None,
        description="ID of the changelog entry to delete.",
        examples=[1, 42],
    ),
    all_entries: Optional[str] = Query(
        None,
        alias="all",
        description="Set to 'true' to delete ALL changelog entries. Use with caution!",
        examples=["true"],
    ),
    db: Session = Depends(get_db),
) -> ChangelogDeleteResponse:
    """Delete changelog entries."""
    if all_entries == "true":
        count = db.query(DbChangelog).delete()
        db.commit()
        return ChangelogDeleteResponse(
            message=f"All {count} changelog entries deleted successfully",
            deleted_count=count,
        )

    if id is None:
        raise HTTPException(
            status_code=400,
            detail="Missing required parameter: 'id'. "
            "Provide an entry ID to delete, or use '?all=true' to delete all entries.",
        )

    entry = db.query(DbChangelog).filter(DbChangelog.id == id).first()
    if not entry:
        raise HTTPException(
            status_code=404,
            detail=f"Changelog entry with ID {id} not found.",
        )

    db.delete(entry)
    db.commit()

    return ChangelogDeleteResponse(message="Changelog entry deleted successfully")


@router.get(
    "/{entry_id}",
    response_model=ChangelogGetResponse,
    summary="Get a changelog entry",
    description="""
Retrieves a single changelog entry by its unique database ID.

Use this method to fetch the complete details of a specific changelog entry when you know its ID.
This is useful for inspecting individual changes, verifying entry contents, or retrieving data
before performing an update operation.

## HTTP Request

```
GET /api/dbchangelog/{entry_id}
```

## Path Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| entry_id | integer | Yes | The unique database ID of the changelog entry to retrieve. This is the auto-generated primary key assigned when the entry was created. |

## Response Body

On success, returns a JSON object containing:

| Field | Type | Description |
|-------|------|-------------|
| changelog | object | The complete ChangelogEntry object with all fields populated. |

### ChangelogEntry Fields

The returned changelog object contains all standard fields:

| Field | Type | Description |
|-------|------|-------------|
| id | integer | The unique database identifier. |
| change_id | string | The business identifier provided at creation. |
| author | string | Who or what made the change. |
| filename | string | Source file path (may be null). |
| date_executed | datetime | When the entry was created (ISO 8601 format). |
| order_executed | integer | Execution sequence number. |
| description | string | Human-readable explanation of the change. |
| tag | string | Category label (may be null). |
| checksum | string | Content verification hash (may be null). |
| deployment_id | string | Associated deployment (may be null). |
| rollback_sql | string | SQL to reverse the change (may be null). |
| details | object | Structured metadata as JSON (may be null). |
| contexts | string | Execution environments (may be null). |
| labels | string | Classification labels (may be null). |

## Example Request

```
GET /api/dbchangelog/42
```

## Example Response

```json
{
    "changelog": {
        "id": 42,
        "change_id": "users_insert_001",
        "author": "migration-service",
        "filename": "seeds/users.py",
        "date_executed": "2025-12-12T16:36:26.783223",
        "order_executed": 1,
        "description": "Create initial admin user accounts for system bootstrap",
        "tag": "seed",
        "checksum": "sha256:a1b2c3d4e5f6",
        "deployment_id": "deploy-2025-12-12",
        "rollback_sql": "DELETE FROM users WHERE created_by = 'seed';",
        "details": {
            "table": "users",
            "operation": "INSERT",
            "affected_rows": 5
        },
        "contexts": "production",
        "labels": "critical,user-data"
    }
}
```

## Finding Entry IDs

If you don't know the ID of the entry you're looking for, use the list endpoint with filters:

```
GET /api/dbchangelog?changeIdPrefix=users_insert
```

This returns matching entries with their IDs.

## Error Responses

| Code | Description | Resolution |
|------|-------------|------------|
| 404 | Not Found - No changelog entry exists with the specified ID. | Verify the ID exists using GET /api/dbchangelog to list all entries. |
| 422 | Unprocessable Entity - The entry_id is not a valid integer. | Ensure the path parameter is a valid integer value. |
    """,
    responses={
        200: {
            "description": "Successfully retrieved the changelog entry.",
            "content": {
                "application/json": {
                    "example": {
                        "changelog": {
                            "id": 42,
                            "change_id": "users_insert_001",
                            "author": "system",
                            "filename": "seeds/users.py",
                            "date_executed": "2025-12-12T16:36:26.783223",
                            "order_executed": 1,
                            "description": "Initial user seed data",
                            "tag": "seed",
                            "checksum": "sha256:abc123",
                            "deployment_id": "deploy-2025-12-12",
                            "rollback_sql": "DELETE FROM users WHERE created_by = 'seed';",
                            "details": {"table": "users", "operation": "INSERT", "affected_rows": 100},
                            "contexts": "production",
                            "labels": "critical,user-data"
                        }
                    }
                }
            },
        },
        404: {
            "description": "Not Found - No changelog entry exists with the specified ID.",
            "content": {
                "application/json": {
                    "example": {"detail": "Changelog entry with ID 999 not found."}
                }
            },
        },
    },
)
async def get_changelog_entry(
    entry_id: int,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Get a single changelog entry by ID."""
    entry = db.query(DbChangelog).filter(DbChangelog.id == entry_id).first()
    if not entry:
        raise HTTPException(
            status_code=404,
            detail=f"Changelog entry with ID {entry_id} not found.",
        )

    return {"changelog": _model_to_dict(entry)}
