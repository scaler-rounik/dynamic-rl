# Readiness: rl_rentcafe

Checked 2026-12-01 19:36 against http://127.0.0.1:8107. Each process fired one real event, was read back through the clone's own GET endpoints, checked for invariants (foreign keys, known statuses, 2xx), and undone. Failing processes are disabled (readiness.json); `overrides.processes.<name>.enabled: true` re-enables one.

| process | result | evidence | reason and fix suggestion |
|---|---|---|---|
| `drift:rental_properties.rating` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:resident_recurring_charges.amount_cents` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:storage_facilities.rating` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:storage_markets.average_price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:storage_markets.below_average_pct` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:storage_reviews.rating` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:storage_units.price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `arrival:resident_ledger_entries` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |

## Fingerprint drift since `wd init`

None: openapi.json and the table/column list match fingerprint.json.
