# quickbooks STG server

The original application MCP tools talk only to the original local FastAPI backend.
Both source trees are delivered. No ECR pull or private service is needed at runtime.
The `tasks` tool profile is preserved; tool names, schemas and docstrings are in
`src/`. Transport is HTTP at `/mcp`; stdio is also accepted by the wrapper.

Run the four lifecycle commands from `quickbooks.json` from this project root. Setup
uses Python 3.13 and public PyPI packages with upper bounds. The original git-only
greenlet dependency is replaced with the released public `greenlet>=3.1,<4`.
The original backend dependencies remain separate from the MCP dependencies.

`APP_FS_ROOT` is the shared workspace; finished deliverables go in its `output/`
directory. `STATE_LOCATION` owns the compressed seed, live SQLite DB, uploads and
snapshot. Populate restores the exact seeded DB only when no live DB exists; a
second populate preserves episode edits. Fresh attempts need fresh state roots.
Backend data/uploads helpers are redirected to that configured state directory.
`MCP_PORT` and `MCP_TRANSPORT` configure the MCP listener; `BACKEND_PORT` is its
loopback-only API port. Override the ports together when running multiple worlds.
`RL_ENV_CURRENT_DATE` keeps the source fixture date. `MCP_TOOL_PROFILE=tasks` is the
source catalog. `UV_PYTHON_DOWNLOADS` controls setup interpreter provisioning.

Populate verifies the seed's SHA-256. The snapshot hook checkpoints SQLite WAL,
records table counts and complete DB/upload file hashes, and leaves all original
state available to the grader-only `tp27_evidence` server. It does not generate a
semantic grade or change the task rubric. Harness authentication is random at
startup and is never included as an account credential in this delivery.

## Fixture layout and STG adaptation

Each app's `seed_manifest.json` identifies its lossless compression, ordered fixture
parts and original database checksum. Parts stay below STG's member-size limit.
Populate verifies the restored original DB. Where present, `assets.tar.zst` restores
and verifies every original upload payload; the original source record IDs remain
unchanged. The compressed source evidence index is grader-only and preserves the
original `records.id` values cited by rubrics.

The source backend's unused legacy grade route is omitted. Harness state, schema
and SQL routes require per-episode authentication. Business routes and the original
MCP task catalog are retained. Authentication is generated at startup, stored only
in private episode state, and is not an account key in this delivery.

## Validated tool catalog

- `get_backend_status`
- `search_records`
- `get_company_info`
- `list_payment_methods`
- `list_payment_terms`
- `list_customer_types`
- `list_tax_rates`
- `get_dashboard`
- `list_customers`
- `get_customer`
- `create_customer`
- `update_customer`
- `list_vendors`
- `get_vendor`
- `list_vendor_transactions`
- `create_vendor`
- `update_vendor`
- `list_customer_notes`
- `list_vendor_notes`
- `list_contractors`
- `get_contractor`
- `update_contractor`
- `list_employees`
- `get_employee`
- `list_sales_transactions`
- `get_sales_summary`
- `get_sales_transaction`
- `get_invoice`
- `get_estimate`
- `get_credit_memo`
- `get_refund_receipt`
- `get_sales_receipt`
- `create_invoice`
- `update_invoice`
- `create_credit_memo`
- `void_sales_transaction`
- `list_open_invoices`
- `get_receive_payment`
- `record_receive_payment`
- `list_statements`
- `create_statements`
- `list_expense_transactions`
- `list_transactions`
- `get_transaction`
- `list_open_bills`
- `create_expense`
- `write_check`
- `create_bill`
- `pay_bills`
- `list_bank_accounts`
- `list_bank_transactions`
- `get_bank_transaction`
- `categorize_bank_transaction`
- `list_bank_rules`
- `get_bank_rule`
- `list_accounts`
- `get_account`
- `get_account_register`
- `get_reconciliation_status`
- `get_reconciliation`
- `list_reconciliations`
- `list_items`
- `get_item`
- `list_categories`
- `list_vehicles`
- `list_trips`
- `get_mileage_summary`
- `list_time_activities`
- `list_tasks`
- `list_recurring_transactions`
- `get_recurring_transaction`
- `list_recurring_reminders`
- `get_workspace_settings`
- `run_report`
- `get_audit_log`
