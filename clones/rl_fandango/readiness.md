# Readiness: rl_fandango

Checked 2026-12-01 20:27 against http://127.0.0.1:8106. Each process fired one real event, was read back through the clone's own GET endpoints, checked for invariants (foreign keys, known statuses, 2xx), and undone. Failing processes are disabled (readiness.json); `overrides.processes.<name>.enabled: true` re-enables one.

| process | result | evidence | reason and fix suggestion |
|---|---|---|---|
| `expire:offers.ends_at` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:promo_codes.expires_at` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:seat_reservations.expires_at` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `arrival:articles` | pass | 1 rows; GET /api/news shows it: .articles[0].category: 'Trailers' -> 'Lists' | - |
| `arrival:critic_reviews` | **fail** | 1 rows written; none of 37 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:fan_alerts` | **fail** | 1 rows written; none of 37 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:favorite_movies` | **fail** | 1 rows written; none of 37 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:favorite_theaters` | **fail** | 1 rows written; none of 38 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:movie_ratings` | **fail** | 1 rows written; none of 37 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:movies` | pass | 1 rows; GET /api/movies shows it: .total: '234' -> '235' | - |
| `arrival:payment_methods` | **fail** | 1 rows written; none of 31 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:rewards_cards` | **fail** | 1 rows written; none of 31 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:seat_reservations` | **fail** | 1 rows written; none of 35 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:videos` | pass | 1 rows; GET /api/movies/california-schemin-2026-245477 shows it: .videos: 1 items -> 2 items (+1 more) | - |
| `cancel:orders.status` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `drift:concession_items.base_price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:order_tickets.unit_price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:order_tickets.unit_fee` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:orders.total` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:promo_codes.amount_off` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:seat_layouts.total_seats` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:showtimes.adult_price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:showtimes.senior_price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:showtimes.child_price` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `drift:showtimes.convenience_fee` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |

## Fingerprint drift since `wd init`

None: openapi.json and the table/column list match fingerprint.json.
