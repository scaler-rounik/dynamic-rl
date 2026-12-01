# Readiness: rl_zocdoc

Checked 2026-12-01 20:07 against http://localhost:3101. Each process fired one real event, was read back through the clone's own GET endpoints, checked for invariants (foreign keys, known statuses, 2xx), and undone. Failing processes are disabled (readiness.json); `overrides.processes.<name>.enabled: true` re-enables one.

| process | result | evidence | reason and fix suggestion |
|---|---|---|---|
| `take:appointment_slots.is_booked` | pass | 1 rows; GET /api/directory/providers/melissa-jennings-md-162903 shows it: .availability[0].slot_count: '5' -> '4' (+3 more) | - |
| `cancel:appointments.status` | pass | target set up by the agent via POST /api/booking/reviewandbook/{public_id}/confirm; 2 rows; GET /api/patient/appointments shows it: [1].status: 'upcoming' -> 'canceled' (+3 more) | - |
| `advance:appointments.status` | pass | target set up by the agent via POST /api/booking/reviewandbook/{public_id}/confirm; fired at its due time 2026-08-09T09:30:01+00:00; 1 rows; GET /api/patient/appointments shows it: /: 2 items -> 1 items (+2 more) | - |
| `arrival:provider_reviews` | pass | 2 rows; GET /api/directory/providers/jennifer-melendez-md-616584 shows it: .review_count: '49' -> '50' (+1 more) | - |
| `cascade:notifications<-cancel:appointments.status` | pass | fired with cancel:appointments.status: target set up by the agent via POST /api/booking/reviewandbook/{public_id}/confirm; 2 rows; GET /api/patient/appointments shows it: [1].status: 'upcoming' -> 'canceled' (+3 more) | - |
| `drift:providers.rating` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:providers.star_percent` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:providers.wait_time_rating` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |
| `drift:providers.bedside_manner_rating` | not checked (disabled) | confidence 0.40 below the 0.6 bar | enable in overrides to include it |

## Fingerprint drift since `wd init`

None: openapi.json and the table/column list match fingerprint.json.
