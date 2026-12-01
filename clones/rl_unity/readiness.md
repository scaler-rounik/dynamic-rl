# Readiness: rl_unity

Checked 2026-12-01 19:37 against http://127.0.0.1:8109. Each process fired one real event, was read back through the clone's own GET endpoints, checked for invariants (foreign keys, known statuses, 2xx), and undone. Failing processes are disabled (readiness.json); `overrides.processes.<name>.enabled: true` re-enables one.

| process | result | evidence | reason and fix suggestion |
|---|---|---|---|
| `arrival:assets` | **fail** | SqlError: (sqlite3.IntegrityError) UNIQUE constraint failed: assets.project_id, assets.path
[SQL: INSERT INTO "assets" ("id", "project_id", "parent_id", "name", "path", "guid", "kind", "asset_type", "icon", "root", "size_bytes", "order_index", "depth", "is_expanded", "created_at", "modified_at", "ex | The write itself failed; see evidence. Fix the process in overrides or disable it. |
| `arrival:cloud_projects` | **fail** | SqlError: (sqlite3.IntegrityError) UNIQUE constraint failed: cloud_projects.guid
[SQL: INSERT INTO "cloud_projects" ("id", "guid", "name", "organization", "created_at") VALUES (9, '41dcc25a-1b31-5063-865c-d5e24ca89ec6', 'Tower Defence Jam', 'unity_F4153F3B379DBC9FC744', '2026-12-01 14:07:13.277211') | The write itself failed; see evidence. Fix the process in overrides or disable it. |
| `drift:animation_clips.frame_rate` | not checked (disabled) | confidence 0.55 below the 0.6 bar | enable in overrides to include it |
| `arrival:component_instances` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |
| `arrival:game_objects` | not checked (disabled) | confidence 0.50 below the 0.6 bar | enable in overrides to include it |

## Fingerprint drift since `wd init`

None: openapi.json and the table/column list match fingerprint.json.
