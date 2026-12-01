# Readiness: rl_slack

Checked 2026-12-01 20:10 against http://localhost:3102. Each process fired one real event, was read back through the clone's own GET endpoints, checked for invariants (foreign keys, known statuses, 2xx), and undone. Failing processes are disabled (readiness.json); `overrides.processes.<name>.enabled: true` re-enables one.

| process | result | evidence | reason and fix suggestion |
|---|---|---|---|
| `advance:members.presenceStatus` | pass | 1 rows; GET /api/members/539806b3-a2bd-4d72-8501-b5791074e020 shows it: .presenceStatus: 'ACTIVE' -> 'AWAY' | - |
| `advance:saved_items.status` | **fail** | 1 rows written; none of 56 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `expire:accounts.expires_at` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:channel_notification_preferences.mutedUntil` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:members.dndNextExpiration` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:members.dndSnoozeExpiration` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:members.statusExpiration` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:sessions.expires` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `expire:verification_tokens.expires` | no target now | the clone's own clock already covers this time | No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once rows exist, or widen its target in overrides. |
| `arrival:activity_notifications` | **fail** | 1 rows written; none of 58 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:channels` | **fail** | 1 rows written; none of 55 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:conversations` | **fail** | 1 rows written; none of 53 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:files` | **fail** | 3 rows written; none of 56 GET endpoints read differs | No API read returns this change: the value is likely computed in code or never read back. Template request: read it from the stored column, or expose an endpoint that does. |
| `arrival:messages` | pass | 3 rows; GET /api/messages shows it: .messages[0].body: '{"ops": [{"insert": "Quick question for ' -> '{"ops": [{"insert": "Great work "}, {"in' | - |
| `arrival:reactions` | pass | 2 rows; GET /api/messages shows it: .messages[41].reactions[1].count: '1' -> '2' (+1 more) | - |
| `cancel:saved_items.status` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:mentions` | not checked (disabled) | confidence 0.70 below the 0.6 bar | enable in overrides to include it |

## On screen (`--ui`, through the proxy, no manual reload)

| process | page | result | change seen | screenshots |
|---|---|---|---|---|
| `advance:members.presenceStatus` | /workspace/e467eabf-d3ed-4751-948f-7a724914cc09/threads | **fail** | no visible change within 20 s | [advance_members.presenceStatus-before.png](../../runs/check-ui-rl_slack-20261201-200756/advance_members.presenceStatus-before.png), [advance_members.presenceStatus-after.png](../../runs/check-ui-rl_slack-20261201-200756/advance_members.presenceStatus-after.png) |
| `arrival:messages` | /workspace/e467eabf-d3ed-4751-948f-7a724914cc09/member/5b88a0c5-acb7-4078-bb3f-c3f2ccadb423 | pass | changed after 1.0s, reloaded by the live script once idle (refresh: reload) | [arrival_messages-before.png](../../runs/check-ui-rl_slack-20261201-200756/arrival_messages-before.png), [arrival_messages-after.png](../../runs/check-ui-rl_slack-20261201-200756/arrival_messages-after.png) |
| `arrival:reactions` | /workspace/e467eabf-d3ed-4751-948f-7a724914cc09/threads | **fail** | page changes on its own; cannot attribute a change | [arrival_reactions-before.png](../../runs/check-ui-rl_slack-20261201-200756/arrival_reactions-before.png), [arrival_reactions-after.png](../../runs/check-ui-rl_slack-20261201-200756/arrival_reactions-after.png) |

## Fingerprint drift since `wd init`

None: openapi.json and the table/column list match fingerprint.json.
