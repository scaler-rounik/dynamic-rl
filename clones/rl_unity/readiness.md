# Readiness: rl_unity

Checked 2026-12-01 20:25 against http://127.0.0.1:8109. Each process fired one real event, was read back through the clone's own GET endpoints, checked for invariants (foreign keys, known statuses, 2xx), and undone. Failing processes are disabled (readiness.json); `overrides.processes.<name>.enabled: true` re-enables one.

| process | result | evidence | reason and fix suggestion |
|---|---|---|---|
| `arrival:assets` | pass | 1 rows; GET /api/workspace/assets/12130 shows it: .child_count: '2' -> '3' (+1 more) | - |
| `arrival:cloud_projects` | **fail** | 1 rows written; none of 27 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `drift:animation_clips.frame_rate` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `arrival:component_instances` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:game_objects` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |

## Fingerprint drift since `wd init`

None: openapi.json and the table/column list match fingerprint.json.
