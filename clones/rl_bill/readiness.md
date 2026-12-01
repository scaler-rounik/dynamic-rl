# Readiness: rl_bill

Checked 2026-12-01 19:36 against http://127.0.0.1:8103. Each process fired one real event, was read back through the clone's own GET endpoints, checked for invariants (foreign keys, known statuses, 2xx), and undone. Failing processes are disabled (readiness.json); `overrides.processes.<name>.enabled: true` re-enables one.

| process | result | evidence | reason and fix suggestion |
|---|---|---|---|
| `advance:bill_approvals.status` | pass | 1 rows; GET /api/bills/3 shows it: .approvers[1].status: 'pending' -> 'approved' (+2 more) | - |
| `advance:estimates.status` | pass | 1 rows; GET /api/customers/49/estimates shows it: .items[2].status: 'pending' -> 'approved' (+2 more) | - |
| `advance:invoices.status` | pass | 1 rows; GET /api/customers/export shows it: /: '\ufeffCustomer,Primary email,Billing address,' -> '\ufeffCustomer,Primary email,Billing address,' (+10 more) | - |
| `advance:payments.status` | pass | 1 rows; GET /api/bills/92 shows it: .payments[0].status: 'processing' -> 'paid' (+8 more) | - |
| `expire:cfi_schedules.end_date` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:estimates.expiration_date` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:invoices.scheduled_send_at` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:payment_links.expires_on` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:payments.expires_on` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:purchase_orders.service_end_date` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:purchase_requests.service_end_date` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:recurring_schedules.end_date` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `arrival:accounting_dimensions` | **fail** | 1 rows written; none of 172 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:bill_notes` | pass | 1 rows; GET /api/bills/160/notes shows it: /: 1 items -> 2 items | - |
| `arrival:cfi_jobs` | pass | 1 rows; GET /api/v1/reports-data/schedules/record-types shows it: [11].last_exported_at: '2026-10-15T22:00:00' -> '<now>' | - |
| `arrival:chart_of_accounts` | pass | 1 rows; GET /api/chart-of-accounts shows it: /: 31 items -> 32 items (+1 more) | - |
| `arrival:classifications` | **fail** | 1 rows written; none of 167 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:credit_notes` | pass | 1 rows; GET /api/vendor-credits/125 shows it: .notes: 2 items -> 3 items | - |
| `arrival:documents` | pass | 2 rows; GET /api/documents shows it: .total_items: '268' -> '269' | - |
| `arrival:estimate_line_items` | pass | 1 rows; GET /api/estimates/219 shows it: .line_items: 2 items -> 3 items (+1 more) | - |
| `arrival:estimates` | pass | 1 rows; GET /api/customers/74/estimates shows it: .items: 4 items -> 5 items (+2 more) | - |
| `arrival:inbox_items` | **fail** | check crashed: SqlError: /api/sql answered 500: Internal Server Error | bug in the check; undone |
| `arrival:invoice_line_items` | pass | 1 rows; GET /api/invoices/88 shows it: .line_items: 1 items -> 2 items (+2 more) | - |
| `arrival:invoice_notes` | pass | 1 rows; GET /api/invoices/17/notes shows it: .items: 2 items -> 3 items | - |
| `arrival:invoices` | pass | 1 rows; GET /api/customers/58/tab-counts shows it: .all_invoices: '5' -> '6' (+3 more) | - |
| `arrival:items` | pass | 1 rows; GET /api/items shows it: .items[3].chart_of_account_id: '6' -> '2' (+1 more) | - |
| `arrival:onboarding_steps` | **fail** | 1 rows written; none of 173 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:parties` | pass | 1 rows; GET /api/customers/export shows it: /: '\ufeffCustomer,Primary email,Billing address,' -> '\ufeffCustomer,Primary email,Billing address,' (+2 more) | - |
| `arrival:payments` | pass | 1 rows; GET /api/customers/export shows it: /: '\ufeffCustomer,Primary email,Billing address,' -> '\ufeffCustomer,Primary email,Billing address,' (+3 more) | - |
| `arrival:purchase_order_events` | **fail** | 1 rows written; none of 183 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:purchase_order_notes` | pass | 1 rows; GET /api/purchase-orders shows it: .items[42].latest_note.author.full_name: 'John Davis' -> 'Arjun Mehta' | - |
| `arrival:purchase_orders` | **fail** | foreign key check failed on purchase_orders: [{'table': 'purchase_orders', 'rowid': 65, 'parent': 'purchase_requests', 'fkid': 3}] | The change breaks an invariant; disable the process or correct its params in overrides. |
| `arrival:purchase_request_events` | **fail** | 1 rows written; none of 183 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:purchase_request_notes` | pass | 1 rows; GET /api/purchase-requests shows it: .items[4].latest_note.author.full_name: 'Naomi Feldman' -> 'Daniel Okonkwo' (+1 more) | - |
| `arrival:purchase_requests` | pass | 1 rows; GET /api/purchase-requests shows it: .items[0].amount_cents: '1881600' -> '20950000' (+1 more) | - |
| `arrival:recurring_schedules` | pass | 1 rows; GET /api/invoices/recurring/grid shows it: .items: 9 items -> 10 items (+2 more) | - |
| `arrival:tax_form_filings` | **fail** | 1 rows written; none of 181 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:vendor_notes` | pass | 1 rows; GET /api/vendors/15/notes shows it: /: 1 items -> 2 items | - |
| `arrival:vendor_tax_payments` | **fail** | 1 rows written; none of 192 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `cancel:estimates.status` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `cancel:payments.status` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `cancel:purchase_orders.closure_status` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `cancel:tax_form_filings.filing_status` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `drift:approval_policy_rules.amount_cents` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:cfi_import_reviews.total_records` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `arrival:bill_approvals` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:bill_credits` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:bill_events` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:bill_line_items` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:bills` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:cfi_schedules` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:cfi_templates` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:credit_applications` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:credit_events` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:credit_line_items` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:credits` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:custom_fields` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:document_folders` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:funding_accounts` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:invoice_events` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:item_events` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:organization_events` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:payment_events` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:payment_link_custom_fields` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:payment_terms` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:procurement_addresses` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:purchase_order_line_items` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:purchase_request_attachments` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:purchase_request_line_items` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:settings_audit_events` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:tax_forms` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |

## Fingerprint drift since `wd init`

None: openapi.json and the table/column list match fingerprint.json.
