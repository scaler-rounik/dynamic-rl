# Original application SQLite schemas

These schemas and row counts describe the pristine source databases. Populate restores their original bytes.

## quickbooks

Database bytes: 897024; SHA-256: `e633f40f30243d68c8ec132bac00fe68152a48e422467f761f470209386df15c`.

### `accounts` (133 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| name | VARCHAR(255) | True | 0 | None |
| account_type | VARCHAR(100) | True | 0 | None |
| detail_type | VARCHAR(100) | False | 0 | None |
| description | VARCHAR(500) | False | 0 | None |
| balance | FLOAT | True | 0 | None |
| bank_balance | FLOAT | False | 0 | None |
| balance_type | VARCHAR(50) | False | 0 | None |
| account_number | VARCHAR(50) | False | 0 | None |
| is_sub_account | BOOLEAN | True | 0 | None |
| parent_id | INTEGER | False | 0 | None |
| is_active | BOOLEAN | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| display_name | VARCHAR(255) | False | 0 | None |
| is_default | BOOLEAN | True | 0 | 0 |
| is_bank_connected | BOOLEAN | True | 0 | 1 |

### `alembic_version` (1 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| version_num | VARCHAR(32) | True | 1 | None |

### `appointments` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| customer_id | INTEGER | False | 0 | None |
| first_name | VARCHAR(100) | False | 0 | None |
| last_name | VARCHAR(100) | False | 0 | None |
| email | VARCHAR(255) | False | 0 | None |
| appointment_date | VARCHAR(20) | True | 0 | None |
| start_time | VARCHAR(20) | True | 0 | None |
| end_time | VARCHAR(20) | True | 0 | None |
| timezone | VARCHAR(200) | False | 0 | None |
| street_address | VARCHAR(255) | False | 0 | None |
| street_address2 | VARCHAR(255) | False | 0 | None |
| city | VARCHAR(100) | False | 0 | None |
| state | VARCHAR(100) | False | 0 | None |
| postal_code | VARCHAR(20) | False | 0 | None |
| description | VARCHAR(500) | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `bank_routing_numbers` (104 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| routing_number | VARCHAR(9) | True | 0 | None |
| bank_name | VARCHAR(255) | True | 0 | None |
| city | VARCHAR(100) | False | 0 | None |
| state | VARCHAR(50) | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `bank_rules` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| name | VARCHAR(255) | True | 0 | None |
| priority | INTEGER | True | 0 | None |
| money_direction | VARCHAR(20) | True | 0 | None |
| account_id | INTEGER | False | 0 | None |
| match_logic | VARCHAR(10) | True | 0 | None |
| conditions | TEXT | True | 0 | None |
| transaction_type | VARCHAR(50) | False | 0 | None |
| category | VARCHAR(255) | False | 0 | None |
| category_account_id | INTEGER | False | 0 | None |
| payee_name | VARCHAR(255) | False | 0 | None |
| payee_id | INTEGER | False | 0 | None |
| product_service | VARCHAR(255) | False | 0 | None |
| auto_add | BOOLEAN | True | 0 | None |
| is_active | BOOLEAN | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| split_by | VARCHAR(20) | False | 0 | None |
| split_lines | TEXT | False | 0 | None |
| action_mode | VARCHAR(10) | True | 0 | 'assign' |
| customer_id | INTEGER | False | 0 | None |

### `bank_transaction_split_lines` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| bank_transaction_id | INTEGER | True | 0 | None |
| category | VARCHAR(255) | False | 0 | None |
| category_account_id | INTEGER | False | 0 | None |
| amount | FLOAT | True | 0 | None |
| description | VARCHAR(500) | False | 0 | None |
| sort_order | INTEGER | True | 0 | None |
| line_type | VARCHAR(20) | True | 0 | 'category' |
| item_id | INTEGER | False | 0 | None |
| item_name | VARCHAR(255) | False | 0 | None |
| qty | FLOAT | False | 0 | None |
| rate | FLOAT | False | 0 | None |

### `bank_transactions` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| account_id | INTEGER | True | 0 | None |
| txn_date | VARCHAR(20) | True | 0 | None |
| description | VARCHAR(255) | True | 0 | None |
| spent | FLOAT | False | 0 | None |
| received | FLOAT | False | 0 | None |
| payee_name | VARCHAR(255) | False | 0 | None |
| payee_type | VARCHAR(20) | False | 0 | None |
| customer_id | INTEGER | False | 0 | None |
| vendor_id | INTEGER | False | 0 | None |
| category | VARCHAR(255) | False | 0 | None |
| category_account_id | INTEGER | False | 0 | None |
| match_status | VARCHAR(20) | True | 0 | None |
| match_description | VARCHAR(500) | False | 0 | None |
| status | VARCHAR(20) | True | 0 | None |
| action_type | VARCHAR(20) | True | 0 | None |
| has_rule | BOOLEAN | True | 0 | None |
| has_attachment | BOOLEAN | True | 0 | None |
| comment_count | INTEGER | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| memo | VARCHAR(1000) | False | 0 | None |
| post_method | VARCHAR(30) | False | 0 | None |
| applied_rule_id | INTEGER | False | 0 | None |
| billable_customer_id | INTEGER | False | 0 | None |

### `bookmarks` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| label | VARCHAR(255) | True | 0 | None |
| href | VARCHAR(500) | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `business_tax_settings` (1 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| business_entity | VARCHAR(60) | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `categories` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| name | VARCHAR(255) | True | 0 | None |
| parent_id | INTEGER | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `companies` (1 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| name | VARCHAR(255) | True | 0 | None |
| legal_name | VARCHAR(255) | False | 0 | None |
| ein | VARCHAR(20) | False | 0 | None |
| industry | VARCHAR(100) | False | 0 | None |
| company_type | VARCHAR(50) | False | 0 | None |
| email | VARCHAR(255) | False | 0 | None |
| phone | VARCHAR(50) | False | 0 | None |
| address_line1 | VARCHAR(255) | False | 0 | None |
| address_line2 | VARCHAR(255) | False | 0 | None |
| city | VARCHAR(100) | False | 0 | None |
| state | VARCHAR(50) | False | 0 | None |
| zip_code | VARCHAR(20) | False | 0 | None |
| country | VARCHAR(50) | False | 0 | None |
| fiscal_year_start | VARCHAR(20) | False | 0 | None |
| is_active | BOOLEAN | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| website | VARCHAR(255) | False | 0 | None |
| public_address_line | VARCHAR(255) | False | 0 | None |
| public_city | VARCHAR(100) | False | 0 | None |
| public_state | VARCHAR(50) | False | 0 | None |
| public_zip_code | VARCHAR(20) | False | 0 | None |
| receipt_email_prefix | VARCHAR(64) | False | 0 | None |
| receipt_email_allow_everyone | BOOLEAN | True | 0 | '1' |
| receipt_blocked_senders | JSON | True | 0 | '[]' |

### `contractor_payments` (32 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| contractor_id | INTEGER | True | 0 | None |
| pay_date | VARCHAR(20) | True | 0 | None |
| payment_type | VARCHAR(50) | False | 0 | None |
| pay_method | VARCHAR(50) | False | 0 | None |
| pay_status | VARCHAR(50) | False | 0 | None |
| category | VARCHAR(100) | False | 0 | None |
| amount | NUMERIC(12, 2) | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `contractors` (7 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| display_name | VARCHAR(255) | True | 0 | None |
| first_name | VARCHAR(100) | False | 0 | None |
| last_name | VARCHAR(100) | False | 0 | None |
| email | VARCHAR(255) | False | 0 | None |
| contractor_type | VARCHAR(50) | False | 0 | None |
| ssn | VARCHAR(20) | False | 0 | None |
| address_line1 | VARCHAR(255) | False | 0 | None |
| address_city | VARCHAR(100) | False | 0 | None |
| address_state | VARCHAR(50) | False | 0 | None |
| address_zip | VARCHAR(20) | False | 0 | None |
| status | VARCHAR(50) | False | 0 | None |
| w9_status | VARCHAR(50) | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `credit_memo_lines` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| credit_memo_id | INTEGER | True | 0 | None |
| line_number | INTEGER | True | 0 | None |
| line_type | VARCHAR(20) | True | 0 | None |
| item_id | INTEGER | False | 0 | None |
| item_name | VARCHAR(255) | False | 0 | None |
| sku | VARCHAR(100) | False | 0 | None |
| description | TEXT | False | 0 | None |
| quantity | FLOAT | True | 0 | None |
| unit_price | NUMERIC(12, 2) | True | 0 | None |
| amount | NUMERIC(12, 2) | True | 0 | None |
| tax | BOOLEAN | True | 0 | 0 |

### `credit_memos` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| transaction_id | INTEGER | False | 0 | None |
| customer_id | INTEGER | False | 0 | None |
| customer_name | VARCHAR(255) | False | 0 | None |
| customer_email | VARCHAR(255) | False | 0 | None |
| bill_to | TEXT | False | 0 | None |
| credit_memo_number | VARCHAR(50) | False | 0 | None |
| credit_memo_date | VARCHAR(20) | True | 0 | None |
| status | VARCHAR(50) | True | 0 | None |
| subtotal | NUMERIC(12, 2) | True | 0 | None |
| discount_value | NUMERIC(12, 2) | True | 0 | None |
| discount_type | VARCHAR(20) | True | 0 | None |
| tax_rate_name | VARCHAR(100) | False | 0 | None |
| tax_rate_percent | FLOAT | True | 0 | None |
| tax_amount | NUMERIC(12, 2) | True | 0 | None |
| total | NUMERIC(12, 2) | True | 0 | None |
| balance_due | NUMERIC(12, 2) | True | 0 | None |
| note_to_customer | TEXT | False | 0 | None |
| memo_on_statement | TEXT | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| shipping_amount | NUMERIC(12, 2) | True | 0 | '0' |
| location_of_sale | VARCHAR(500) | False | 0 | None |

### `customer_note_comments` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| note_id | INTEGER | True | 0 | None |
| author | VARCHAR(100) | True | 0 | None |
| text | TEXT | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `customer_notes` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| customer_id | INTEGER | True | 0 | None |
| title | VARCHAR(255) | True | 0 | None |
| body | TEXT | True | 0 | None |
| author | VARCHAR(100) | True | 0 | None |
| starred | BOOLEAN | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `customer_types` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| name | VARCHAR(255) | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `customers` (28 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| display_name | VARCHAR(255) | True | 0 | None |
| first_name | VARCHAR(100) | False | 0 | None |
| last_name | VARCHAR(100) | False | 0 | None |
| company_name | VARCHAR(255) | False | 0 | None |
| email | VARCHAR(255) | False | 0 | None |
| phone | VARCHAR(50) | False | 0 | None |
| billing_address | VARCHAR(500) | False | 0 | None |
| shipping_address | VARCHAR(500) | False | 0 | None |
| balance | FLOAT | True | 0 | None |
| payment_terms | VARCHAR(50) | False | 0 | None |
| is_active | BOOLEAN | True | 0 | None |
| is_sub_customer | BOOLEAN | True | 0 | None |
| parent_id | INTEGER | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| website | VARCHAR(255) | False | 0 | None |
| mobile | VARCHAR(50) | False | 0 | None |
| fax | VARCHAR(50) | False | 0 | None |
| title | VARCHAR(16) | False | 0 | None |
| middle_name | VARCHAR(100) | False | 0 | None |
| suffix | VARCHAR(16) | False | 0 | None |
| cc_email | VARCHAR(200) | False | 0 | None |
| bcc_email | VARCHAR(200) | False | 0 | None |
| other_phone | VARCHAR(50) | False | 0 | None |
| billing_street1 | VARCHAR(255) | False | 0 | None |
| billing_street2 | VARCHAR(255) | False | 0 | None |
| billing_city | VARCHAR(255) | False | 0 | None |
| billing_state | VARCHAR(255) | False | 0 | None |
| billing_zip | VARCHAR(30) | False | 0 | None |
| billing_country | VARCHAR(255) | False | 0 | None |
| shipping_street1 | VARCHAR(255) | False | 0 | None |
| shipping_street2 | VARCHAR(255) | False | 0 | None |
| shipping_city | VARCHAR(255) | False | 0 | None |
| shipping_state | VARCHAR(255) | False | 0 | None |
| shipping_zip | VARCHAR(30) | False | 0 | None |
| shipping_country | VARCHAR(255) | False | 0 | None |
| shipping_same_as_billing | BOOLEAN | True | 0 | '1' |
| notes | VARCHAR(4000) | False | 0 | None |
| check_name | VARCHAR(110) | False | 0 | None |
| primary_payment_method | VARCHAR(100) | False | 0 | None |
| sales_form_delivery | VARCHAR(100) | False | 0 | None |
| language | VARCHAR(50) | True | 0 | 'English' |
| credit_limit | FLOAT | True | 0 | '0.0' |
| email_marketing_consent | BOOLEAN | True | 0 | '0' |
| bill_parent_customer | BOOLEAN | True | 0 | '1' |
| customer_type | VARCHAR(255) | False | 0 | None |
| exemption_details | VARCHAR(255) | False | 0 | None |
| is_taxable | BOOLEAN | True | 0 | '1' |
| default_tax_code | VARCHAR(100) | False | 0 | None |
| opening_balance | FLOAT | True | 0 | '0.0' |
| opening_balance_date | VARCHAR(20) | False | 0 | None |

### `dbchangelog` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| change_id | VARCHAR(255) | True | 0 | None |
| author | VARCHAR(255) | True | 0 | None |
| filename | VARCHAR(500) | False | 0 | None |
| date_executed | DATETIME | True | 0 | None |
| order_executed | INTEGER | True | 0 | None |
| description | TEXT | True | 0 | None |
| tag | VARCHAR(100) | False | 0 | None |
| checksum | VARCHAR(64) | False | 0 | None |
| deployment_id | VARCHAR(100) | False | 0 | None |
| rollback_sql | TEXT | False | 0 | None |
| details | TEXT | False | 0 | None |
| contexts | VARCHAR(500) | False | 0 | None |
| labels | VARCHAR(500) | False | 0 | None |
| liquibase_version | VARCHAR(50) | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `dummy_rl_env_mock_table` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| snapshot_id | VARCHAR(64) | True | 0 | None |
| payload | TEXT | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `employees` (35 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| display_name | VARCHAR(255) | True | 0 | None |
| first_name | VARCHAR(100) | False | 0 | None |
| last_name | VARCHAR(100) | False | 0 | None |
| email | VARCHAR(255) | False | 0 | None |
| phone | VARCHAR(50) | False | 0 | None |
| status | VARCHAR(50) | False | 0 | None |
| hire_date | VARCHAR(20) | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| middle_name | VARCHAR(50) | False | 0 | None |
| notes | TEXT | False | 0 | None |
| preferred_first_name | VARCHAR(100) | False | 0 | None |
| title | VARCHAR(50) | False | 0 | None |
| home_phone | VARCHAR(50) | False | 0 | None |
| work_phone | VARCHAR(50) | False | 0 | None |
| mobile_phone | VARCHAR(50) | False | 0 | None |
| address | VARCHAR(255) | False | 0 | None |
| city | VARCHAR(100) | False | 0 | None |
| state | VARCHAR(50) | False | 0 | None |
| zip_code | VARCHAR(20) | False | 0 | None |
| mailing_address_same | BOOLEAN | True | 0 | '1' |
| mailing_address | VARCHAR(255) | False | 0 | None |
| mailing_city | VARCHAR(100) | False | 0 | None |
| mailing_state | VARCHAR(50) | False | 0 | None |
| mailing_zip | VARCHAR(20) | False | 0 | None |
| birth_date | VARCHAR(20) | False | 0 | None |
| gender | VARCHAR(50) | False | 0 | None |
| ssn | VARCHAR(20) | False | 0 | None |
| termination_date | VARCHAR(20) | False | 0 | None |
| manager | VARCHAR(255) | False | 0 | None |
| department | VARCHAR(255) | False | 0 | None |
| job_title | VARCHAR(255) | False | 0 | None |
| employee_id_number | VARCHAR(100) | False | 0 | None |
| name_to_print_on_checks | VARCHAR(255) | False | 0 | None |
| billing_rate | FLOAT | False | 0 | None |
| billable_by_default | BOOLEAN | True | 0 | '0' |

### `estimate_lines` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| estimate_id | INTEGER | True | 0 | None |
| line_number | INTEGER | True | 0 | '1' |
| line_type | VARCHAR(20) | True | 0 | 'item' |
| item_id | INTEGER | False | 0 | None |
| item_name | VARCHAR(255) | False | 0 | None |
| sku | VARCHAR(100) | False | 0 | None |
| description | TEXT | False | 0 | None |
| quantity | FLOAT | True | 0 | '0' |
| unit_price | FLOAT | True | 0 | '0' |
| amount | FLOAT | True | 0 | '0' |
| text | TEXT | False | 0 | None |
| service_date | VARCHAR(20) | False | 0 | None |

### `estimates` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| transaction_id | INTEGER | False | 0 | None |
| customer_id | INTEGER | False | 0 | None |
| customer_name | VARCHAR(255) | False | 0 | None |
| customer_email | VARCHAR(255) | False | 0 | None |
| bill_to | TEXT | False | 0 | None |
| ship_to | TEXT | False | 0 | None |
| ship_via | VARCHAR(100) | False | 0 | None |
| shipping_date | VARCHAR(20) | False | 0 | None |
| tracking_no | VARCHAR(100) | False | 0 | None |
| estimate_number | VARCHAR(50) | False | 0 | None |
| terms | VARCHAR(50) | False | 0 | None |
| estimate_date | VARCHAR(20) | True | 0 | None |
| expiration_date | VARCHAR(20) | True | 0 | None |
| status | VARCHAR(50) | True | 0 | 'Pending' |
| accepted_by | VARCHAR(255) | False | 0 | None |
| accepted_date | VARCHAR(20) | False | 0 | None |
| subtotal | FLOAT | True | 0 | '0' |
| discount_value | FLOAT | True | 0 | '0' |
| discount_type | VARCHAR(20) | True | 0 | 'percent' |
| tax_rate_name | VARCHAR(100) | False | 0 | None |
| tax_rate_percent | FLOAT | True | 0 | '0' |
| tax_amount | FLOAT | True | 0 | '0' |
| tax_manual_override | BOOLEAN | True | 0 | '0' |
| tax_manual_rate | FLOAT | True | 0 | '0' |
| tax_manual_amount | FLOAT | True | 0 | '0' |
| tax_manual_reason | VARCHAR(255) | False | 0 | None |
| shipping_amount | FLOAT | True | 0 | '0' |
| total | FLOAT | True | 0 | '0' |
| note_to_customer | TEXT | False | 0 | None |
| internal_notes | TEXT | False | 0 | None |
| memo_on_statement | TEXT | False | 0 | None |
| payment_instructions | TEXT | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| discount_after_tax | BOOLEAN | True | 0 | 0 |

### `invoice_attachments` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| invoice_id | INTEGER | True | 0 | None |
| name | VARCHAR(255) | True | 0 | None |
| url | VARCHAR(512) | True | 0 | None |
| size | INTEGER | True | 0 | '0' |
| attach_to_email | BOOLEAN | True | 0 | 1 |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `invoice_column_labels` (1 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| service_date | VARCHAR(100) | True | 0 | 'Service Date' |
| product_service | VARCHAR(100) | True | 0 | 'Product/service' |
| sku | VARCHAR(100) | True | 0 | 'SKU' |
| description | VARCHAR(100) | True | 0 | 'Description' |
| qty | VARCHAR(100) | True | 0 | 'Qty' |
| rate | VARCHAR(100) | True | 0 | 'Rate' |
| amount | VARCHAR(100) | True | 0 | 'Amount' |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `invoice_lines` (333 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| invoice_id | INTEGER | True | 0 | None |
| line_number | INTEGER | True | 0 | 1 |
| line_type | VARCHAR(20) | True | 0 | 'item' |
| item_id | INTEGER | False | 0 | None |
| item_name | VARCHAR(255) | False | 0 | None |
| sku | VARCHAR(100) | False | 0 | None |
| description | TEXT | False | 0 | None |
| quantity | FLOAT | True | 0 | 0.0 |
| unit_price | FLOAT | True | 0 | 0.0 |
| amount | FLOAT | True | 0 | 0.0 |
| text | TEXT | False | 0 | None |
| service_date | VARCHAR(20) | False | 0 | None |
| tax | BOOLEAN | True | 0 | 0 |

### `invoices` (24 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| transaction_id | INTEGER | False | 0 | None |
| customer_id | INTEGER | False | 0 | None |
| customer_name | VARCHAR(255) | False | 0 | None |
| customer_email | VARCHAR(255) | False | 0 | None |
| bill_to | TEXT | False | 0 | None |
| ship_to | TEXT | False | 0 | None |
| ship_via | VARCHAR(100) | False | 0 | None |
| shipping_date | VARCHAR(20) | False | 0 | None |
| tracking_no | VARCHAR(100) | False | 0 | None |
| invoice_number | VARCHAR(50) | False | 0 | None |
| terms | VARCHAR(50) | False | 0 | None |
| invoice_date | VARCHAR(20) | True | 0 | None |
| due_date | VARCHAR(20) | True | 0 | None |
| status | VARCHAR(50) | True | 0 | 'Draft' |
| subtotal | FLOAT | True | 0 | 0.0 |
| discount_value | FLOAT | True | 0 | 0.0 |
| discount_type | VARCHAR(20) | True | 0 | 'percent' |
| tax_rate_name | VARCHAR(100) | False | 0 | None |
| tax_rate_percent | FLOAT | True | 0 | 0.0 |
| tax_amount | FLOAT | True | 0 | 0.0 |
| tax_manual_override | BOOLEAN | True | 0 | 0 |
| tax_manual_rate | FLOAT | True | 0 | 0.0 |
| tax_manual_amount | FLOAT | True | 0 | 0.0 |
| tax_manual_reason | VARCHAR(255) | False | 0 | None |
| shipping_amount | FLOAT | True | 0 | 0.0 |
| total | FLOAT | True | 0 | 0.0 |
| deposit_amount | FLOAT | True | 0 | 0.0 |
| deposit_payment_method | VARCHAR(100) | False | 0 | None |
| deposit_reference_no | VARCHAR(100) | False | 0 | None |
| deposit_to_account_id | INTEGER | False | 0 | None |
| deposit_to_account_name | VARCHAR(255) | False | 0 | None |
| balance_due | FLOAT | True | 0 | 0.0 |
| note_to_customer | TEXT | False | 0 | None |
| internal_notes | TEXT | False | 0 | None |
| memo_on_statement | TEXT | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| payment_instructions | TEXT | False | 0 | None |

### `items` (1 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| name | VARCHAR(255) | True | 0 | None |
| sku | VARCHAR(50) | False | 0 | None |
| item_type | VARCHAR(50) | True | 0 | None |
| description | VARCHAR(500) | False | 0 | None |
| sales_price | FLOAT | False | 0 | None |
| cost | FLOAT | False | 0 | None |
| income_account_id | INTEGER | False | 0 | None |
| expense_account_id | INTEGER | False | 0 | None |
| asset_account_id | INTEGER | False | 0 | None |
| qty_on_hand | FLOAT | False | 0 | None |
| reorder_point | FLOAT | False | 0 | None |
| category | VARCHAR(100) | False | 0 | None |
| is_active | BOOLEAN | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| taxable | BOOLEAN | False | 0 | 1 |
| purchase_description | VARCHAR(500) | False | 0 | None |

### `late_fee_settings` (1 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| enabled | BOOLEAN | True | 0 | 0 |
| fee_type | VARCHAR(20) | True | 0 | 'flat' |
| amount | FLOAT | True | 0 | 0.0 |
| rate | FLOAT | True | 0 | 0.0 |
| frequency | VARCHAR(50) | True | 0 | 'Once per invoice' |
| grace_period | VARCHAR(20) | True | 0 | 'None' |
| apply_sales_tax | BOOLEAN | True | 0 | 0 |
| apply_upfront_flat_fee | BOOLEAN | True | 0 | 0 |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `mileage_entries` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| employee_id | INTEGER | False | 0 | None |
| trip_date | VARCHAR(20) | True | 0 | None |
| distance | FLOAT | True | 0 | None |
| rate | FLOAT | False | 0 | None |
| amount | FLOAT | False | 0 | None |
| purpose | VARCHAR(20) | True | 0 | 'business' |
| from_location | VARCHAR(255) | False | 0 | None |
| to_location | VARCHAR(255) | False | 0 | None |
| description | VARCHAR(500) | False | 0 | None |
| vehicle_id | INTEGER | False | 0 | None |
| is_round_trip | BOOLEAN | True | 0 | 0 |
| status | VARCHAR(20) | True | 0 | 'reviewed' |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `number_counters` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| entity_type | VARCHAR(50) | True | 0 | None |
| last_value | INTEGER | True | 0 | None |

### `payment_methods` (7 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| name | VARCHAR(255) | True | 0 | None |
| is_credit_card | BOOLEAN | True | 0 | '0' |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | False | 0 | None |
| company_id | INTEGER | False | 0 | None |
| is_active | BOOLEAN | False | 0 | 1 |

### `payment_terms` (5 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| name | VARCHAR(100) | True | 0 | None |
| due_type | VARCHAR(20) | True | 0 | None |
| due_days | INTEGER | False | 0 | None |
| day_of_month | INTEGER | False | 0 | None |
| days_of_due_date | INTEGER | False | 0 | None |
| discount_days | INTEGER | False | 0 | None |
| discount_percent | FLOAT | False | 0 | None |
| is_active | BOOLEAN | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `reconciliation_items` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| reconciliation_id | INTEGER | True | 0 | None |
| register_transaction_id | INTEGER | True | 0 | None |
| is_cleared | INTEGER | False | 0 | None |
| cleared_date | VARCHAR(20) | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `reconciliations` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| account_id | INTEGER | True | 0 | None |
| statement_date | VARCHAR(20) | True | 0 | None |
| statement_balance | FLOAT | True | 0 | None |
| beginning_balance | FLOAT | True | 0 | None |
| cleared_balance | FLOAT | False | 0 | None |
| difference | FLOAT | False | 0 | None |
| status | VARCHAR(20) | True | 0 | None |
| completed_date | VARCHAR(20) | False | 0 | None |
| service_charge_date | VARCHAR(20) | False | 0 | None |
| service_charge_amount | FLOAT | False | 0 | None |
| service_charge_account_id | INTEGER | False | 0 | None |
| interest_earned_date | VARCHAR(20) | False | 0 | None |
| interest_earned_amount | FLOAT | False | 0 | None |
| interest_earned_account_id | INTEGER | False | 0 | None |
| finance_charge_date | VARCHAR(20) | False | 0 | None |
| finance_charge_amount | FLOAT | False | 0 | None |
| finance_charge_account_id | INTEGER | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `recurring_transactions` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| template_name | VARCHAR(255) | True | 0 | None |
| type | VARCHAR(50) | True | 0 | None |
| txn_type | VARCHAR(50) | True | 0 | None |
| interval | VARCHAR(100) | True | 0 | None |
| previous_date | VARCHAR(20) | False | 0 | None |
| next_date | VARCHAR(20) | False | 0 | None |
| customer_vendor | VARCHAR(255) | False | 0 | None |
| amount | FLOAT | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| customer_vendor_id | INTEGER | False | 0 | None |
| terms | VARCHAR(100) | False | 0 | None |
| memo | VARCHAR(1000) | False | 0 | None |
| mailing_address | VARCHAR(500) | False | 0 | None |
| category | VARCHAR(255) | False | 0 | None |
| description | VARCHAR(500) | False | 0 | None |
| doc_number | VARCHAR(50) | False | 0 | None |
| due_date | VARCHAR(20) | False | 0 | None |
| bank_account | VARCHAR(255) | False | 0 | None |
| lines_json | VARCHAR(10000) | False | 0 | None |

### `refund_receipt_lines` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| refund_receipt_id | INTEGER | True | 0 | None |
| line_number | INTEGER | True | 0 | None |
| line_type | VARCHAR(20) | True | 0 | None |
| item_id | INTEGER | False | 0 | None |
| item_name | VARCHAR(255) | False | 0 | None |
| sku | VARCHAR(100) | False | 0 | None |
| description | TEXT | False | 0 | None |
| quantity | NUMERIC(12, 2) | True | 0 | None |
| unit_price | NUMERIC(12, 2) | True | 0 | None |
| amount | NUMERIC(12, 2) | True | 0 | None |
| tax | BOOLEAN | True | 0 | '0' |

### `refund_receipts` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| transaction_id | INTEGER | False | 0 | None |
| customer_id | INTEGER | False | 0 | None |
| customer_name | VARCHAR(255) | False | 0 | None |
| customer_email | VARCHAR(255) | False | 0 | None |
| bill_to | TEXT | False | 0 | None |
| refund_receipt_number | VARCHAR(50) | False | 0 | None |
| refund_receipt_date | VARCHAR(20) | True | 0 | None |
| location_of_sale | VARCHAR(255) | False | 0 | None |
| status | VARCHAR(50) | True | 0 | None |
| payment_method_id | INTEGER | False | 0 | None |
| payment_method_name | VARCHAR(100) | False | 0 | None |
| refund_from_account_id | INTEGER | False | 0 | None |
| refund_from_account_name | VARCHAR(255) | False | 0 | None |
| check_no | VARCHAR(50) | False | 0 | None |
| print_later | BOOLEAN | True | 0 | '0' |
| subtotal | NUMERIC(12, 2) | True | 0 | None |
| discount_value | NUMERIC(12, 2) | True | 0 | None |
| discount_type | VARCHAR(20) | True | 0 | None |
| tax_rate_name | VARCHAR(100) | False | 0 | None |
| tax_rate_percent | NUMERIC(5, 2) | True | 0 | None |
| tax_amount | NUMERIC(12, 2) | True | 0 | None |
| total | NUMERIC(12, 2) | True | 0 | None |
| balance_due | NUMERIC(12, 2) | True | 0 | None |
| note_to_customer | TEXT | False | 0 | None |
| memo_on_statement | TEXT | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| discount_after_tax | BOOLEAN | True | 0 | 0 |
| tax_amount_manual | NUMERIC(12, 2) | False | 0 | None |

### `register_transactions` (1193 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| account_id | INTEGER | True | 0 | None |
| txn_date | VARCHAR(20) | True | 0 | None |
| ref_no | VARCHAR(50) | False | 0 | None |
| txn_type | VARCHAR(50) | True | 0 | None |
| payee | VARCHAR(255) | False | 0 | None |
| account_name | VARCHAR(255) | False | 0 | None |
| memo | VARCHAR(500) | False | 0 | None |
| payment | FLOAT | False | 0 | None |
| deposit | FLOAT | False | 0 | None |
| is_reconciled | BOOLEAN | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| transaction_id | INTEGER | False | 0 | None |

### `reminders` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| customer_id | INTEGER | True | 0 | None |
| email | VARCHAR(255) | True | 0 | None |
| subject | VARCHAR(500) | True | 0 | None |
| message | TEXT | True | 0 | None |
| sent_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `sales_receipt_lines` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| sales_receipt_id | INTEGER | True | 0 | None |
| line_number | INTEGER | True | 0 | None |
| item_id | INTEGER | False | 0 | None |
| item_name | VARCHAR(255) | False | 0 | None |
| description | TEXT | False | 0 | None |
| quantity | FLOAT | True | 0 | None |
| unit_price | FLOAT | True | 0 | None |
| amount | FLOAT | True | 0 | None |
| tax | BOOLEAN | True | 0 | None |

### `sales_receipts` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| transaction_id | INTEGER | False | 0 | None |
| customer_id | INTEGER | False | 0 | None |
| customer_name | VARCHAR(255) | False | 0 | None |
| customer_email | VARCHAR(255) | False | 0 | None |
| send_later | BOOLEAN | True | 0 | None |
| bill_to | TEXT | False | 0 | None |
| receipt_date | VARCHAR(20) | True | 0 | None |
| location_of_sale | VARCHAR(255) | False | 0 | None |
| status | VARCHAR(50) | True | 0 | 'Saved' |
| payment_method_id | INTEGER | False | 0 | None |
| payment_method_name | VARCHAR(100) | False | 0 | None |
| deposit_to_account_id | INTEGER | False | 0 | None |
| deposit_to_account_name | VARCHAR(255) | False | 0 | None |
| reference_no | VARCHAR(100) | False | 0 | None |
| subtotal | FLOAT | True | 0 | None |
| discount_value | FLOAT | True | 0 | None |
| discount_type | VARCHAR(20) | True | 0 | None |
| tax_rate_name | VARCHAR(100) | False | 0 | None |
| tax_rate_percent | FLOAT | True | 0 | None |
| tax_amount | FLOAT | True | 0 | None |
| total | FLOAT | True | 0 | None |
| amount_received | FLOAT | True | 0 | None |
| balance_due | FLOAT | True | 0 | None |
| message_on_receipt | TEXT | False | 0 | None |
| message_on_statement | TEXT | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| receipt_number | VARCHAR(50) | False | 0 | None |
| discount_after_tax | BOOLEAN | True | 0 | 0 |

### `statements` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| customer_id | INTEGER | True | 0 | None |
| statement_type | VARCHAR(40) | True | 0 | None |
| statement_date | VARCHAR(20) | True | 0 | None |
| start_date | VARCHAR(20) | True | 0 | None |
| end_date | VARCHAR(20) | True | 0 | None |
| email | VARCHAR(255) | False | 0 | None |
| balance | FLOAT | True | 0 | '0' |
| status | VARCHAR(20) | True | 0 | 'Saved' |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `tasks` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| customer_id | INTEGER | False | 0 | None |
| task_name | VARCHAR(500) | True | 0 | None |
| description | TEXT | False | 0 | None |
| assign_to | VARCHAR(255) | False | 0 | None |
| due_date | VARCHAR(20) | False | 0 | None |
| priority | VARCHAR(50) | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `tax_rates` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| name | VARCHAR(255) | True | 0 | None |
| percent | FLOAT | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `terms` (5 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| name | VARCHAR(100) | True | 0 | None |
| is_active | BOOLEAN | True | 0 | 1 |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `time_activities` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| name_type | VARCHAR(20) | True | 0 | None |
| employee_id | INTEGER | False | 0 | None |
| vendor_id | INTEGER | False | 0 | None |
| customer_id | INTEGER | False | 0 | None |
| service_id | INTEGER | False | 0 | None |
| billable | BOOLEAN | True | 0 | None |
| hourly_rate | FLOAT | False | 0 | None |
| taxable | BOOLEAN | True | 0 | None |
| start_date | VARCHAR(20) | True | 0 | None |
| use_start_end_time | BOOLEAN | True | 0 | None |
| duration | VARCHAR(10) | False | 0 | None |
| start_time | VARCHAR(20) | False | 0 | None |
| end_time | VARCHAR(20) | False | 0 | None |
| break_duration | VARCHAR(10) | False | 0 | None |
| notes | VARCHAR(2000) | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `transaction_lines` (1455 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| transaction_id | INTEGER | True | 0 | None |
| line_number | INTEGER | True | 0 | None |
| item_id | INTEGER | False | 0 | None |
| description | VARCHAR(500) | False | 0 | None |
| quantity | FLOAT | False | 0 | None |
| unit_price | FLOAT | False | 0 | None |
| amount | FLOAT | True | 0 | None |
| account_id | INTEGER | False | 0 | None |
| category | VARCHAR(255) | False | 0 | None |
| billable | BOOLEAN | True | 0 | '0' |
| tax | BOOLEAN | True | 0 | '0' |
| customer_id | INTEGER | False | 0 | None |
| customer_name | VARCHAR(255) | False | 0 | None |

### `transactions` (117 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| txn_type | VARCHAR(50) | True | 0 | None |
| txn_number | VARCHAR(50) | False | 0 | None |
| txn_date | VARCHAR(20) | True | 0 | None |
| due_date | VARCHAR(20) | False | 0 | None |
| customer_id | INTEGER | False | 0 | None |
| vendor_id | INTEGER | False | 0 | None |
| account_id | INTEGER | False | 0 | None |
| subtotal | FLOAT | True | 0 | None |
| tax_amount | FLOAT | True | 0 | None |
| total | FLOAT | True | 0 | None |
| balance_due | FLOAT | True | 0 | None |
| status | VARCHAR(100) | False | 0 | None |
| memo | VARCHAR(500) | False | 0 | None |
| category | VARCHAR(255) | False | 0 | None |
| payee_name | VARCHAR(255) | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| delivery_method | VARCHAR(50) | False | 0 | None |
| class_name | VARCHAR(100) | False | 0 | None |
| location | VARCHAR(100) | False | 0 | None |
| fulfillment_status | VARCHAR(100) | False | 0 | None |
| sent_date | VARCHAR(20) | False | 0 | None |
| sent_to | VARCHAR(500) | False | 0 | None |
| sent_cc | VARCHAR(500) | False | 0 | None |
| sent_bcc | VARCHAR(500) | False | 0 | None |
| payment_method_id | INTEGER | False | 0 | None |
| reference_no | VARCHAR(100) | False | 0 | None |
| source_txn_id | INTEGER | False | 0 | None |

### `user_action_favorites` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | True | 0 | None |
| action_id | VARCHAR(100) | True | 0 | None |
| sort_order | INTEGER | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `user_preferences` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| pinned_ids | VARCHAR(1000) | True | 0 | 'accounting,expenses' |
| section_order | VARCHAR(1000) | True | 0 | '' |

### `vehicles` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| name | VARCHAR(255) | True | 0 | None |
| year | VARCHAR(10) | False | 0 | None |
| make | VARCHAR(100) | False | 0 | None |
| model | VARCHAR(100) | False | 0 | None |
| ownership | VARCHAR(20) | True | 0 | 'Owned' |
| is_active | BOOLEAN | True | 0 | 1 |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| vehicle_type | VARCHAR(30) | True | 0 | 'Car' |
| is_primary | BOOLEAN | True | 0 | 0 |
| purchase_date | VARCHAR(20) | False | 0 | None |
| service_date | VARCHAR(20) | False | 0 | None |
| tax_year | INTEGER | False | 0 | None |

### `vendor_note_comments` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| note_id | INTEGER | True | 0 | None |
| author | VARCHAR(100) | True | 0 | 'Qbo_user' |
| text | TEXT | True | 0 | '' |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `vendor_notes` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| vendor_id | INTEGER | True | 0 | None |
| title | VARCHAR(255) | True | 0 | '' |
| body | TEXT | True | 0 | '' |
| author | VARCHAR(100) | True | 0 | 'Qbo_user' |
| starred | BOOLEAN | True | 0 | 0 |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `vendors` (104 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| display_name | VARCHAR(255) | True | 0 | None |
| company_name | VARCHAR(255) | False | 0 | None |
| email | VARCHAR(255) | False | 0 | None |
| phone | VARCHAR(50) | False | 0 | None |
| address | VARCHAR(500) | False | 0 | None |
| balance | FLOAT | True | 0 | None |
| ein | VARCHAR(20) | False | 0 | None |
| track_1099 | BOOLEAN | True | 0 | None |
| is_active | BOOLEAN | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| title | VARCHAR(20) | False | 0 | None |
| first_name | VARCHAR(100) | False | 0 | None |
| middle_name | VARCHAR(100) | False | 0 | None |
| last_name | VARCHAR(100) | False | 0 | None |
| suffix | VARCHAR(20) | False | 0 | None |
| mobile_number | VARCHAR(50) | False | 0 | None |
| fax | VARCHAR(50) | False | 0 | None |
| other_phone | VARCHAR(50) | False | 0 | None |
| website | VARCHAR(255) | False | 0 | None |
| name_to_print_on_checks | VARCHAR(255) | False | 0 | None |
| street_address_1 | VARCHAR(255) | False | 0 | None |
| street_address_2 | VARCHAR(255) | False | 0 | None |
| city | VARCHAR(100) | False | 0 | None |
| state | VARCHAR(100) | False | 0 | None |
| zip_code | VARCHAR(20) | False | 0 | None |
| country | VARCHAR(100) | False | 0 | None |
| notes | TEXT | False | 0 | None |
| bank_account_number | VARCHAR(50) | False | 0 | None |
| routing_number | VARCHAR(50) | False | 0 | None |
| billing_rate | VARCHAR(50) | False | 0 | None |
| terms | VARCHAR(100) | False | 0 | None |
| account_no | VARCHAR(100) | False | 0 | None |
| default_expense_category_id | INTEGER | False | 0 | None |
| opening_balance | VARCHAR(50) | False | 0 | None |
| opening_balance_date | VARCHAR(20) | False | 0 | None |
| billing_address_line1 | VARCHAR(255) | False | 0 | None |
| billing_address_city | VARCHAR(100) | False | 0 | None |
| billing_address_state | VARCHAR(100) | False | 0 | None |
| billing_address_zip | VARCHAR(20) | False | 0 | None |
| billing_address_country | VARCHAR(100) | False | 0 | None |

### `widget_feedback` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| company_id | INTEGER | True | 0 | None |
| widget | VARCHAR(64) | True | 0 | None |
| rating | VARCHAR(4) | True | 0 | None |
| comment | TEXT | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

## taxjar

Database bytes: 614400; SHA-256: `c64cbd4b7753f80d1722ce7df5c19701a652b9a6ea32e115e5ff9a937fafbf78`.

### `address` (2 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| street1 | VARCHAR(255) | False | 0 | None |
| street2 | VARCHAR(255) | False | 0 | None |
| city | VARCHAR(120) | True | 0 | None |
| state | VARCHAR(10) | True | 0 | None |
| zip | VARCHAR(20) | True | 0 | None |
| country | VARCHAR(2) | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `alembic_version` (1 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| version_num | VARCHAR(32) | True | 1 | None |

### `api_token` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| business_profile_id | INTEGER | False | 0 | None |
| environment | VARCHAR(16) | True | 0 | None |
| token | VARCHAR(128) | True | 0 | None |
| generated_at | DATETIME | True | 0 | None |

### `autofile_enrollment` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| nexus_state_id | INTEGER | True | 0 | None |
| status | VARCHAR(16) | True | 0 | None |
| cost_per_filing | NUMERIC(14, 2) | True | 0 | None |
| enrolled_at | DATETIME | False | 0 | None |
| created_at | DATETIME | True | 0 | None |

### `business_profile` (1 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| business_name | VARCHAR(255) | True | 0 | None |
| federal_tax_id | VARCHAR(32) | False | 0 | None |
| default_ship_from_address_id | INTEGER | False | 0 | None |
| billing_address_id | INTEGER | False | 0 | None |
| plan | VARCHAR(32) | True | 0 | None |
| trial_ends_at | DATETIME | False | 0 | None |
| autofile_account_number | VARCHAR(64) | False | 0 | None |
| autofile_routing_number | VARCHAR(32) | False | 0 | None |
| autofile_account_type | VARCHAR(16) | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |
| notify_due_date_reminders | BOOLEAN | True | 0 | 1 |
| notify_linked_account_disconnect | BOOLEAN | True | 0 | 1 |

### `csv_import` (4 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| filename | VARCHAR(255) | True | 0 | None |
| imported_transactions | INTEGER | False | 0 | None |
| failed_rows | INTEGER | False | 0 | None |
| status | VARCHAR(16) | True | 0 | None |
| created_at | DATETIME | True | 0 | None |

### `dbchangelog` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| change_id | VARCHAR(255) | True | 0 | None |
| author | VARCHAR(255) | True | 0 | None |
| filename | VARCHAR(500) | False | 0 | None |
| date_executed | DATETIME | True | 0 | None |
| order_executed | INTEGER | True | 0 | None |
| description | TEXT | True | 0 | None |
| tag | VARCHAR(100) | False | 0 | None |
| checksum | VARCHAR(64) | False | 0 | None |
| deployment_id | VARCHAR(100) | False | 0 | None |
| rollback_sql | TEXT | False | 0 | None |
| details | TEXT | False | 0 | None |
| contexts | VARCHAR(500) | False | 0 | None |
| labels | VARCHAR(500) | False | 0 | None |
| liquibase_version | VARCHAR(50) | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `dummy_rl_env_mock_table` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| snapshot_id | VARCHAR(64) | True | 0 | None |
| payload | TEXT | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `economic_nexus_result` (8 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| state | VARCHAR(2) | True | 0 | None |
| status | VARCHAR(16) | True | 0 | None |
| sales_amount | NUMERIC(14, 2) | True | 0 | None |
| transaction_count | INTEGER | True | 0 | None |
| threshold_amount | NUMERIC(14, 2) | True | 0 | None |
| threshold_count | INTEGER | False | 0 | None |
| evaluated_at | DATETIME | True | 0 | None |

### `exempt_customer` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| name | VARCHAR(255) | True | 0 | None |
| customer_external_id | VARCHAR(128) | True | 0 | None |
| location | VARCHAR(255) | False | 0 | None |
| exemption_type | VARCHAR(32) | True | 0 | None |
| exempt_region | VARCHAR(255) | False | 0 | None |
| certificate_url | VARCHAR(512) | False | 0 | None |
| expiration_date | DATE | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `filing` (7 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| nexus_state_id | INTEGER | False | 0 | None |
| state | VARCHAR(2) | True | 0 | None |
| tax_period | VARCHAR(64) | True | 0 | None |
| tax_amount_paid | NUMERIC(14, 2) | True | 0 | None |
| discount | NUMERIC(14, 2) | True | 0 | None |
| filed_on | DATE | True | 0 | None |
| return_copy_url | VARCHAR(512) | False | 0 | None |
| source | VARCHAR(16) | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| district_id | INTEGER | True | 0 | '0' |
| pay_period_id | INTEGER | False | 0 | None |
| due_by | DATE | False | 0 | None |
| description | VARCHAR(1024) | False | 0 | None |
| close_period | BOOLEAN | True | 0 | 1 |

### `linked_account` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| business_profile_id | INTEGER | False | 0 | None |
| provider | VARCHAR(32) | True | 0 | None |
| display_name | VARCHAR(255) | True | 0 | None |
| status | VARCHAR(32) | True | 0 | None |
| is_pro_only | BOOLEAN | True | 0 | None |
| last_import_at | DATETIME | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `nexus_address` (1 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| nexus_state_id | INTEGER | True | 0 | None |
| address_id | INTEGER | True | 0 | None |
| is_primary | BOOLEAN | True | 0 | None |
| tax_source | VARCHAR(16) | False | 0 | None |
| created_at | DATETIME | True | 0 | None |

### `nexus_state` (6 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| state | VARCHAR(2) | True | 0 | None |
| has_nexus | BOOLEAN | True | 0 | None |
| established_on | DATE | False | 0 | None |
| filing_frequency | VARCHAR(16) | False | 0 | None |
| api_enabled | BOOLEAN | True | 0 | None |
| is_collecting | BOOLEAN | True | 0 | None |
| tax_source | VARCHAR(16) | False | 0 | None |
| shipping_taxable | BOOLEAN | True | 0 | None |
| next_filing_due | DATE | False | 0 | None |
| autofile_enrolled | BOOLEAN | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |
| business_name | VARCHAR(255) | False | 0 | None |
| state_tax_id | VARCHAR(64) | False | 0 | None |
| license_type | VARCHAR(64) | False | 0 | None |
| license_effective_on | DATE | False | 0 | None |
| scheduled_frequency | VARCHAR(16) | False | 0 | None |
| scheduled_frequency_on | DATE | False | 0 | None |
| nexus_removed_on | DATE | False | 0 | None |
| nexus_removal_reason | VARCHAR(64) | False | 0 | None |
| scheduled_business_name | VARCHAR(255) | False | 0 | None |
| scheduled_business_name_on | DATE | False | 0 | None |
| scheduled_shipping_taxable | BOOLEAN | False | 0 | None |
| scheduled_shipping_taxable_on | DATE | False | 0 | None |

### `pay_period` (3030 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| district_id | INTEGER | True | 0 | None |
| name | VARCHAR(64) | True | 0 | None |
| due_by | DATE | False | 0 | None |
| completed | BOOLEAN | True | 0 | None |
| sort_order | INTEGER | True | 0 | None |
| created_at | DATETIME | True | 0 | None |

### `payment_method` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| card_last4 | VARCHAR(4) | True | 0 | None |
| exp_month | INTEGER | True | 0 | None |
| exp_year | INTEGER | True | 0 | None |
| postal_code | VARCHAR(20) | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `plan_tier` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| family | VARCHAR(16) | True | 0 | None |
| volume_band | VARCHAR(8) | True | 0 | None |
| monthly_transaction_cap | INTEGER | True | 0 | None |
| billing_frequency | VARCHAR(16) | True | 0 | None |
| price | NUMERIC(14, 2) | True | 0 | None |
| is_recommended | BOOLEAN | True | 0 | None |
| created_at | DATETIME | True | 0 | None |

### `product` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| name | VARCHAR(255) | True | 0 | None |
| external_id | VARCHAR(128) | False | 0 | None |
| linked_account_id | INTEGER | False | 0 | None |
| tax_category_id | INTEGER | False | 0 | None |
| is_exempt | BOOLEAN | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `product_tax_category` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| name | VARCHAR(255) | True | 0 | None |
| product_tax_code | VARCHAR(32) | True | 0 | None |
| default_taxable | BOOLEAN | True | 0 | None |
| created_at | DATETIME | True | 0 | None |

### `security_settings` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| business_profile_id | INTEGER | False | 0 | None |
| two_factor_enabled | BOOLEAN | True | 0 | None |
| recovery_keys | TEXT | False | 0 | None |
| password_updated_at | DATETIME | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `state_summary` (130 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| state | VARCHAR(2) | True | 0 | None |
| period | VARCHAR(7) | True | 0 | None |
| view | VARCHAR(16) | True | 0 | None |
| gross_sales | NUMERIC(14, 2) | True | 0 | None |
| marketplace_sales | NUMERIC(14, 2) | True | 0 | None |
| deductions_exemptions | NUMERIC(14, 2) | True | 0 | None |
| sales_subject_to_state_tax | NUMERIC(14, 2) | True | 0 | None |
| sales_subject_to_local_tax | NUMERIC(14, 2) | True | 0 | None |
| state_local_total | NUMERIC(14, 2) | True | 0 | None |
| payments_made | NUMERIC(14, 2) | True | 0 | None |
| min_or_expected_due | NUMERIC(14, 2) | True | 0 | None |
| timely_filing_discount | NUMERIC(14, 2) | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| exclusions | NUMERIC(14, 2) | False | 0 | None |
| state_tax | NUMERIC(14, 2) | False | 0 | None |
| county_tax | NUMERIC(14, 2) | False | 0 | None |
| district_tax | NUMERIC(14, 2) | False | 0 | None |
| district_taxable_sales | NUMERIC(14, 2) | False | 0 | None |
| wholesaling_sales | NUMERIC(14, 2) | False | 0 | None |
| wholesaling_tax | NUMERIC(14, 2) | False | 0 | None |
| retailing_sales | NUMERIC(14, 2) | False | 0 | None |
| retailing_tax | NUMERIC(14, 2) | False | 0 | None |
| grocery_taxable_sales | NUMERIC(14, 2) | False | 0 | None |
| grocery_tax | NUMERIC(14, 2) | False | 0 | None |
| bo_retailing_sales | NUMERIC(14, 2) | False | 0 | None |
| bo_retailing_tax | NUMERIC(14, 2) | False | 0 | None |
| bo_wholesaling_sales | NUMERIC(14, 2) | False | 0 | None |
| bo_wholesaling_tax | NUMERIC(14, 2) | False | 0 | None |
| bo_services_sales | NUMERIC(14, 2) | False | 0 | None |
| bo_services_tax | NUMERIC(14, 2) | False | 0 | None |
| bo_credit | NUMERIC(14, 2) | False | 0 | None |
| bo_total | NUMERIC(14, 2) | False | 0 | None |
| service_fee | NUMERIC(14, 2) | False | 0 | None |
| vendor_compensation | NUMERIC(14, 2) | False | 0 | None |
| dealer_discount | NUMERIC(14, 2) | False | 0 | None |
| collection_allowance | NUMERIC(14, 2) | False | 0 | None |
| seller_discount | NUMERIC(14, 2) | False | 0 | None |
| grocery_discount | NUMERIC(14, 2) | False | 0 | None |
| vendor_collection_credit | NUMERIC(14, 2) | False | 0 | None |
| accounting_credit | NUMERIC(14, 2) | False | 0 | None |
| excess_accounting_credit | NUMERIC(14, 2) | False | 0 | None |
| credit_amount | NUMERIC(14, 2) | False | 0 | None |
| credit_label | VARCHAR(64) | False | 0 | None |
| deductions_breakdown | JSON | True | 0 | None |

### `state_summary_jurisdiction` (20 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| state_summary_id | INTEGER | True | 0 | None |
| jurisdiction_code | VARCHAR(32) | True | 0 | None |
| jurisdiction_name | VARCHAR(255) | True | 0 | None |
| total_sales | NUMERIC(14, 2) | True | 0 | None |
| deductions | NUMERIC(14, 2) | True | 0 | None |
| tax_rate | NUMERIC(6, 4) | True | 0 | None |
| taxable_sales | NUMERIC(14, 2) | True | 0 | None |
| tax_amount | NUMERIC(14, 2) | True | 0 | None |

### `state_summary_section_row` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| state_summary_id | INTEGER | True | 0 | None |
| section_id | VARCHAR(32) | True | 0 | None |
| group_title | VARCHAR(128) | False | 0 | None |
| sort_order | INTEGER | True | 0 | None |
| is_total | BOOLEAN | True | 0 | None |
| label | VARCHAR(255) | True | 0 | None |
| code | VARCHAR(32) | False | 0 | None |
| rate | NUMERIC(6, 4) | False | 0 | None |
| values_json | JSON | True | 0 | None |

### `subscription` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| business_profile_id | INTEGER | False | 0 | None |
| plan_family | VARCHAR(16) | True | 0 | None |
| plan_tier_id | INTEGER | False | 0 | None |
| billing_frequency | VARCHAR(16) | True | 0 | None |
| status | VARCHAR(16) | True | 0 | None |
| trial_ends_at | DATETIME | False | 0 | None |
| flex_fee_ack | BOOLEAN | True | 0 | None |
| payment_method_id | INTEGER | False | 0 | None |
| activated_at | DATETIME | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `transaction` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| external_id | VARCHAR(64) | True | 0 | None |
| type | VARCHAR(16) | True | 0 | None |
| order_date | DATE | True | 0 | None |
| reporting_month | VARCHAR(7) | True | 0 | None |
| linked_account_id | INTEGER | False | 0 | None |
| ship_from_address_id | INTEGER | False | 0 | None |
| ship_to_address_id | INTEGER | False | 0 | None |
| ship_to_state | VARCHAR(2) | False | 0 | None |
| provider | VARCHAR(32) | False | 0 | None |
| is_marketplace | BOOLEAN | True | 0 | None |
| shipping | NUMERIC(14, 2) | True | 0 | None |
| handling | NUMERIC(14, 2) | True | 0 | None |
| discount | NUMERIC(14, 2) | True | 0 | None |
| subtotal | NUMERIC(14, 2) | True | 0 | None |
| sales_tax | NUMERIC(14, 2) | True | 0 | None |
| total | NUMERIC(14, 2) | True | 0 | None |
| exemption_type | VARCHAR(32) | False | 0 | None |
| created_at | DATETIME | True | 0 | None |

### `transaction_exemption_override` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| csv_import_id | INTEGER | True | 0 | None |
| transaction_external_id | VARCHAR(64) | True | 0 | None |
| exemption_type | VARCHAR(32) | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `transaction_line_item` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| transaction_id | INTEGER | True | 0 | None |
| product_id | INTEGER | False | 0 | None |
| description | VARCHAR(255) | True | 0 | None |
| quantity | INTEGER | True | 0 | None |
| unit_price | NUMERIC(14, 2) | True | 0 | None |
| amount | NUMERIC(14, 2) | True | 0 | None |

### `user` (2 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| business_profile_id | INTEGER | False | 0 | None |
| first_name | VARCHAR(120) | True | 0 | None |
| last_name | VARCHAR(120) | True | 0 | None |
| email | VARCHAR(255) | True | 0 | None |
| role | VARCHAR(16) | True | 0 | None |
| status | VARCHAR(16) | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

## excel

Database bytes: 1530482688; SHA-256: `4186de5b1647ac3c0da5acd9e39bca11d9f700939122dff687bf6fd574161a1a`.

### `alembic_version` (1 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| version_num | VARCHAR(32) | True | 1 | None |

### `cell_formats` (30295 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| format_hash | VARCHAR(64) | True | 1 | None |
| format_data | TEXT | True | 0 | None |
| reference_count | INTEGER | True | 0 | None |
| first_seen_at | DATETIME | True | 0 | None |

### `cell_versions` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| cell_id | INTEGER | False | 0 | None |
| sheet_id | VARCHAR(36) | True | 0 | None |
| row | INTEGER | True | 0 | None |
| col | INTEGER | True | 0 | None |
| value | TEXT | False | 0 | None |
| formula | TEXT | False | 0 | None |
| content_hash | VARCHAR(64) | False | 0 | None |
| change_type | VARCHAR(32) | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| user_id | INTEGER | False | 0 | None |
| new_value | TEXT | False | 0 | None |
| batch_id | VARCHAR(36) | False | 0 | None |

### `cells` (6674483 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| sheet_id | VARCHAR(36) | True | 0 | None |
| row | INTEGER | True | 0 | None |
| col | INTEGER | True | 0 | None |
| value | TEXT | False | 0 | None |
| formula | TEXT | False | 0 | None |
| display_value | TEXT | False | 0 | None |
| data_type | VARCHAR(32) | True | 0 | None |
| content_hash | VARCHAR(64) | False | 0 | None |
| format_hash | VARCHAR(64) | False | 0 | None |
| note | TEXT | False | 0 | None |
| hyperlink | TEXT | False | 0 | None |
| updated_at | DATETIME | True | 0 | None |
| dv | TEXT | False | 0 | None |

### `col_metadata` (131056 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| sheet_id | VARCHAR(36) | True | 1 | None |
| col | INTEGER | True | 2 | None |
| width | INTEGER | False | 0 | None |
| is_hidden | BOOLEAN | True | 0 | None |
| format_hash | VARCHAR(64) | False | 0 | None |

### `comment_mentions` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| comment_id | INTEGER | True | 0 | None |
| entity_type | VARCHAR(32) | False | 0 | None |
| entity_id | INTEGER | False | 0 | None |
| meta | TEXT | False | 0 | None |

### `comments` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| workbook_id | VARCHAR(36) | True | 0 | None |
| sheet_id | VARCHAR(36) | True | 0 | None |
| user_id | INTEGER | True | 0 | None |
| row_start | INTEGER | True | 0 | None |
| col_start | INTEGER | True | 0 | None |
| row_end | INTEGER | False | 0 | None |
| col_end | INTEGER | False | 0 | None |
| cell_ref | VARCHAR(64) | False | 0 | None |
| content | TEXT | False | 0 | None |
| is_resolved | BOOLEAN | True | 0 | None |
| parent_comment_id | INTEGER | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `conditional_formatting_rules` (577 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| sheet_id | VARCHAR(36) | True | 0 | None |
| rule_type | VARCHAR(32) | True | 0 | None |
| operator | VARCHAR(32) | False | 0 | None |
| values | TEXT | False | 0 | None |
| ranges | TEXT | True | 0 | None |
| format_style | TEXT | True | 0 | None |
| priority | INTEGER | True | 0 | None |
| stop_if_true | BOOLEAN | True | 0 | None |
| enabled | BOOLEAN | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `dummy_rl_env_mock_table` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| snapshot_id | VARCHAR(64) | True | 0 | None |
| payload | TEXT | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `folders` (33 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| name | VARCHAR(255) | True | 0 | None |
| owner_id | INTEGER | True | 0 | None |
| parent_folder_id | INTEGER | False | 0 | None |
| is_deleted | BOOLEAN | True | 0 | None |
| deleted_at | DATETIME | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `named_ranges` (544241 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| workbook_id | VARCHAR(36) | True | 0 | None |
| sheet_id | VARCHAR(36) | False | 0 | None |
| name | VARCHAR(255) | True | 0 | None |
| range_ref | VARCHAR(255) | True | 0 | None |
| created_at | DATETIME | True | 0 | None |

### `notes` (169 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| workbook_id | VARCHAR(36) | True | 0 | None |
| sheet_id | VARCHAR(36) | True | 0 | None |
| user_id | INTEGER | True | 0 | None |
| row | INTEGER | True | 0 | None |
| col | INTEGER | True | 0 | None |
| cell_ref | VARCHAR(64) | False | 0 | None |
| content | TEXT | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `row_metadata` (1488220 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| sheet_id | VARCHAR(36) | True | 1 | None |
| row | INTEGER | True | 2 | None |
| height | INTEGER | False | 0 | None |
| is_hidden | BOOLEAN | True | 0 | None |
| format_hash | VARCHAR(64) | False | 0 | None |

### `sheets` (2537 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(36) | True | 1 | None |
| workbook_id | VARCHAR(36) | True | 0 | None |
| name | VARCHAR(255) | True | 0 | None |
| sheet_index | INTEGER | True | 0 | None |
| frozen_rows | INTEGER | True | 0 | None |
| frozen_cols | INTEGER | True | 0 | None |
| default_row_height | INTEGER | True | 0 | None |
| default_col_width | INTEGER | True | 0 | None |
| is_hidden | BOOLEAN | True | 0 | None |
| is_protected | BOOLEAN | True | 0 | None |
| metadata | TEXT | False | 0 | None |
| is_deleted | BOOLEAN | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `stock_images` (135 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| url | VARCHAR(512) | True | 0 | None |
| title | VARCHAR(255) | True | 0 | None |
| category | VARCHAR(64) | True | 0 | None |
| premium | BOOLEAN | True | 0 | None |
| created_at | DATETIME | True | 0 | None |

### `user_workbook_preferences` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| user_id | INTEGER | True | 1 | None |
| workbook_id | VARCHAR(36) | True | 2 | None |
| preferences | TEXT | False | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `users` (39 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| email | VARCHAR(255) | True | 0 | None |
| name | VARCHAR(255) | False | 0 | None |
| password_hash | VARCHAR(255) | False | 0 | None |
| avatar_url | VARCHAR(512) | False | 0 | None |
| is_deleted | BOOLEAN | True | 0 | None |
| deleted_at | DATETIME | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `workbook_links` (55 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| workbook_id | VARCHAR(36) | True | 0 | None |
| link_token | VARCHAR(64) | True | 0 | None |
| permission | VARCHAR(32) | False | 0 | None |
| is_active | BOOLEAN | True | 0 | None |
| expires_at | DATETIME | False | 0 | None |
| created_by | INTEGER | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| access_count | INTEGER | True | 0 | None |
| password_hash | VARCHAR(128) | False | 0 | None |

### `workbook_shares` (24 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| workbook_id | VARCHAR(36) | True | 0 | None |
| shared_with_user_id | INTEGER | True | 0 | None |
| permission | VARCHAR(32) | False | 0 | None |
| shared_by | INTEGER | False | 0 | None |
| shared_at | DATETIME | True | 0 | None |

### `workbook_versions` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| workbook_id | VARCHAR(36) | True | 0 | None |
| version_number | INTEGER | False | 0 | None |
| created_by | INTEGER | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| description | TEXT | False | 0 | None |
| is_auto_save | BOOLEAN | False | 0 | None |
| metadata_snapshot | TEXT | False | 0 | None |

### `workbooks` (425 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(36) | True | 1 | None |
| title | VARCHAR(512) | False | 0 | None |
| owner_id | INTEGER | True | 0 | None |
| folder_id | INTEGER | False | 0 | None |
| active_sheet_id | VARCHAR(36) | False | 0 | None |
| metadata | TEXT | False | 0 | None |
| is_deleted | BOOLEAN | True | 0 | None |
| deleted_at | DATETIME | False | 0 | None |
| deleted_by | INTEGER | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |
| last_accessed_at | DATETIME | False | 0 | None |

## whatsapp

Database bytes: 2265088; SHA-256: `8abdce2c07d538d5f57fb05231beef89719139fa9652e319b66d7be8b66a534c`.

### `alembic_version` (1 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| version_num | VARCHAR(32) | True | 1 | None |

### `auto_replies` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| owner_user_id | VARCHAR(64) | True | 0 | None |
| type | VARCHAR(16) | True | 0 | None |
| is_enabled | BOOLEAN | True | 0 | None |
| message_text | VARCHAR(1024) | True | 0 | None |
| schedule | VARCHAR(32) | True | 0 | None |
| custom_schedule | JSON | False | 0 | None |
| recipients | VARCHAR(32) | True | 0 | None |
| recipient_chat_ids | JSON | True | 0 | None |

### `broadcast_list_labels` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| broadcast_list_id | VARCHAR(64) | True | 1 | None |
| label_id | VARCHAR(64) | True | 2 | None |
| assigned_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `broadcast_list_members` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| broadcast_list_id | VARCHAR(64) | True | 1 | None |
| chat_id | VARCHAR(64) | True | 2 | None |
| added_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `broadcast_lists` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| owner_user_id | VARCHAR(64) | True | 0 | None |
| name | VARCHAR(100) | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| muted_until | DATETIME | False | 0 | None |
| archived | BOOLEAN | True | 0 | 0 |

### `broadcasts` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| owner_user_id | VARCHAR(64) | True | 0 | None |
| broadcast_list_id | VARCHAR(64) | False | 0 | None |
| audience_name | VARCHAR(100) | True | 0 | None |
| message_text | TEXT | True | 0 | None |
| button_json | JSON | False | 0 | None |
| recipient_count | INTEGER | True | 0 | 0 |
| estimated_cost | INTEGER | True | 0 | 0 |
| sent_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| metrics_synced | BOOLEAN | True | 0 | 0 |
| metrics_synced_at | DATETIME | False | 0 | None |
| name | VARCHAR(100) | False | 0 | None |
| attachment_url | TEXT | False | 0 | None |
| starred_at | DATETIME | False | 0 | None |
| attachment_kind | VARCHAR(16) | False | 0 | None |
| attachment_name | VARCHAR(255) | False | 0 | None |
| reply_to_broadcast_id | VARCHAR(64) | False | 0 | None |

### `business_profiles` (1 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| user_id | VARCHAR(64) | True | 1 | None |
| vertical | VARCHAR(40) | True | 0 | None |
| description | VARCHAR(512) | False | 0 | None |
| email | VARCHAR(128) | False | 0 | None |
| websites | JSON | True | 0 | None |
| street | VARCHAR(256) | False | 0 | None |
| city | VARCHAR(80) | False | 0 | None |
| state | VARCHAR(80) | False | 0 | None |
| postal_code | VARCHAR(20) | False | 0 | None |
| country | VARCHAR(80) | False | 0 | None |
| latitude | FLOAT | False | 0 | None |
| longitude | FLOAT | False | 0 | None |
| hours_mode | VARCHAR(20) | True | 0 | None |
| hours_schedule | JSON | True | 0 | None |
| timezone | VARCHAR(40) | True | 0 | None |
| is_official_business_account | BOOLEAN | True | 0 | None |
| legal_name | VARCHAR(200) | False | 0 | None |
| customer_care_phone | VARCHAR(20) | False | 0 | None |
| customer_care_email | VARCHAR(128) | False | 0 | None |
| grievance_officer_name | VARCHAR(200) | False | 0 | None |
| grievance_officer_email | VARCHAR(128) | False | 0 | None |
| business_type | VARCHAR(80) | False | 0 | None |
| customer_care_landline | VARCHAR(20) | False | 0 | None |
| grievance_officer_phone | VARCHAR(20) | False | 0 | None |
| grievance_officer_landline | VARCHAR(20) | False | 0 | None |
| cover_photo_url | TEXT | False | 0 | None |
| categories | JSON | True | 0 | '[]' |
| coverage_radius_miles | INTEGER | False | 0 | None |

### `channel_admin_invites` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| chat_id | VARCHAR(64) | True | 0 | None |
| contact_id | VARCHAR(64) | True | 0 | None |
| status | VARCHAR(16) | True | 0 | 'invited' |
| created_at | DATETIME | True | 0 | None |
| message_id | VARCHAR(64) | False | 0 | None |

### `channel_info` (278 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| chat_id | VARCHAR(64) | True | 1 | None |
| name | VARCHAR(128) | True | 0 | None |
| description | TEXT | False | 0 | None |
| is_verified | BOOLEAN | True | 0 | None |
| state | VARCHAR(16) | True | 0 | None |
| visibility | VARCHAR(10) | True | 0 | None |
| reactions_mode | VARCHAR(10) | True | 0 | None |
| follower_count | INTEGER | True | 0 | None |
| is_owner | BOOLEAN | True | 0 | 0 |
| is_following | BOOLEAN | True | 0 | 1 |
| category | VARCHAR(32) | False | 0 | None |
| activity_score | INTEGER | True | 0 | 0 |
| is_featured | BOOLEAN | True | 0 | 0 |
| region | VARCHAR(64) | False | 0 | None |
| net_follows_30d | INTEGER | True | 0 | '0' |

### `channel_posts` (703 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| message_id | VARCHAR(64) | True | 1 | None |
| view_count | INTEGER | True | 0 | None |
| reaction_counts | JSON | True | 0 | None |
| forward_count | INTEGER | True | 0 | None |

### `chat_labels` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| chat_id | VARCHAR(64) | True | 1 | None |
| label_id | VARCHAR(64) | True | 2 | None |
| assigned_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `chats` (293 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| owner_user_id | VARCHAR(64) | True | 0 | None |
| jid | VARCHAR(80) | False | 0 | None |
| type | VARCHAR(16) | True | 0 | None |
| title | VARCHAR(128) | False | 0 | None |
| description | VARCHAR(512) | False | 0 | None |
| profile_picture_url | VARCHAR(512) | False | 0 | None |
| contact_id | VARCHAR(64) | False | 0 | None |
| last_message_id | VARCHAR(64) | False | 0 | None |
| last_message_preview | VARCHAR(256) | False | 0 | None |
| last_activity_at | DATETIME | False | 0 | None |
| unread_count | INTEGER | True | 0 | None |
| unread_mention_count | INTEGER | True | 0 | None |
| marked_unread | BOOLEAN | True | 0 | None |
| read_only | BOOLEAN | True | 0 | None |
| is_favorite | BOOLEAN | True | 0 | None |
| is_pinned | BOOLEAN | True | 0 | None |
| pin_order | INTEGER | False | 0 | None |
| is_archived | BOOLEAN | True | 0 | None |
| muted_until | DATETIME | False | 0 | None |
| draft_text | TEXT | False | 0 | None |
| draft_updated_at | DATETIME | False | 0 | None |
| ephemeral_duration | INTEGER | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | False | 0 | None |
| notes | TEXT | False | 0 | None |
| notes_updated_at | DATETIME | False | 0 | None |
| reported | BOOLEAN | True | 0 | 0 |

### `collection_products` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| collection_id | VARCHAR(64) | True | 1 | None |
| product_id | VARCHAR(64) | True | 2 | None |

### `collections` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| owner_user_id | VARCHAR(64) | True | 0 | None |
| name | VARCHAR(100) | True | 0 | None |
| status | VARCHAR(16) | True | 0 | None |

### `communities` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| owner_user_id | VARCHAR(64) | True | 0 | None |
| name | VARCHAR(128) | True | 0 | None |
| description | TEXT | False | 0 | None |
| profile_picture_url | VARCHAR(512) | False | 0 | None |
| sort_order | INTEGER | True | 0 | 0 |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| created_by_name | VARCHAR(128) | False | 0 | None |
| is_member | BOOLEAN | True | 0 | 1 |

### `community_admins` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| community_id | VARCHAR(64) | True | 0 | None |
| name | VARCHAR(128) | False | 0 | None |
| phone_e164 | VARCHAR(20) | False | 0 | None |
| about | VARCHAR(256) | False | 0 | None |
| profile_picture_url | VARCHAR(512) | False | 0 | None |
| sort_order | INTEGER | True | 0 | 0 |

### `community_groups` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| community_id | VARCHAR(64) | True | 0 | None |
| chat_id | VARCHAR(64) | False | 0 | None |
| name | VARCHAR(128) | True | 0 | None |
| profile_picture_url | VARCHAR(512) | False | 0 | None |
| is_announcement | BOOLEAN | True | 0 | 0 |
| is_member | BOOLEAN | True | 0 | 1 |
| member_count | INTEGER | True | 0 | 0 |
| last_message_preview | VARCHAR(256) | False | 0 | None |
| last_message_sender_prefix | VARCHAR(64) | False | 0 | None |
| last_activity_at | DATETIME | False | 0 | None |
| unread_count | INTEGER | True | 0 | 0 |
| sort_order | INTEGER | True | 0 | 0 |
| is_suggested | BOOLEAN | True | 0 | 0 |
| is_cancelled | BOOLEAN | True | 0 | 0 |
| description | VARCHAR(512) | False | 0 | None |

### `community_members` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| community_id | VARCHAR(64) | True | 0 | None |
| name | VARCHAR(128) | False | 0 | None |
| about | VARCHAR(256) | False | 0 | None |
| profile_picture_url | VARCHAR(512) | False | 0 | None |
| role | VARCHAR(16) | True | 0 | 'member' |
| is_self | BOOLEAN | True | 0 | 0 |
| sort_order | INTEGER | True | 0 | 0 |
| phone_e164 | VARCHAR(20) | False | 0 | None |

### `contacts` (20 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| owner_user_id | VARCHAR(64) | True | 0 | None |
| jid | VARCHAR(80) | True | 0 | None |
| phone_e164 | VARCHAR(20) | False | 0 | None |
| saved_name | VARCHAR(80) | False | 0 | None |
| push_name | VARCHAR(80) | False | 0 | None |
| about | VARCHAR(139) | False | 0 | None |
| profile_picture_url | VARCHAR(512) | False | 0 | None |
| is_business | BOOLEAN | True | 0 | None |
| is_verified | BOOLEAN | True | 0 | None |
| is_blocked | BOOLEAN | True | 0 | None |
| is_my_contact | BOOLEAN | True | 0 | None |
| is_wa_contact | BOOLEAN | True | 0 | None |
| sync_state | VARCHAR(16) | True | 0 | None |
| last_seen_at | DATETIME | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | False | 0 | None |
| status_muted | BOOLEAN | True | 0 | 0 |
| first_name | VARCHAR(80) | False | 0 | None |
| last_name | VARCHAR(80) | False | 0 | None |
| country_iso | VARCHAR(2) | False | 0 | None |

### `dbchangelog` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| change_id | VARCHAR(255) | True | 0 | None |
| author | VARCHAR(255) | True | 0 | None |
| filename | VARCHAR(500) | False | 0 | None |
| date_executed | DATETIME | True | 0 | None |
| order_executed | INTEGER | True | 0 | None |
| description | TEXT | True | 0 | None |
| tag | VARCHAR(100) | False | 0 | None |
| checksum | VARCHAR(64) | False | 0 | None |
| deployment_id | VARCHAR(100) | False | 0 | None |
| rollback_sql | TEXT | False | 0 | None |
| details | TEXT | False | 0 | None |
| contexts | VARCHAR(500) | False | 0 | None |
| labels | VARCHAR(500) | False | 0 | None |
| liquibase_version | VARCHAR(50) | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `dummy_rl_env_mock_table` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| snapshot_id | VARCHAR(64) | True | 0 | None |
| payload | TEXT | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `group_info` (2 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| chat_id | VARCHAR(64) | True | 1 | None |
| subject | VARCHAR(128) | True | 0 | None |
| description | TEXT | False | 0 | None |
| is_announcement | BOOLEAN | True | 0 | None |
| who_can_send_messages | VARCHAR(10) | True | 0 | None |
| who_can_edit_info | VARCHAR(10) | True | 0 | None |
| who_can_add_members | VARCHAR(10) | True | 0 | None |
| approve_new_members | BOOLEAN | True | 0 | None |
| ephemeral_duration | INTEGER | True | 0 | None |
| member_count | INTEGER | True | 0 | None |
| invite_via_link_enabled | BOOLEAN | True | 0 | 0 |
| send_message_history | BOOLEAN | True | 0 | 0 |
| invite_code | VARCHAR(32) | False | 0 | None |

### `group_member_events` (8 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| chat_id | VARCHAR(64) | True | 0 | None |
| user_jid | VARCHAR(80) | True | 0 | None |
| action | VARCHAR(16) | True | 0 | None |
| name_snapshot | VARCHAR(128) | False | 0 | None |
| photo_snapshot | VARCHAR(512) | False | 0 | None |
| happened_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `group_members` (16 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| chat_id | VARCHAR(64) | True | 0 | None |
| user_jid | VARCHAR(80) | True | 0 | None |
| role | VARCHAR(16) | True | 0 | None |
| joined_at | DATETIME | False | 0 | None |
| member_tag | VARCHAR(30) | False | 0 | None |

### `interactive_messages` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| message_id | VARCHAR(64) | True | 1 | None |
| kind | VARCHAR(16) | True | 0 | None |
| header_text | VARCHAR(60) | False | 0 | None |
| body_text | TEXT | True | 0 | None |
| footer_text | VARCHAR(60) | False | 0 | None |
| list_button_text | VARCHAR(20) | False | 0 | None |
| sections | JSON | False | 0 | None |
| buttons | JSON | False | 0 | None |

### `labels` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| owner_user_id | VARCHAR(64) | True | 0 | None |
| name | VARCHAR(100) | True | 0 | None |
| color | INTEGER | True | 0 | None |
| position | INTEGER | True | 0 | None |
| is_predefined | BOOLEAN | True | 0 | None |
| dot_color | VARCHAR(9) | True | 0 | '#90a841' |

### `message_carts` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| message_id | VARCHAR(64) | True | 1 | None |
| item_count | INTEGER | True | 0 | '0' |
| total_amount | INTEGER | True | 0 | '0' |
| currency | VARCHAR(8) | True | 0 | 'INR' |
| items | JSON | True | 0 | None |

### `message_contacts` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| message_id | VARCHAR(64) | True | 1 | None |
| idx | INTEGER | True | 2 | None |
| contact_jid | VARCHAR(80) | False | 0 | None |
| display_name | VARCHAR(255) | True | 0 | None |
| phone_e164 | VARCHAR(32) | False | 0 | None |
| profile_picture_url | VARCHAR(512) | False | 0 | None |

### `message_events` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| message_id | VARCHAR(64) | True | 1 | None |
| name | VARCHAR(255) | True | 0 | None |
| description | TEXT | False | 0 | None |
| starts_at | DATETIME | True | 0 | None |
| ends_at | DATETIME | False | 0 | None |
| location | VARCHAR(255) | False | 0 | None |
| call_link | BOOLEAN | True | 0 | 0 |
| call_type | VARCHAR(8) | False | 0 | None |
| require_approval | BOOLEAN | True | 0 | 0 |
| is_cancelled | BOOLEAN | True | 0 | 0 |

### `message_media` (37 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| message_id | VARCHAR(64) | True | 1 | None |
| media_type | VARCHAR(16) | True | 0 | None |
| url | VARCHAR(2048) | True | 0 | None |
| mimetype | VARCHAR(80) | False | 0 | None |
| file_length | INTEGER | False | 0 | None |
| file_name | VARCHAR(255) | False | 0 | None |
| page_count | INTEGER | False | 0 | None |
| caption | TEXT | False | 0 | None |
| width | INTEGER | False | 0 | None |
| height | INTEGER | False | 0 | None |
| seconds | INTEGER | False | 0 | None |
| is_animated | BOOLEAN | True | 0 | None |
| ptt | BOOLEAN | True | 0 | None |
| gif_playback | BOOLEAN | True | 0 | None |
| view_once | BOOLEAN | True | 0 | 0 |

### `message_polls` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| message_id | VARCHAR(64) | True | 1 | None |
| question | TEXT | True | 0 | None |
| allow_multiple | BOOLEAN | True | 0 | 0 |

### `message_products` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| message_id | VARCHAR(64) | True | 1 | None |
| product_id | VARCHAR(64) | True | 0 | None |

### `message_reactions` (64 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| message_id | VARCHAR(64) | True | 1 | None |
| reactor_jid | VARCHAR(80) | True | 2 | None |
| emoji | VARCHAR(32) | True | 0 | None |
| sender_timestamp_ms | INTEGER | False | 0 | None |

### `message_status_replies` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| message_id | VARCHAR(64) | True | 1 | None |
| status_id | VARCHAR(64) | False | 0 | None |
| author_name | VARCHAR(255) | True | 0 | None |
| status_type | VARCHAR(10) | True | 0 | None |
| thumbnail_url | VARCHAR(2048) | False | 0 | None |
| status_text | TEXT | False | 0 | None |

### `message_text` (2252 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| message_id | VARCHAR(64) | True | 1 | None |
| body | TEXT | True | 0 | None |
| preview_title | VARCHAR(255) | False | 0 | None |
| preview_description | TEXT | False | 0 | None |
| preview_canonical_url | VARCHAR(2048) | False | 0 | None |

### `messages` (2264 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| stanza_id | VARCHAR(64) | False | 0 | None |
| chat_id | VARCHAR(64) | True | 0 | None |
| sender_jid | VARCHAR(80) | False | 0 | None |
| sender_contact_id | VARCHAR(64) | False | 0 | None |
| from_me | BOOLEAN | True | 0 | None |
| timestamp | DATETIME | True | 0 | None |
| type | VARCHAR(16) | True | 0 | None |
| status | INTEGER | True | 0 | None |
| push_name | VARCHAR(80) | False | 0 | None |
| broadcast | BOOLEAN | True | 0 | None |
| is_forwarded | BOOLEAN | True | 0 | None |
| forward_score | INTEGER | False | 0 | None |
| reply_to_message_id | VARCHAR(64) | False | 0 | None |
| mentions | JSON | False | 0 | None |
| deleted_for_everyone | BOOLEAN | True | 0 | None |
| deleted_for_me | BOOLEAN | True | 0 | None |
| edited_at | DATETIME | False | 0 | None |
| is_view_once | BOOLEAN | True | 0 | None |
| viewed_at | DATETIME | False | 0 | None |
| ephemeral_expiration | INTEGER | False | 0 | None |
| pinned_at | DATETIME | False | 0 | None |
| pin_expires_at | DATETIME | False | 0 | None |
| starred_at | DATETIME | False | 0 | None |
| reported_at | DATETIME | False | 0 | None |
| broadcast_id | VARCHAR(64) | False | 0 | None |
| forwarded_from_chat_id | VARCHAR(64) | False | 0 | None |
| forwarded_from_name | VARCHAR(128) | False | 0 | None |
| delivered_at | DATETIME | False | 0 | None |
| read_at | DATETIME | False | 0 | None |
| link_preview_disabled | BOOLEAN | True | 0 | 0 |

### `poll_options` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| message_id | VARCHAR(64) | True | 0 | None |
| idx | INTEGER | True | 0 | None |
| text | TEXT | True | 0 | None |

### `poll_votes` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| option_id | VARCHAR(64) | True | 1 | None |
| voter_jid | VARCHAR(80) | True | 2 | None |
| created_at | DATETIME | True | 0 | None |

### `products` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| owner_user_id | VARCHAR(64) | True | 0 | None |
| retailer_id | VARCHAR(100) | True | 0 | None |
| name | VARCHAR(200) | True | 0 | None |
| description | TEXT | False | 0 | None |
| price | INTEGER | True | 0 | None |
| sale_price | INTEGER | False | 0 | None |
| currency | VARCHAR(3) | True | 0 | None |
| image_urls | JSON | True | 0 | None |
| availability | VARCHAR(32) | True | 0 | None |
| condition | VARCHAR(16) | True | 0 | None |
| visibility | VARCHAR(16) | True | 0 | None |
| link | VARCHAR(2000) | False | 0 | None |
| category | VARCHAR(200) | False | 0 | None |
| brand | VARCHAR(120) | False | 0 | None |
| is_hidden | BOOLEAN | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| country_of_origin | VARCHAR(80) | False | 0 | None |
| importer_not_applicable | BOOLEAN | True | 0 | 0 |
| importer_name | VARCHAR(200) | False | 0 | None |
| importer_address_line1 | VARCHAR(300) | False | 0 | None |
| importer_address_line2 | VARCHAR(300) | False | 0 | None |
| importer_city | VARCHAR(120) | False | 0 | None |
| importer_region | VARCHAR(120) | False | 0 | None |
| importer_country | VARCHAR(80) | False | 0 | None |
| importer_zip | VARCHAR(20) | False | 0 | None |

### `quick_replies` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| owner_user_id | VARCHAR(64) | True | 0 | None |
| shortcut | VARCHAR(25) | True | 0 | None |
| message_text | VARCHAR(500) | True | 0 | None |
| media_attachment_url | VARCHAR(2048) | False | 0 | None |
| keyword_tags | JSON | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `status_privacy` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| owner_user_id | VARCHAR(64) | True | 1 | None |
| mode | VARCHAR(24) | True | 0 | 'my_contacts' |
| excluded_contact_ids | JSON | True | 0 | '[]' |
| included_contact_ids | JSON | True | 0 | '[]' |

### `status_views` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| status_id | VARCHAR(64) | True | 1 | None |
| viewer_user_id | VARCHAR(64) | True | 2 | None |
| viewed_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `statuses` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| sender_user_id | VARCHAR(64) | True | 0 | None |
| type | VARCHAR(10) | True | 0 | None |
| text_content | TEXT | False | 0 | None |
| media_url | VARCHAR(2048) | False | 0 | None |
| media_mimetype | VARCHAR(80) | False | 0 | None |
| media_duration_seconds | INTEGER | False | 0 | None |
| thumbnail_url | VARCHAR(2048) | False | 0 | None |
| background_color | VARCHAR(9) | False | 0 | None |
| font | VARCHAR(20) | False | 0 | None |
| caption | VARCHAR(1024) | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| expires_at | DATETIME | True | 0 | None |
| audience | VARCHAR(32) | True | 0 | None |

### `user_preferences` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| user_id | VARCHAR(64) | True | 1 | None |
| theme | VARCHAR(10) | True | 0 | None |
| wallpaper_url | VARCHAR(512) | False | 0 | None |
| enter_to_send | BOOLEAN | True | 0 | None |
| media_autodownload_photos | BOOLEAN | True | 0 | None |
| media_autodownload_videos | BOOLEAN | True | 0 | None |
| media_autodownload_audio | BOOLEAN | True | 0 | None |
| media_autodownload_documents | BOOLEAN | True | 0 | None |
| privacy_last_seen | VARCHAR(20) | True | 0 | None |
| privacy_profile_photo | VARCHAR(20) | True | 0 | None |
| privacy_about | VARCHAR(20) | True | 0 | None |
| privacy_status | VARCHAR(20) | True | 0 | None |
| privacy_groups | VARCHAR(20) | True | 0 | None |
| read_receipts_enabled | BOOLEAN | True | 0 | None |
| two_step_pin_set | BOOLEAN | True | 0 | None |
| privacy_online | VARCHAR(20) | True | 0 | 'everyone' |
| privacy_last_seen_excluded | JSON | True | 0 | '[]' |
| privacy_profile_photo_excluded | JSON | True | 0 | '[]' |
| privacy_about_excluded | JSON | True | 0 | '[]' |
| privacy_groups_excluded | JSON | True | 0 | '[]' |
| default_message_timer | VARCHAR(8) | True | 0 | 'off' |
| app_lock_enabled | BOOLEAN | True | 0 | 0 |
| block_unknown_messages | BOOLEAN | True | 0 | 0 |
| disable_link_previews | BOOLEAN | True | 0 | 0 |
| notif_messages_show | BOOLEAN | True | 0 | 0 |
| notif_messages_reactions | BOOLEAN | True | 0 | 0 |
| notif_messages_sound | BOOLEAN | True | 0 | 1 |
| notif_groups_show | BOOLEAN | True | 0 | 0 |
| notif_groups_reactions | BOOLEAN | True | 0 | 0 |
| notif_groups_sound | BOOLEAN | True | 0 | 1 |
| notif_status_show | BOOLEAN | True | 0 | 0 |
| notif_status_reactions | BOOLEAN | True | 0 | 0 |
| notif_status_sound | BOOLEAN | True | 0 | 1 |
| notif_show_previews | BOOLEAN | True | 0 | 1 |
| notif_outgoing_sounds | BOOLEAN | True | 0 | 0 |
| notif_background_sync | BOOLEAN | True | 0 | 0 |
| wallpaper_doodles | BOOLEAN | True | 0 | 1 |
| media_upload_quality | VARCHAR(10) | True | 0 | 'standard' |
| spell_check | BOOLEAN | True | 0 | 1 |
| replace_text_with_emoji | BOOLEAN | True | 0 | 1 |

### `users` (1 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| jid | VARCHAR(80) | True | 0 | None |
| phone_e164 | VARCHAR(20) | False | 0 | None |
| push_name | VARCHAR(80) | False | 0 | None |
| about | VARCHAR(139) | False | 0 | None |
| profile_picture_url | VARCHAR(512) | False | 0 | None |
| is_business | BOOLEAN | True | 0 | None |
| verified_name | VARCHAR(80) | False | 0 | None |
| is_verified | BOOLEAN | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | False | 0 | None |

## zoom

Database bytes: 1044480; SHA-256: `48ea60815bc04cc12989ef4e908e86627fe4318e2dd57973844ac679286cec74`.

### `ai_docs` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| owner_id | INTEGER | True | 0 | None |
| title | VARCHAR(255) | True | 0 | None |
| content_json | TEXT | False | 0 | None |
| last_viewed_at | DATETIME | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| deleted_at | DATETIME | False | 0 | None |

### `alembic_version` (1 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| version_num | VARCHAR(32) | True | 1 | None |

### `audit_log` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| actor_id | INTEGER | False | 0 | None |
| action | VARCHAR(64) | True | 0 | None |
| entity_type | VARCHAR(64) | True | 0 | None |
| entity_id | INTEGER | False | 0 | None |
| payload_json | TEXT | False | 0 | None |
| ip_address | VARCHAR(64) | False | 0 | None |
| user_agent | VARCHAR(512) | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `breakout_room_assignments` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| room_id | INTEGER | True | 0 | None |
| participant_id | INTEGER | True | 0 | None |
| assigned_at | DATETIME | True | 0 | None |
| joined_at | DATETIME | False | 0 | None |

### `breakout_rooms` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| session_id | INTEGER | True | 0 | None |
| display_order | INTEGER | True | 0 | '1' |
| name | VARCHAR(255) | True | 0 | None |
| created_at | DATETIME | True | 0 | None |

### `breakout_sessions` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| meeting_id | INTEGER | True | 0 | None |
| mode | INTEGER | True | 0 | '0' |
| status | VARCHAR(16) | True | 0 | 'not_started' |
| created_at | DATETIME | True | 0 | None |
| opened_at | DATETIME | False | 0 | None |
| closed_at | DATETIME | False | 0 | None |
| created_by_user_id | INTEGER | False | 0 | None |
| next_room_ordinal | INTEGER | True | 0 | '1' |

### `calendar_integrations` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | True | 0 | None |
| provider | VARCHAR(32) | True | 0 | None |
| account_email | VARCHAR(255) | False | 0 | None |
| is_connected | INTEGER | True | 0 | '0' |
| bidirectional_sync | INTEGER | True | 0 | '0' |
| show_invited_meetings | INTEGER | True | 0 | '1' |
| hide_external_invites | INTEGER | True | 0 | '0' |
| auth_expires_at | DATETIME | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `clip_comments` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| clip_id | INTEGER | True | 0 | None |
| author_id | INTEGER | False | 0 | None |
| body | TEXT | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `clips` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| owner_id | INTEGER | True | 0 | None |
| title | VARCHAR(255) | True | 0 | None |
| description | TEXT | False | 0 | None |
| duration_seconds | INTEGER | False | 0 | None |
| file_url | VARCHAR(1024) | False | 0 | None |
| thumbnail_url | VARCHAR(1024) | False | 0 | None |
| sharing_default | VARCHAR(32) | True | 0 | 'anyone_with_link' |
| require_passcode | INTEGER | True | 0 | '0' |
| require_email_for_guests | INTEGER | True | 0 | '0' |
| in_trash | INTEGER | True | 0 | '0' |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| deleted_at | DATETIME | False | 0 | None |

### `dbchangelog` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| change_id | VARCHAR(255) | True | 0 | None |
| author | VARCHAR(255) | True | 0 | None |
| filename | VARCHAR(500) | False | 0 | None |
| date_executed | DATETIME | True | 0 | None |
| order_executed | INTEGER | True | 0 | None |
| description | TEXT | True | 0 | None |
| tag | VARCHAR(100) | False | 0 | None |
| checksum | VARCHAR(64) | False | 0 | None |
| deployment_id | VARCHAR(100) | False | 0 | None |
| rollback_sql | TEXT | False | 0 | None |
| details | TEXT | False | 0 | None |
| contexts | VARCHAR(500) | False | 0 | None |
| labels | VARCHAR(500) | False | 0 | None |
| liquibase_version | VARCHAR(50) | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `meeting_agenda_shares` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| agenda_id | INTEGER | True | 0 | None |
| user_id | INTEGER | True | 0 | None |
| permission | VARCHAR(16) | True | 0 | 'view' |

### `meeting_agendas` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | True | 0 | None |
| meeting_id | INTEGER | False | 0 | None |
| title | VARCHAR(255) | True | 0 | None |
| body_json | TEXT | False | 0 | None |
| visibility | VARCHAR(16) | True | 0 | 'private' |
| in_trash | INTEGER | True | 0 | '0' |
| trashed_at | DATETIME | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| deleted_at | DATETIME | False | 0 | None |

### `meeting_alternative_hosts` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| meeting_id | INTEGER | True | 0 | None |
| user_id | INTEGER | True | 0 | None |

### `meeting_attachments` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| meeting_id | INTEGER | True | 0 | None |
| file_name | VARCHAR(255) | True | 0 | None |
| file_size | INTEGER | False | 0 | None |
| file_type | VARCHAR(64) | False | 0 | None |
| file_url | VARCHAR(1024) | False | 0 | None |
| uploaded_by | INTEGER | False | 0 | None |
| uploaded_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `meeting_interpretation` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| meeting_id | INTEGER | True | 0 | None |
| interpreter_email | VARCHAR(255) | True | 0 | None |
| languages_json | TEXT | False | 0 | None |
| is_sign_language | INTEGER | True | 0 | '0' |

### `meeting_invitees` (1371 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| meeting_id | INTEGER | True | 0 | None |
| email | VARCHAR(255) | True | 0 | None |
| name | VARCHAR(255) | False | 0 | None |
| user_id | INTEGER | False | 0 | None |
| response | VARCHAR(16) | True | 0 | 'pending' |
| invited_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `meeting_messages` (51 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| meeting_id | INTEGER | True | 0 | None |
| sender_participant_id | INTEGER | False | 0 | None |
| sender_name | VARCHAR(255) | True | 0 | None |
| recipient | VARCHAR(64) | True | 0 | 'Everyone' |
| body | TEXT | True | 0 | None |
| sent_at | DATETIME | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| parent_id | INTEGER | False | 0 | None |
| edited_at | DATETIME | False | 0 | None |
| deleted_at | DATETIME | False | 0 | None |

### `meeting_participants` (138 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| meeting_id | INTEGER | True | 0 | None |
| user_id | INTEGER | False | 0 | None |
| display_name | VARCHAR(255) | True | 0 | None |
| email | VARCHAR(255) | False | 0 | None |
| join_time | DATETIME | False | 0 | None |
| leave_time | DATETIME | False | 0 | None |
| duration_seconds | INTEGER | False | 0 | None |
| role | VARCHAR(16) | True | 0 | 'attendee' |
| status | VARCHAR(16) | True | 0 | 'in_meeting' |
| mic_on | INTEGER | True | 0 | '0' |
| video_on | INTEGER | True | 0 | '0' |
| pinned | BOOLEAN | True | 0 | 0 |
| nvf_status | VARCHAR(16) | False | 0 | None |

### `meeting_polls` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| meeting_id | INTEGER | True | 0 | None |
| title | VARCHAR(255) | True | 0 | None |
| questions_json | TEXT | True | 0 | None |
| anonymous | INTEGER | True | 0 | '0' |
| status | VARCHAR(16) | True | 0 | 'draft' |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `meeting_qa` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| meeting_id | INTEGER | True | 0 | None |
| enabled | INTEGER | True | 0 | '0' |
| allow_anonymous | INTEGER | True | 0 | '1' |
| allow_attendee_view | VARCHAR(16) | True | 0 | 'all' |

### `meeting_reactions` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| meeting_id | INTEGER | True | 0 | None |
| participant_id | INTEGER | False | 0 | None |
| user_id | INTEGER | False | 0 | None |
| sender_name | VARCHAR(255) | True | 0 | None |
| emoji | VARCHAR(16) | True | 0 | None |
| created_at | DATETIME | True | 0 | None |

### `meeting_registrants` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| meeting_id | INTEGER | True | 0 | None |
| email | VARCHAR(255) | True | 0 | None |
| first_name | VARCHAR(255) | False | 0 | None |
| last_name | VARCHAR(255) | False | 0 | None |
| organization | VARCHAR(255) | False | 0 | None |
| custom_fields_json | TEXT | False | 0 | None |
| status | VARCHAR(16) | True | 0 | 'pending' |
| registered_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `meeting_templates` (2 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | True | 0 | None |
| name | VARCHAR(255) | True | 0 | None |
| settings_json | TEXT | True | 0 | None |
| is_system | INTEGER | True | 0 | '0' |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| deleted_at | DATETIME | False | 0 | None |

### `meetings` (154 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| meeting_id | VARCHAR(16) | True | 0 | None |
| host_id | INTEGER | True | 0 | None |
| topic | VARCHAR(255) | True | 0 | None |
| description | TEXT | False | 0 | None |
| type | VARCHAR(32) | True | 0 | None |
| status | VARCHAR(16) | True | 0 | 'waiting' |
| start_time | DATETIME | False | 0 | None |
| duration_minutes | INTEGER | True | 0 | '40' |
| time_zone | VARCHAR(64) | False | 0 | None |
| is_recurring | INTEGER | True | 0 | '0' |
| recurrence_rule | TEXT | False | 0 | None |
| join_url | VARCHAR(1024) | False | 0 | None |
| invite_link | VARCHAR(1024) | False | 0 | None |
| passcode | VARCHAR(32) | False | 0 | None |
| encrypted_passcode | VARCHAR(255) | False | 0 | None |
| is_pmi | INTEGER | True | 0 | '0' |
| waiting_room | INTEGER | True | 0 | '1' |
| require_authentication | INTEGER | True | 0 | '0' |
| auto_recording | VARCHAR(16) | True | 0 | 'none' |
| join_before_host | INTEGER | True | 0 | '0' |
| mute_upon_entry | INTEGER | True | 0 | '0' |
| approval_type | INTEGER | True | 0 | '2' |
| region_block | TEXT | False | 0 | None |
| template_id | INTEGER | False | 0 | None |
| whiteboard_id | VARCHAR(64) | False | 0 | None |
| meeting_chat_continuous | INTEGER | True | 0 | '1' |
| my_notes_share | INTEGER | True | 0 | '1' |
| host_video_on | INTEGER | True | 0 | '1' |
| participant_video_on | INTEGER | True | 0 | '1' |
| audio_options | VARCHAR(16) | True | 0 | 'both' |
| ai_auto_start | INTEGER | True | 0 | '0' |
| ai_auto_start_questions | INTEGER | True | 0 | '0' |
| ai_auto_start_summary | INTEGER | True | 0 | '0' |
| ai_summary_template | VARCHAR(64) | True | 0 | 'general_template' |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| deleted_at | DATETIME | False | 0 | None |
| alternative_hosts | TEXT | False | 0 | None |
| encryption | VARCHAR(16) | True | 0 | 'enhanced' |
| enable_language_interpretation | INTEGER | True | 0 | '0' |
| sign_language_interpretation | INTEGER | True | 0 | '0' |
| registration_required | INTEGER | True | 0 | 0 |
| region_block_mode | VARCHAR(8) | True | 0 | 'block' |
| region_block_countries | TEXT | False | 0 | None |
| original_host_id | INTEGER | False | 0 | None |
| host_tools_lock_meeting | INTEGER | True | 0 | '0' |
| host_tools_waiting_room | INTEGER | True | 0 | '0' |
| host_tools_hide_profile_pictures | INTEGER | True | 0 | '0' |
| host_tools_allow_share_screen | INTEGER | True | 0 | '1' |
| host_tools_allow_chat | INTEGER | True | 0 | '0' |
| host_tools_allow_rename | INTEGER | True | 0 | '0' |
| host_tools_allow_unmute | INTEGER | True | 0 | '0' |
| host_tools_allow_start_video | INTEGER | True | 0 | '0' |
| host_tools_allow_share_whiteboards | INTEGER | True | 0 | '0' |
| host_tools_allow_request_cloud_recording | INTEGER | True | 0 | '1' |

### `notes` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| owner_id | INTEGER | True | 0 | None |
| meeting_id | INTEGER | False | 0 | None |
| title | VARCHAR(255) | True | 0 | None |
| content_json | TEXT | False | 0 | None |
| is_my_note | INTEGER | True | 0 | '1' |
| in_trash | INTEGER | True | 0 | '0' |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| deleted_at | DATETIME | False | 0 | None |

### `personal_contacts` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | True | 0 | None |
| contact_email | VARCHAR(255) | False | 0 | None |
| contact_name | VARCHAR(255) | False | 0 | None |
| contact_phone | VARCHAR(64) | False | 0 | None |
| source | VARCHAR(32) | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `personal_devices` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | True | 0 | None |
| name | VARCHAR(128) | False | 0 | None |
| device_type | VARCHAR(32) | False | 0 | None |
| os | VARCHAR(64) | False | 0 | None |
| version | VARCHAR(64) | False | 0 | None |
| last_seen_at | DATETIME | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `promotional_offers` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| title | VARCHAR(255) | True | 0 | None |
| body | TEXT | False | 0 | None |
| cta_label | VARCHAR(64) | False | 0 | None |
| cta_href | VARCHAR(1024) | False | 0 | None |
| image_url | VARCHAR(1024) | False | 0 | None |
| badge_label | VARCHAR(64) | False | 0 | None |
| starts_at | DATETIME | False | 0 | None |
| ends_at | DATETIME | False | 0 | None |
| target_plans_json | TEXT | False | 0 | None |
| is_active | INTEGER | True | 0 | '1' |
| sort_order | INTEGER | True | 0 | '0' |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `recent_activity` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | True | 0 | None |
| entity_type | VARCHAR(32) | True | 0 | None |
| entity_id | INTEGER | True | 0 | None |
| icon | VARCHAR(32) | False | 0 | None |
| title | VARCHAR(255) | True | 0 | None |
| href | VARCHAR(1024) | False | 0 | None |
| last_viewed_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `recording_chat_messages` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| recording_id | INTEGER | True | 0 | None |
| sender_user_id | INTEGER | False | 0 | None |
| sender_name | VARCHAR(255) | True | 0 | None |
| sender_initials | VARCHAR(8) | True | 0 | None |
| sender_color | VARCHAR(16) | True | 0 | None |
| timestamp_label | VARCHAR(16) | True | 0 | None |
| sent_at_seconds | INTEGER | True | 0 | '0' |
| body | TEXT | True | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `recording_files` (2 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| recording_id | INTEGER | True | 0 | None |
| file_type | VARCHAR(32) | True | 0 | None |
| file_extension | VARCHAR(16) | False | 0 | None |
| file_size_bytes | INTEGER | False | 0 | None |
| download_url | VARCHAR(1024) | False | 0 | None |
| play_url | VARCHAR(1024) | False | 0 | None |
| recording_type | VARCHAR(64) | False | 0 | None |
| status | VARCHAR(16) | True | 0 | 'completed' |
| in_trash | INTEGER | True | 0 | '0' |
| trashed_at | DATETIME | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `recording_shares` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| recording_id | INTEGER | True | 0 | None |
| shared_with_email | VARCHAR(255) | False | 0 | None |
| shared_with_user_id | INTEGER | False | 0 | None |
| permission | VARCHAR(16) | True | 0 | 'view' |
| expires_at | DATETIME | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `recordings` (2 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| uuid | VARCHAR(64) | True | 0 | None |
| meeting_id | INTEGER | False | 0 | None |
| host_id | INTEGER | True | 0 | None |
| topic | VARCHAR(255) | True | 0 | None |
| storage_type | VARCHAR(16) | True | 0 | None |
| start_time | DATETIME | False | 0 | None |
| duration_seconds | INTEGER | False | 0 | None |
| total_size_bytes | INTEGER | False | 0 | None |
| share_url | VARCHAR(1024) | False | 0 | None |
| password | VARCHAR(64) | False | 0 | None |
| has_transcript | INTEGER | True | 0 | '0' |
| in_trash | INTEGER | True | 0 | '0' |
| trashed_at | DATETIME | False | 0 | None |
| expires_at | DATETIME | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| deleted_at | DATETIME | False | 0 | None |
| transcript_overrides | TEXT | False | 0 | None |
| name | VARCHAR(255) | True | 0 | 'Recording 1' |

### `summaries` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| meeting_id | INTEGER | False | 0 | None |
| host_id | INTEGER | True | 0 | None |
| topic | VARCHAR(255) | True | 0 | None |
| meeting_uuid | VARCHAR(64) | False | 0 | None |
| template | VARCHAR(64) | True | 0 | 'general_template' |
| summary_text | TEXT | False | 0 | None |
| next_steps | TEXT | False | 0 | None |
| summary_language | VARCHAR(16) | True | 0 | 'en' |
| duration_seconds | INTEGER | False | 0 | None |
| started_at | DATETIME | False | 0 | None |
| in_trash | INTEGER | True | 0 | '0' |
| trashed_at | DATETIME | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| deleted_at | DATETIME | False | 0 | None |

### `summary_sections` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| summary_id | INTEGER | True | 0 | None |
| section_type | VARCHAR(32) | True | 0 | None |
| title | VARCHAR(255) | False | 0 | None |
| body | TEXT | False | 0 | None |
| order_index | INTEGER | True | 0 | '0' |

### `summary_shares` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| summary_id | INTEGER | True | 0 | None |
| shared_with_email | VARCHAR(255) | False | 0 | None |
| shared_with_user_id | INTEGER | False | 0 | None |
| permission | VARCHAR(16) | True | 0 | 'view' |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `survey_choices` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| choice_id | VARCHAR(64) | True | 0 | None |
| question_id | INTEGER | True | 0 | None |
| display_order | INTEGER | True | 0 | '1' |
| value | TEXT | True | 0 | '' |
| label | VARCHAR(255) | True | 0 | '' |
| weight | FLOAT | True | 0 | '0' |

### `survey_meeting_links` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| survey_id | INTEGER | True | 0 | None |
| meeting_id | VARCHAR(32) | True | 0 | None |
| launched_at | DATETIME | False | 0 | None |
| show_in_browser | INTEGER | True | 0 | 1 |
| ended_at | DATETIME | False | 0 | None |

### `survey_questions` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| question_id | VARCHAR(64) | True | 0 | None |
| survey_id | INTEGER | True | 0 | None |
| display_order | INTEGER | True | 0 | '1' |
| name | TEXT | True | 0 | '' |
| type | INTEGER | True | 0 | '0' |
| required | INTEGER | True | 0 | '0' |
| show_as_dropdown | INTEGER | True | 0 | '0' |
| add_weight_to_choices | INTEGER | True | 0 | '0' |
| support_bo | INTEGER | True | 0 | '0' |
| question_sub_name | VARCHAR(255) | True | 0 | '' |
| question_tips | VARCHAR(255) | True | 0 | '' |
| min_check | INTEGER | True | 0 | '0' |
| max_check | INTEGER | True | 0 | '0' |
| min_character | INTEGER | True | 0 | '0' |
| max_character | INTEGER | True | 0 | '0' |
| case_sensitive | INTEGER | True | 0 | '0' |
| correct_answer_ids | TEXT | True | 0 | '[]' |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `survey_responses` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| survey_id | INTEGER | True | 0 | None |
| respondent_id | VARCHAR(64) | True | 0 | '' |
| submitted_at | DATETIME | True | 0 | None |

### `survey_skip_logic` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| question_id | INTEGER | True | 0 | None |
| choice_id | INTEGER | True | 0 | None |
| target_question_id | INTEGER | False | 0 | None |

### `surveys` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| survey_id | VARCHAR(64) | True | 0 | None |
| host_id | INTEGER | True | 0 | None |
| name | VARCHAR(255) | True | 0 | None |
| internal_name | VARCHAR(255) | True | 0 | '' |
| description | TEXT | True | 0 | '' |
| type | INTEGER | True | 0 | None |
| status | INTEGER | True | 0 | '0' |
| anonymous | INTEGER | True | 0 | '0' |
| numbered_questions | INTEGER | True | 0 | '1' |
| show_question_type | INTEGER | True | 0 | '0' |
| feedback_after_submission | TEXT | True | 0 | '' |
| published | INTEGER | True | 0 | '1' |
| starred | INTEGER | True | 0 | '0' |
| background_color | VARCHAR(32) | True | 0 | '' |
| header_image_url | VARCHAR(1024) | True | 0 | '' |
| main_language | VARCHAR(16) | True | 0 | 'en-US' |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| deleted_at | DATETIME | False | 0 | None |

### `tasks` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| owner_id | INTEGER | True | 0 | None |
| meeting_id | INTEGER | False | 0 | None |
| summary_id | INTEGER | False | 0 | None |
| title | VARCHAR(255) | True | 0 | None |
| description | TEXT | False | 0 | None |
| due_date | DATE | False | 0 | None |
| status | VARCHAR(16) | True | 0 | 'open' |
| assignee_id | INTEGER | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `transcript_shares` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| transcript_id | INTEGER | True | 0 | None |
| shared_with_email | VARCHAR(255) | False | 0 | None |
| shared_with_user_id | INTEGER | False | 0 | None |
| permission | VARCHAR(16) | True | 0 | 'view' |
| expires_at | DATETIME | False | 0 | None |
| created_at | DATETIME | True | 0 | None |

### `transcripts` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| uuid | VARCHAR(64) | True | 0 | None |
| meeting_id | INTEGER | False | 0 | None |
| host_id | INTEGER | True | 0 | None |
| topic | VARCHAR(255) | True | 0 | None |
| start_time | DATETIME | False | 0 | None |
| duration_seconds | INTEGER | False | 0 | None |
| file_size_bytes | INTEGER | False | 0 | None |
| download_url | VARCHAR(1024) | False | 0 | None |
| language | VARCHAR(16) | True | 0 | 'en' |
| generated_at | DATETIME | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |
| deleted_at | DATETIME | False | 0 | None |
| in_trash | INTEGER | True | 0 | '0' |
| trashed_at | DATETIME | False | 0 | None |

### `user_licenses` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | True | 0 | None |
| product | VARCHAR(64) | True | 0 | None |
| status | VARCHAR(32) | True | 0 | None |
| capacity | VARCHAR(255) | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `user_linked_accounts` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | True | 0 | None |
| provider | VARCHAR(32) | True | 0 | None |
| external_id | VARCHAR(255) | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `user_sessions` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | True | 0 | None |
| device_name | VARCHAR(128) | False | 0 | None |
| device_version | VARCHAR(64) | False | 0 | None |
| os | VARCHAR(64) | False | 0 | None |
| last_login_location | VARCHAR(255) | False | 0 | None |
| last_login_at | DATETIME | False | 0 | None |
| is_current | INTEGER | True | 0 | '0' |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `user_settings` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | True | 0 | None |
| schedule_meeting_json | TEXT | False | 0 | None |
| in_meeting_basic_json | TEXT | False | 0 | None |
| in_meeting_advanced_json | TEXT | False | 0 | None |
| email_notification_json | TEXT | False | 0 | None |
| other_meeting_json | TEXT | False | 0 | None |
| recording_json | TEXT | False | 0 | None |
| ai_companion_json | TEXT | False | 0 | None |
| whiteboard_json | TEXT | False | 0 | None |
| notes_json | TEXT | False | 0 | None |
| clips_json | TEXT | False | 0 | None |
| audio_conferencing_json | TEXT | False | 0 | None |
| mail_calendar_json | TEXT | False | 0 | None |
| general_json | TEXT | False | 0 | None |
| zoom_apps_json | TEXT | False | 0 | None |
| ai_docs_json | TEXT | False | 0 | None |
| tasks_json | TEXT | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `users` (207 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| email | VARCHAR(255) | True | 0 | None |
| display_name | VARCHAR(255) | True | 0 | None |
| first_name | VARCHAR(255) | False | 0 | None |
| last_name | VARCHAR(255) | False | 0 | None |
| avatar_url | VARCHAR(1024) | False | 0 | None |
| avatar_initials_color | VARCHAR(16) | False | 0 | None |
| phone | VARCHAR(64) | False | 0 | None |
| phone_country_code | VARCHAR(8) | False | 0 | None |
| department | VARCHAR(255) | False | 0 | None |
| job_title | VARCHAR(255) | False | 0 | None |
| location | VARCHAR(255) | False | 0 | None |
| language | VARCHAR(16) | True | 0 | 'en' |
| time_zone | VARCHAR(64) | True | 0 | 'Asia/Calcutta' |
| date_format | VARCHAR(32) | True | 0 | 'mm/dd/yyyy' |
| time_format | VARCHAR(8) | True | 0 | '12h' |
| plan_type | VARCHAR(64) | True | 0 | 'workplace_basic' |
| plan_label | VARCHAR(64) | False | 0 | None |
| pmi | VARCHAR(16) | True | 0 | None |
| pmi_passcode | VARCHAR(32) | False | 0 | None |
| pmi_use_for_instant | INTEGER | True | 0 | '0' |
| host_key | VARCHAR(16) | False | 0 | None |
| sign_in_email | VARCHAR(255) | False | 0 | None |
| is_account_owner | INTEGER | True | 0 | '0' |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| deleted_at | DATETIME | False | 0 | None |
| company | VARCHAR(255) | False | 0 | None |
| name_pronunciation | VARCHAR(255) | False | 0 | None |
| manager | VARCHAR(255) | False | 0 | None |
| zmail | VARCHAR(255) | False | 0 | None |
| phone_label | VARCHAR(32) | False | 0 | None |

### `whiteboards` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| owner_id | INTEGER | True | 0 | None |
| name | VARCHAR(255) | True | 0 | None |
| is_in_meeting | INTEGER | True | 0 | '0' |
| meeting_id | INTEGER | False | 0 | None |
| storage_url | VARCHAR(1024) | False | 0 | None |
| last_edited_at | DATETIME | False | 0 | None |
| in_trash | INTEGER | True | 0 | '0' |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| deleted_at | DATETIME | False | 0 | None |

## word

Database bytes: 12038144; SHA-256: `d1bae1150b113c4d23e6380b70a1826c22c50c56158b3082e0f258409a92e978`.

### `alembic_version` (1 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| version_num | VARCHAR(32) | True | 1 | None |

### `block_content_store` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| content_hash | VARCHAR(64) | True | 1 | None |
| content | TEXT | False | 0 | None |
| content_type | VARCHAR(64) | False | 0 | None |
| first_seen_at | DATETIME | True | 0 | None |
| reference_count | INTEGER | True | 0 | None |

### `block_versions` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| block_id | INTEGER | True | 0 | None |
| block_index | INTEGER | False | 0 | None |
| block_type | VARCHAR(64) | False | 0 | None |
| content_hash | VARCHAR(64) | False | 0 | None |
| change_type | VARCHAR(32) | False | 0 | None |
| created_at | DATETIME | True | 0 | None |

### `blocks` (155 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| document_id | INTEGER | True | 0 | None |
| block_type | VARCHAR(64) | False | 0 | None |
| block_index | INTEGER | False | 0 | None |
| page_number | INTEGER | False | 0 | None |
| content | TEXT | False | 0 | None |
| content_hash | VARCHAR(64) | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |
| is_deleted | BOOLEAN | True | 0 | None |

### `bookmarks` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| document_id | INTEGER | True | 0 | None |
| name | VARCHAR(255) | False | 0 | None |
| target_data | TEXT | False | 0 | None |
| created_at | DATETIME | True | 0 | None |

### `comment_mentions` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| comment_id | INTEGER | True | 0 | None |
| entity_type | VARCHAR(32) | False | 0 | None |
| entity_id | INTEGER | False | 0 | None |
| meta | TEXT | False | 0 | None |

### `comments` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| document_id | INTEGER | True | 0 | None |
| user_id | INTEGER | True | 0 | None |
| content | TEXT | False | 0 | None |
| position_data | TEXT | False | 0 | None |
| is_resolved | BOOLEAN | True | 0 | None |
| parent_comment_id | INTEGER | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |
| document_version_id | INTEGER | False | 0 | None |
| block_id | INTEGER | False | 0 | None |

### `dbchangelog` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| table_name | TEXT | True | 0 | None |
| operation | TEXT | True | 0 | None |
| old_data | TEXT | False | 0 | None |
| new_data | TEXT | False | 0 | None |
| changed_at | TEXT | False | 0 | CURRENT_TIMESTAMP |
| change_id | TEXT | False | 0 | None |
| author | TEXT | False | 0 | None |
| filename | TEXT | False | 0 | None |
| date_executed | TEXT | False | 0 | None |
| order_executed | INTEGER | False | 0 | None |
| description | TEXT | False | 0 | None |
| tag | TEXT | False | 0 | None |
| checksum | TEXT | False | 0 | None |
| deployment_id | TEXT | False | 0 | None |
| rollback_sql | TEXT | False | 0 | None |
| liquibase_version | TEXT | False | 0 | None |
| contexts | TEXT | False | 0 | None |
| labels | TEXT | False | 0 | None |
| created_at | TEXT | False | 0 | None |
| updated_at | TEXT | False | 0 | None |
| rowid | TEXT | False | 0 | None |

### `document_links` (5 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| document_id | INTEGER | True | 0 | None |
| link_token | VARCHAR(64) | True | 0 | None |
| permission | VARCHAR(32) | False | 0 | None |
| is_active | BOOLEAN | True | 0 | None |
| expires_at | DATETIME | False | 0 | None |
| created_by | INTEGER | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| access_count | INTEGER | True | 0 | None |

### `document_shares` (118 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| document_id | INTEGER | True | 0 | None |
| shared_with_user_id | INTEGER | True | 0 | None |
| permission | VARCHAR(32) | False | 0 | None |
| shared_by | INTEGER | False | 0 | None |
| shared_at | DATETIME | True | 0 | None |

### `document_versions` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| document_id | INTEGER | True | 0 | None |
| version_number | INTEGER | False | 0 | None |
| created_by | INTEGER | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| description | TEXT | False | 0 | None |
| is_auto_save | BOOLEAN | False | 0 | None |
| metadata_snapshot | TEXT | False | 0 | None |

### `documents` (155 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| title | VARCHAR(512) | False | 0 | None |
| owner_id | INTEGER | True | 0 | None |
| folder_id | INTEGER | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |
| last_accessed_at | DATETIME | False | 0 | None |
| is_deleted | BOOLEAN | True | 0 | None |
| deleted_at | DATETIME | False | 0 | None |
| deleted_by | INTEGER | False | 0 | None |
| metadata | TEXT | False | 0 | None |

### `dummy_rl_env_mock_table` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| snapshot_id | VARCHAR(64) | True | 0 | None |
| payload | TEXT | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `folders` (9 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| name | VARCHAR(255) | True | 0 | None |
| owner_id | INTEGER | True | 0 | None |
| parent_folder_id | INTEGER | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |
| is_deleted | BOOLEAN | True | 0 | None |
| deleted_at | DATETIME | False | 0 | None |

### `user_document_preferences` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| user_id | INTEGER | True | 1 | None |
| document_id | INTEGER | True | 2 | None |
| preferences | TEXT | False | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `users` (22 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| email | VARCHAR(255) | True | 0 | None |
| name | VARCHAR(255) | False | 0 | None |
| password_hash | VARCHAR(255) | False | 0 | None |
| avatar_url | VARCHAR(512) | False | 0 | None |
| is_deleted | BOOLEAN | True | 0 | None |
| deleted_at | DATETIME | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |
| is_admin | BOOLEAN | True | 0 | 0 |

## acrobat

Database bytes: 1519616; SHA-256: `457e502c85821439eaffe30ae0e96255401cbd4d1600c35c1558917e8e1582a8`.

### `agreement_activity` (92 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| agreement_id | VARCHAR(36) | True | 0 | None |
| type | VARCHAR(32) | True | 0 | None |
| actor_name | VARCHAR(255) | True | 0 | None |
| actor_email | VARCHAR(255) | True | 0 | None |
| target_email | VARCHAR(255) | True | 0 | None |
| message | TEXT | True | 0 | None |
| created_at | DATETIME | True | 0 | None |

### `agreement_field_submissions` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| field_id | INTEGER | True | 0 | None |
| recipient_id | INTEGER | True | 0 | None |
| value | TEXT | True | 0 | '' |
| submitted_at | DATETIME | True | 0 | None |

### `agreement_fields` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| agreement_id | VARCHAR(36) | True | 0 | None |
| recipient_id | INTEGER | False | 0 | None |
| type | VARCHAR(64) | True | 0 | None |
| label | VARCHAR(255) | True | 0 | None |
| page_index | INTEGER | True | 0 | None |
| x | FLOAT | True | 0 | None |
| y | FLOAT | True | 0 | None |
| w | FLOAT | True | 0 | None |
| h | FLOAT | True | 0 | None |
| required | BOOLEAN | True | 0 | 0 |
| created_at | DATETIME | True | 0 | None |
| value | TEXT | False | 0 | None |

### `agreement_recipients` (23 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| agreement_id | VARCHAR(36) | True | 0 | None |
| email | VARCHAR(255) | True | 0 | None |
| name | VARCHAR(255) | True | 0 | None |
| status | VARCHAR(32) | True | 0 | None |
| position | INTEGER | True | 0 | None |
| signed_at | DATETIME | False | 0 | None |
| bounced_at | DATETIME | False | 0 | None |
| signature_value | TEXT | False | 0 | None |
| role | VARCHAR(16) | True | 0 | 'signer' |

### `agreement_template_fields` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| template_id | VARCHAR(36) | True | 0 | None |
| recipient_index | INTEGER | False | 0 | None |
| type | VARCHAR(64) | True | 0 | None |
| label | VARCHAR(255) | True | 0 | '' |
| page_index | INTEGER | True | 0 | '1' |
| x | FLOAT | True | 0 | None |
| y | FLOAT | True | 0 | None |
| w | FLOAT | True | 0 | None |
| h | FLOAT | True | 0 | None |
| required | BOOLEAN | True | 0 | 0 |
| created_at | DATETIME | True | 0 | None |

### `agreement_templates` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(36) | True | 1 | None |
| user_id | VARCHAR(64) | True | 0 | None |
| name | VARCHAR(512) | True | 0 | None |
| subject | TEXT | True | 0 | '' |
| message | TEXT | True | 0 | '' |
| reminder_frequency | VARCHAR(64) | True | 0 | 'None' |
| file_id | VARCHAR(36) | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `agreements` (23 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(36) | True | 1 | None |
| name | VARCHAR(512) | True | 0 | None |
| file_id | VARCHAR(36) | False | 0 | None |
| sender_id | VARCHAR(64) | True | 0 | None |
| sender_name | VARCHAR(255) | True | 0 | None |
| sender_email | VARCHAR(255) | True | 0 | None |
| message | TEXT | True | 0 | None |
| status | VARCHAR(32) | True | 0 | None |
| sent_at | DATETIME | True | 0 | None |
| cancelled_at | DATETIME | False | 0 | None |
| completed_at | DATETIME | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |
| subject | TEXT | True | 0 | '' |
| reminder_frequency | VARCHAR(64) | True | 0 | 'None' |

### `alembic_version` (1 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| version_num | VARCHAR(32) | True | 1 | None |

### `comments` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(36) | True | 1 | None |
| file_id | VARCHAR(36) | True | 0 | None |
| parent_id | VARCHAR(36) | False | 0 | None |
| author_id | VARCHAR(64) | True | 0 | None |
| text | TEXT | True | 0 | None |
| created_at | DATETIME | True | 0 | None |

### `curated_spaces` (3 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| title | VARCHAR(255) | True | 0 | None |
| description | VARCHAR(512) | True | 0 | None |
| cover_image | VARCHAR(512) | True | 0 | None |
| file_count | INTEGER | True | 0 | None |
| sort_order | INTEGER | True | 0 | None |

### `dbchangelog` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| change_id | VARCHAR(255) | True | 0 | None |
| author | VARCHAR(255) | True | 0 | None |
| filename | VARCHAR(500) | False | 0 | None |
| date_executed | DATETIME | True | 0 | None |
| order_executed | INTEGER | True | 0 | None |
| description | TEXT | True | 0 | None |
| tag | VARCHAR(100) | False | 0 | None |
| checksum | VARCHAR(64) | False | 0 | None |
| deployment_id | VARCHAR(100) | False | 0 | None |
| rollback_sql | TEXT | False | 0 | None |
| details | TEXT | False | 0 | None |
| contexts | VARCHAR(500) | False | 0 | None |
| labels | VARCHAR(500) | False | 0 | None |
| liquibase_version | VARCHAR(50) | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `fill_sign_placements` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| file_id | VARCHAR(36) | True | 1 | None |
| payload | TEXT | True | 0 | '[]' |
| version | INTEGER | True | 0 | '1' |
| updated_at | DATETIME | True | 0 | None |

### `folders` (56 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(36) | True | 1 | None |
| user_id | VARCHAR(64) | True | 0 | None |
| name | VARCHAR(255) | True | 0 | None |
| parent_id | VARCHAR(36) | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `pdf_annotations` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| file_id | VARCHAR(36) | True | 1 | None |
| payload | TEXT | True | 0 | '[]' |
| version | INTEGER | True | 0 | '1' |
| updated_at | DATETIME | True | 0 | None |

### `pdf_edits` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| file_id | VARCHAR(36) | True | 1 | None |
| payload | TEXT | True | 0 | '{}' |
| version | INTEGER | True | 0 | '1' |
| updated_at | DATETIME | True | 0 | None |

### `pdf_layout_cache` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| file_id | VARCHAR(36) | True | 1 | None |
| content_sha256 | VARCHAR(64) | True | 0 | None |
| payload | TEXT | True | 0 | '{}' |
| version | INTEGER | True | 0 | '1' |
| computed_at | DATETIME | True | 0 | None |

### `recent_items` (1418 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| user_id | VARCHAR(64) | True | 0 | None |
| name | VARCHAR(512) | True | 0 | None |
| kind | VARCHAR(32) | True | 0 | None |
| sharing | VARCHAR(64) | True | 0 | None |
| size_bytes | BIGINT | False | 0 | None |
| opened_at | DATETIME | True | 0 | None |
| starred | INTEGER | True | 0 | None |
| file_path | VARCHAR(1024) | False | 0 | None |

### `recipient_sign_tokens` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| recipient_id | INTEGER | True | 0 | None |
| token | VARCHAR(128) | True | 0 | None |
| expires_at | DATETIME | False | 0 | None |
| used_at | DATETIME | False | 0 | None |
| created_at | DATETIME | True | 0 | None |

### `shared_with_me_files` (541 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(36) | True | 1 | None |
| recipient_id | VARCHAR(64) | True | 0 | None |
| sender_id | VARCHAR(64) | True | 0 | None |
| file_id | VARCHAR(36) | True | 0 | None |
| sharing | VARCHAR(32) | True | 0 | None |
| opened | BOOLEAN | True | 0 | None |
| shared_at | DATETIME | True | 0 | None |

### `signatures` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(36) | True | 1 | None |
| user_id | VARCHAR(64) | True | 0 | None |
| kind | VARCHAR(16) | True | 0 | None |
| source | VARCHAR(16) | True | 0 | None |
| text | VARCHAR(255) | False | 0 | None |
| font_family | VARCHAR(64) | False | 0 | None |
| image_data | TEXT | False | 0 | None |
| created_at | DATETIME | True | 0 | None |

### `uploaded_files` (1959 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(36) | True | 1 | None |
| name | VARCHAR(512) | True | 0 | None |
| original_path | VARCHAR(1024) | True | 0 | None |
| content_type | VARCHAR(128) | True | 0 | None |
| size | BIGINT | True | 0 | None |
| storage_path | VARCHAR(1024) | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| folder_id | VARCHAR(36) | False | 0 | None |
| compressed | BOOLEAN | True | 0 | 0 |
| deleted_at | DATETIME | False | 0 | None |

### `users` (86 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | VARCHAR(64) | True | 1 | None |
| name | VARCHAR(255) | True | 0 | None |
| email | VARCHAR(255) | True | 0 | None |
| created_at | DATETIME | True | 0 | None |

## outlook

Database bytes: 8791482368; SHA-256: `e35c9ae2e627b670dfc421c7a0b38d251649d29f1fbd6427832fa7037a457b4c`.

### `alembic_version` (1 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| version_num | VARCHAR(32) | True | 1 | None |

### `attachments` (60552 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| message_id | INTEGER | True | 0 | None |
| filename | VARCHAR(255) | True | 0 | None |
| content_type | VARCHAR(100) | True | 0 | None |
| size_bytes | INTEGER | True | 0 | None |
| is_inline | BOOLEAN | True | 0 | None |
| content_id | VARCHAR(255) | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| file_data | TEXT | True | 0 | None |

### `blocked_senders` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| email | VARCHAR(255) | True | 0 | None |
| created_at | DATETIME | True | 0 | None |

### `categories` (6 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | False | 0 | None |
| name | VARCHAR(255) | True | 0 | None |
| color | VARCHAR(50) | True | 0 | None |
| is_system | BOOLEAN | True | 0 | None |
| is_favorite | BOOLEAN | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `dbchangelog` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| change_id | VARCHAR(255) | True | 0 | None |
| author | VARCHAR(255) | True | 0 | None |
| filename | VARCHAR(500) | False | 0 | None |
| date_executed | DATETIME | True | 0 | None |
| order_executed | INTEGER | True | 0 | None |
| description | TEXT | True | 0 | None |
| tag | VARCHAR(100) | False | 0 | None |
| checksum | VARCHAR(64) | False | 0 | None |
| deployment_id | VARCHAR(100) | False | 0 | None |
| rollback_sql | TEXT | False | 0 | None |
| details | TEXT | False | 0 | None |
| contexts | VARCHAR(500) | False | 0 | None |
| labels | VARCHAR(500) | False | 0 | None |
| liquibase_version | VARCHAR(50) | False | 0 | None |
| created_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |
| updated_at | DATETIME | True | 0 | CURRENT_TIMESTAMP |

### `dummy_rl_env_mock_table` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| snapshot_id | VARCHAR(64) | True | 0 | None |
| payload | TEXT | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `folders` (9 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | False | 0 | None |
| parent_id | INTEGER | False | 0 | None |
| name | VARCHAR(255) | True | 0 | None |
| slug | VARCHAR(255) | True | 0 | None |
| folder_type | VARCHAR(10) | True | 0 | None |
| color | VARCHAR(50) | False | 0 | None |
| icon | VARCHAR(50) | False | 0 | None |
| is_favorite | BOOLEAN | True | 0 | None |
| is_visible | BOOLEAN | True | 0 | None |
| unread_count | INTEGER | True | 0 | None |
| total_count | INTEGER | True | 0 | None |
| sort_order | INTEGER | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `ignored_conversations` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | True | 0 | None |
| thread_id | INTEGER | False | 0 | None |
| normalized_subject | VARCHAR(998) | True | 0 | None |
| conversation_index | VARCHAR(512) | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `mail_compose_settings` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | True | 0 | None |
| always_show_bcc | BOOLEAN | True | 0 | '0' |
| always_show_from | BOOLEAN | True | 0 | '0' |
| compose_format | VARCHAR(20) | True | 0 | 'HTML' |
| selected_font | VARCHAR(100) | True | 0 | 'Aptos' |
| selected_font_size | VARCHAR(10) | True | 0 | '12' |
| is_bold | BOOLEAN | True | 0 | '0' |
| is_italic | BOOLEAN | True | 0 | '0' |
| is_underline | BOOLEAN | True | 0 | '0' |
| font_color | VARCHAR(20) | True | 0 | '#000000' |
| paste_from_emails | VARCHAR(50) | True | 0 | 'Keep source formatting' |
| paste_from_other_apps | VARCHAR(50) | True | 0 | 'Merge formatting' |
| reply_option | VARCHAR(20) | True | 0 | 'ReplyAll' |
| preview_links_in_email | BOOLEAN | True | 0 | '1' |
| undo_send_seconds | INTEGER | True | 0 | '0' |
| use_commas_as_separators | BOOLEAN | True | 0 | '1' |
| show_joyful_animations | BOOLEAN | True | 0 | '1' |
| edge_autofill_enabled | BOOLEAN | True | 0 | '1' |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `mail_junk_settings` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | True | 0 | None |
| junk_handling | VARCHAR(20) | True | 0 | 'Standard' |
| block_attachments | BOOLEAN | True | 0 | '0' |
| trust_contacts | BOOLEAN | True | 0 | '0' |
| safe_senders | TEXT | True | 0 | '' |
| blocked_senders | TEXT | True | 0 | '' |
| safe_mailing_lists | TEXT | True | 0 | '' |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `mail_message_handling` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | True | 0 | None |
| empty_deleted_items | BOOLEAN | True | 0 | '0' |
| mark_as_read_option | VARCHAR(30) | True | 0 | 'OnSelectionChange' |
| mark_as_read_delay | INTEGER | True | 0 | '5' |
| keep_unread_in_filter | BOOLEAN | True | 0 | '1' |
| read_receipt_option | VARCHAR(30) | True | 0 | 'DoNotAutomaticallySend' |
| show_shopping_links | BOOLEAN | True | 0 | '1' |
| confirm_actions | BOOLEAN | True | 0 | '1' |
| translation_option | VARCHAR(20) | True | 0 | 'Suggest' |
| translate_to_language | VARCHAR(50) | True | 0 | 'English' |
| excluded_languages | TEXT | True | 0 | 'Croatian,English' |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `mail_rules` (3 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | True | 0 | None |
| name | VARCHAR(320) | True | 0 | None |
| enabled | BOOLEAN | True | 0 | None |
| stop_processing | BOOLEAN | True | 0 | None |
| conditions | TEXT | True | 0 | None |
| actions | TEXT | True | 0 | None |
| exceptions | TEXT | False | 0 | None |
| order | INTEGER | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `mail_settings` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | True | 0 | None |
| quick_action_move_to_folder | BOOLEAN | True | 0 | '0' |
| quick_action_mark_read_unread | BOOLEAN | True | 0 | '1' |
| quick_action_flag | BOOLEAN | True | 0 | '1' |
| quick_action_pin | BOOLEAN | True | 0 | '1' |
| quick_action_archive | BOOLEAN | True | 0 | '0' |
| quick_action_delete | BOOLEAN | True | 0 | '1' |
| swipe_right | VARCHAR(30) | True | 0 | 'markReadUnread' |
| swipe_left | VARCHAR(30) | True | 0 | 'delete' |
| show_suggested_replies | BOOLEAN | True | 0 | '1' |
| warn_missing_attachment | BOOLEAN | True | 0 | '1' |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `message_categories` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| message_id | INTEGER | True | 0 | None |
| category_id | INTEGER | True | 0 | None |
| created_at | DATETIME | True | 0 | None |

### `message_recipients` (95412 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| message_id | INTEGER | True | 0 | None |
| recipient_email | VARCHAR(255) | True | 0 | None |
| recipient_name | VARCHAR(255) | False | 0 | None |
| recipient_type | VARCHAR(10) | True | 0 | None |
| created_at | DATETIME | True | 0 | None |

### `messages` (16976 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| folder_id | INTEGER | True | 0 | None |
| thread_id | INTEGER | True | 0 | None |
| sender_id | INTEGER | True | 0 | None |
| subject | VARCHAR(998) | True | 0 | None |
| body_text | TEXT | False | 0 | None |
| body_html | TEXT | False | 0 | None |
| snippet | VARCHAR(255) | True | 0 | None |
| is_read | BOOLEAN | True | 0 | None |
| is_flagged | BOOLEAN | True | 0 | None |
| flag_type | VARCHAR(50) | False | 0 | None |
| flag_due_date | DATETIME | False | 0 | None |
| is_draft | BOOLEAN | True | 0 | None |
| has_attachments | BOOLEAN | True | 0 | None |
| importance | VARCHAR(10) | True | 0 | None |
| sensitivity | VARCHAR(20) | True | 0 | None |
| conversation_index | VARCHAR(512) | False | 0 | None |
| in_reply_to_id | INTEGER | False | 0 | None |
| sent_at | DATETIME | False | 0 | None |
| scheduled_at | DATETIME | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |
| is_pinned | BOOLEAN | True | 0 | '0' |
| pinned_at | DATETIME | False | 0 | None |
| message_type | VARCHAR(20) | True | 0 | 'new' |
| snoozed_until | DATETIME | False | 0 | None |
| original_folder_id | INTEGER | False | 0 | None |

### `recent_searches` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | True | 0 | None |
| query | VARCHAR(500) | True | 0 | None |
| searched_at | DATETIME | True | 0 | None |

### `signatures` (0 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | True | 0 | None |
| name | VARCHAR(320) | True | 0 | None |
| content_html | TEXT | True | 0 | None |
| is_default_new | BOOLEAN | True | 0 | None |
| is_default_reply | BOOLEAN | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `threads` (3659 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | True | 0 | None |
| subject | VARCHAR(998) | True | 0 | None |
| snippet | VARCHAR(255) | True | 0 | None |
| last_message_at | DATETIME | True | 0 | None |
| message_count | INTEGER | True | 0 | None |
| has_attachments | BOOLEAN | True | 0 | None |
| importance | VARCHAR(10) | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `user_settings` (1 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| user_id | INTEGER | True | 0 | None |
| language | VARCHAR(20) | True | 0 | None |
| date_format | VARCHAR(20) | True | 0 | None |
| time_format | VARCHAR(20) | True | 0 | None |
| search_scope | INTEGER | True | 0 | None |
| include_deleted_items | BOOLEAN | True | 0 | None |
| show_top_results | BOOLEAN | True | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |

### `users` (493 rows)

| Column | Type | Required | Primary key | Default |
| --- | --- | --- | --- | --- |
| id | INTEGER | True | 1 | None |
| email | VARCHAR(255) | True | 0 | None |
| name | VARCHAR(255) | True | 0 | None |
| profile_picture_url | VARCHAR(512) | False | 0 | None |
| created_at | DATETIME | True | 0 | None |
| updated_at | DATETIME | True | 0 | None |
| storage_used | INTEGER | True | 0 | None |
| storage_limit | INTEGER | True | 0 | None |
| last_activity_at | DATETIME | True | 0 | None |

## Source evidence index

Records: 7540338; SHA-256: `7e24c18920ab57507c3579551782295273ea9aba1cbc2577ce98c92bdc21d193`.

### `records`

```sql
CREATE TABLE records(id INTEGER PRIMARY KEY, app TEXT, tbl TEXT, row_id TEXT, ts TEXT, text TEXT, parent TEXT)
```

### `records_fts`

```sql
CREATE VIRTUAL TABLE records_fts USING fts5(text, content='records', content_rowid='id')
```

### `records_fts_data`

```sql
CREATE TABLE 'records_fts_data'(id INTEGER PRIMARY KEY, block BLOB)
```

### `records_fts_idx`

```sql
CREATE TABLE 'records_fts_idx'(segid, term, pgno, PRIMARY KEY(segid, term)) WITHOUT ROWID
```

### `records_fts_docsize`

```sql
CREATE TABLE 'records_fts_docsize'(id INTEGER PRIMARY KEY, sz BLOB)
```

### `records_fts_config`

```sql
CREATE TABLE 'records_fts_config'(k PRIMARY KEY, v) WITHOUT ROWID
```

### `meta`

```sql
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)
```

