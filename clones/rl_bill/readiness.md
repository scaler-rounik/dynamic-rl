# Readiness: rl_bill

Checked 2026-12-01 20:25 against http://127.0.0.1:8103. Each process fired one real event, was read back through the clone's own GET endpoints, checked for invariants (foreign keys, known statuses, 2xx), and undone. Failing processes are disabled (readiness.json); `overrides.processes.<name>.enabled: true` re-enables one.

| process | result | evidence | reason and fix suggestion |
|---|---|---|---|
| `advance:invoices.status` | pass | 1 rows; GET /api/approvals/bills shows it: .items: 12 items -> 5 items (+21 more) | - |
| `advance:payments.status` | pass | 1 rows; GET /api/bills/92 shows it: .payments[0].status: 'processing' -> 'paid' (+13 more) | - |
| `expire:cfi_schedules.end_date` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:estimates.expiration_date` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:invoices.scheduled_send_at` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:payment_links.expires_on` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:payments.expires_on` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:purchase_orders.service_end_date` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:purchase_requests.service_end_date` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:recurring_schedules.end_date` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `arrival:accounting_dimensions` | **fail** | 1 rows written; none of 172 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:approval_group_members` | pass | 1 rows; GET /api/approval-groups shows it: .items[1].members: 3 items -> 4 items (+2 more) | - |
| `arrival:bill_events` | pass | 1 rows; GET /api/bills/629/audit-trail shows it: .items: 2 items -> 3 items | - |
| `arrival:bill_notes` | pass | 1 rows; GET /api/approvals/bills shows it: .items[0].notes_count: '1' -> '2' (+4 more) | - |
| `arrival:bills` | pass | 2 rows; GET /api/bills/grid shows it: .total_amount_cents: '279277092' -> '279676792' (+11 more) | - |
| `arrival:cfi_jobs` | pass | 1 rows; GET /api/v1/custom-file-integration/entities shows it: [0].last_exported_at: '2026-12-01T04:00:00' -> '<now>' (+5 more) | - |
| `arrival:cfi_schedules` | pass | 1 rows; GET /api/v1/custom-file-integration/schedules shows it: /: 6 items -> 7 items (+1 more) | - |
| `arrival:cfi_templates` | pass | 1 rows; GET /api/v1/custom-file-integration/templates shows it: /: 10 items -> 11 items (+1 more) | - |
| `arrival:chart_of_accounts` | pass | 1 rows; GET /api/chart-of-accounts shows it: /: 31 items -> 32 items (+1 more) | - |
| `arrival:classifications` | **fail** | 1 rows written; none of 167 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:credit_applications` | pass | 1 rows; GET /api/credit-memos/6/invoice-credits shows it: /: 1 items -> 2 items | - |
| `arrival:credit_events` | pass | 1 rows; GET /api/vendor-credits/131/audit-trail shows it: .items: 6 items -> 7 items | - |
| `arrival:credit_notes` | pass | 1 rows; GET /api/vendor-credits/125 shows it: .notes: 2 items -> 3 items | - |
| `arrival:credits` | pass | 2 rows; GET /api/insights/aging-summary shows it: .buckets[2].amount_cents: '60209840' -> '59782941' (+4 more) | - |
| `arrival:document_folders` | pass | 1 rows; GET /api/document-folders shows it: /: 8 items -> 9 items | - |
| `arrival:documents` | pass | 4 rows; GET /api/bills/grid shows it: .total_amount_cents: '279277092' -> '279530117' (+12 more) | - |
| `arrival:estimates` | pass | 3 rows; GET /api/customers/74/estimates shows it: .items: 4 items -> 5 items (+2 more) | - |
| `arrival:funding_accounts` | **fail** | 1 rows written; none of 179 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:inbox_items` | pass | 1 rows; GET /api/invoices/inbox-documents shows it: /: 12 items -> 13 items (+1 more) | - |
| `arrival:invoice_events` | pass | 1 rows; GET /api/invoices/89/audit-trail shows it: .items: 7 items -> 8 items | - |
| `arrival:invoice_line_items` | pass | 1 rows; GET /api/invoices/88 shows it: .line_items: 1 items -> 2 items (+2 more) | - |
| `arrival:invoice_notes` | pass | 1 rows; GET /api/invoices/17/notes shows it: .items: 2 items -> 3 items | - |
| `arrival:invoices` | pass | 1 rows; GET /api/customers/58/tab-counts shows it: .all_invoices: '5' -> '6' (+3 more) | - |
| `arrival:item_events` | pass | 1 rows; GET /api/items/6/audit-trail shows it: .items: 0 items -> 1 items | - |
| `arrival:items` | pass | 1 rows; GET /api/items shows it: .items[3].chart_of_account_id: '6' -> '2' (+1 more) | - |
| `arrival:onboarding_steps` | **fail** | 1 rows written; none of 173 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:organization_events` | pass | 1 rows; GET /api/organization/company-profile/audit-trail shows it: .items: 27 items -> 28 items | - |
| `arrival:parties` | pass | 1 rows; GET /api/customers/export shows it: /: '\ufeffCustomer,Primary email,Billing address,' -> '\ufeffCustomer,Primary email,Billing address,' (+2 more) | - |
| `arrival:payment_terms` | pass | 1 rows; GET /api/payment-terms shows it: .counts.active: '6' -> '7' | - |
| `arrival:payments` | pass | 2 rows; GET /api/customers/export shows it: /: '\ufeffCustomer,Primary email,Billing address,' -> '\ufeffCustomer,Primary email,Billing address,' (+3 more) | - |
| `arrival:purchase_order_events` | **fail** | 1 rows written; none of 183 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:purchase_order_line_items` | **fail** | 1 rows written; none of 184 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:purchase_order_notes` | pass | 1 rows; GET /api/purchase-orders shows it: .items[42].latest_note.author.full_name: 'John Davis' -> 'Arjun Mehta' | - |
| `arrival:purchase_orders` | **fail** | foreign key check failed on purchase_orders: [{'table': 'purchase_orders', 'rowid': 65, 'parent': 'purchase_requests', 'fkid': 3}] | The change breaks an invariant; disable the process or correct its params in overrides. |
| `arrival:purchase_request_attachments` | **fail** | 1 rows written; none of 183 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:purchase_request_events` | **fail** | 1 rows written; none of 183 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:purchase_request_line_items` | **fail** | 1 rows written; none of 184 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:purchase_request_notes` | pass | 1 rows; GET /api/purchase-requests shows it: .items[4].latest_note.author.full_name: 'Naomi Feldman' -> 'Daniel Okonkwo' (+1 more) | - |
| `arrival:purchase_requests` | pass | 8 rows; GET /api/purchase-requests shows it: .items[0].amount_cents: '1881600' -> '20950000' (+1 more) | - |
| `arrival:recurring_schedules` | pass | 3 rows; GET /api/invoices/recurring/grid shows it: .items: 9 items -> 10 items (+2 more) | - |
| `arrival:settings_audit_events` | **fail** | 1 rows written; none of 171 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:tax_form_filings` | **fail** | 1 rows written; none of 181 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:vendor_notes` | pass | 1 rows; GET /api/vendors/15/notes shows it: /: 1 items -> 2 items | - |
| `arrival:vendor_tax_payments` | **fail** | 1 rows written; none of 192 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `cancel:estimates.status` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `cancel:payments.status` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `cancel:purchase_orders.closure_status` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `cancel:tax_form_filings.filing_status` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `drift:approval_policy_rules.amount_cents` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:cfi_import_reviews.total_records` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `arrival:bill_approvals` | not checked (disabled) | confidence 0.70 below the 0.6 bar | enable in overrides to include it |
| `arrival:bill_credits` | not checked (disabled) | confidence 0.70 below the 0.6 bar | enable in overrides to include it |
| `arrival:bill_line_items` | not checked (disabled) | confidence 0.70 below the 0.6 bar | enable in overrides to include it |
| `arrival:credit_line_items` | not checked (disabled) | confidence 0.70 below the 0.6 bar | enable in overrides to include it |
| `arrival:custom_fields` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:estimate_line_items` | not checked (disabled) | confidence 0.70 below the 0.6 bar | enable in overrides to include it |
| `arrival:payment_events` | not checked (disabled) | confidence 0.70 below the 0.6 bar | enable in overrides to include it |
| `arrival:payment_link_custom_fields` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:procurement_addresses` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:tax_forms` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |

## Fingerprint drift since `wd init`

None: openapi.json and the table/column list match fingerprint.json.
