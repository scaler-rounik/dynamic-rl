"""A tiny local SQLite 'clone' with the template's change-log table and triggers, for fast tests.

The trigger body mirrors the clones' `backend/scripts/generate_dbchangelog_triggers.py` (full-row
json_object, rowid, 'System Trigger' author, MAX(order_executed)+1).
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

CHANGELOG_DDL = """
CREATE TABLE dbchangelog (
  id INTEGER NOT NULL PRIMARY KEY, change_id VARCHAR(255) NOT NULL, author VARCHAR(255) NOT NULL,
  filename VARCHAR(500), date_executed DATETIME NOT NULL, order_executed INTEGER NOT NULL,
  description TEXT NOT NULL, tag VARCHAR(100), checksum VARCHAR(64), deployment_id VARCHAR(100),
  rollback_sql TEXT, details TEXT, contexts VARCHAR(500), labels VARCHAR(500), liquibase_version VARCHAR(50),
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL);
"""

SCHEMA = """
CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT NOT NULL, created_at DATETIME NOT NULL);
CREATE TABLE providers (id INTEGER PRIMARY KEY, full_name TEXT NOT NULL);
CREATE TABLE slots (id INTEGER PRIMARY KEY, provider_id INTEGER NOT NULL REFERENCES providers(id),
  slot_date DATE NOT NULL, is_booked BOOLEAN NOT NULL);
CREATE TABLE appointments (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
  provider_id INTEGER NOT NULL REFERENCES providers(id), status VARCHAR(16) NOT NULL, price FLOAT,
  scheduled_at DATETIME NOT NULL);
CREATE TABLE notifications (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
  text TEXT NOT NULL, is_read BOOLEAN NOT NULL, created_at DATETIME NOT NULL);
CREATE TABLE messages (id VARCHAR(20) PRIMARY KEY, author_id INTEGER, body TEXT NOT NULL, created_at DATETIME);
"""

ROWS = """
INSERT INTO users VALUES (1, 'Agent Person', '2026-07-01 10:00:00'), (2, 'Other Person', '2026-07-02 10:00:00');
INSERT INTO providers VALUES (10, 'Dr. Ada Lane'), (11, 'Dr. Ben Ortiz');
INSERT INTO slots VALUES (100, 10, '2026-07-23', 0), (101, 10, '2026-07-23', 0), (102, 11, '2026-07-24', 1);
INSERT INTO appointments VALUES (1, 1, 10, 'upcoming', 120.0, '2026-07-25 09:00:00');
INSERT INTO notifications VALUES (1, 1, 'Welcome: it''s 9:30', 1, '2026-07-20 00:00:00');
INSERT INTO messages VALUES ('M1', 2, 'hello :wave: there, the standup moved to ten', '2026-07-22 08:00:00'),
  ('M2', 1, 'thanks, I will update the planning doc today', '2026-07-22 08:05:00'),
  ('M3', 2, 'the deploy finished without errors this morning', '2026-07-22 09:00:00'),
  ('M4', 2, 'can someone review the onboarding checklist please', '2026-07-22 10:00:00'),
  ('M5', 1, 'lunch at noon works for me, see you all there', '2026-07-22 11:00:00');
"""


def _json(prefix: str, cols: list[str]) -> str:
    return "json_object(" + ", ".join(f"'{c}', {prefix}.\"{c}\"" for c in cols) + ")"


def trigger_sql(table: str, cols: list[str], op: str) -> str:
    key = "id" if "id" in cols else cols[0]
    suffix = {"INSERT": "ai", "UPDATE": "au", "DELETE": "ad"}[op]
    ref = "old" if op == "DELETE" else "new"
    parts = [f"'operation', '{op}'", f"'table', '{table}'", f"'rowid', {ref}.rowid"]
    if op != "INSERT":
        parts.append(f"'old_values', {_json('old', cols)}")
    if op != "DELETE":
        parts.append(f"'new_values', {_json('new', cols)}")
    return f"""CREATE TRIGGER {table}_{suffix} AFTER {op} ON "{table}" FOR EACH ROW BEGIN
  INSERT INTO dbchangelog(change_id, author, date_executed, order_executed, description, tag, details,
    created_at, updated_at)
  VALUES ('{table}_{op.lower()}_' || {ref}."{key}" || '_' || strftime('%s%f', 'now'), 'System Trigger',
    datetime('now'), (SELECT COALESCE(MAX(order_executed), 0) + 1 FROM dbchangelog),
    '{op} on {table}', 'audit', json_object({', '.join(parts)}), datetime('now'), datetime('now'));
END;"""


def build(path: Path) -> Path:
    conn = sqlite3.connect(path)
    conn.executescript(CHANGELOG_DDL + SCHEMA + ROWS)
    for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name != 'dbchangelog'"):
        cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]
        for op in ("INSERT", "UPDATE", "DELETE"):
            conn.executescript(trigger_sql(table, cols, op))
    conn.commit()
    conn.close()
    return path


def snapshot(conn_path: Path, tables: list[str]) -> dict[str, list[tuple]]:
    conn = sqlite3.connect(conn_path)
    try:
        return {t: conn.execute(f'SELECT rowid, * FROM "{t}" ORDER BY rowid').fetchall() for t in tables}
    finally:
        conn.close()
