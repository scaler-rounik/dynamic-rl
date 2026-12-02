# Readiness: rl_signal@tasks

Checked 2026-12-02 22:18 against http://127.0.0.1:8121. Each process fired one real event, was read back through the clone's own GET endpoints, checked for invariants (foreign keys, known statuses, 2xx), and undone. Failing processes are disabled (readiness.json); `overrides.processes.<name>.enabled: true` re-enables one.

| process | result | evidence | reason and fix suggestion |
|---|---|---|---|
| `expire:conversations.mute_expires_at` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:conversations.expiration_seconds` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:messages.expires_at` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `arrival:conversations` | pass | 1 rows; GET /api/conversations shows it: /: 16 items -> 17 items (+1 more) | - |
| `arrival:messages` | pass | 2 rows; GET /api/conversations shows it: [4].avatar_url: '/seed/avatars/12.jpg' -> 'None' (+4 more) | - |
| `arrival:stories` | pass | 1 rows; GET /api/stories shows it: [3].author_color: 'A140' -> 'A130' | - |

## Fingerprint drift since `wd init`

None: openapi.json and the table/column list match fingerprint.json.
