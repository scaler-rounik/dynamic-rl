# Readiness: rl_booking_com

Checked 2026-12-01 20:27 against http://127.0.0.1:8104. Each process fired one real event, was read back through the clone's own GET endpoints, checked for invariants (foreign keys, known statuses, 2xx), and undone. Failing processes are disabled (readiness.json); `overrides.processes.<name>.enabled: true` re-enables one.

| process | result | evidence | reason and fix suggestion |
|---|---|---|---|
| `expire:recent_flight_search.end_date` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:travel_document.expiration_date` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `arrival:admin_property_review` | **fail** | 1 rows written; none of 32 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:flight_offers` | **fail** | 1 rows written; none of 32 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:property_questions` | pass | 1 rows; GET /api/hotel/cz/prague-stay-10/questions shows it: .other: 4 items -> 5 items | - |
| `cancel:reservation.status` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `drift:currencies.inr_rate` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:properties.star_rating` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:properties.review_score` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:properties.price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:rate_plans.rate_6m` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:rate_plans.rate_12m` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:rooms.price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `arrival:coupons` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |

## Fingerprint drift since `wd init`

None: openapi.json and the table/column list match fingerprint.json.
