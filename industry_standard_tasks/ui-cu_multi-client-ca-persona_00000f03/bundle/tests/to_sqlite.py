#!/usr/bin/env python3
"""Turn a captured /api/state dump into SQLite, in the bundle, before the judge.

THE JUDGE ALREADY ASKS FOR THIS. Its prompt offers two formats and says of the
second: "Open it READ-ONLY with the stdlib sqlite3 ... Do NOT load the whole
file into memory - query it." That instruction is dead text today, because the
hub registers no /api/state.db and every capture falls through to JSON. The
judge is a codex agent writing its own code against whatever it is handed, so
handing it gigabytes of JSON leaves `json.load` available to it.

2026-10-02, de21a334 (tax-senior-persona): final_state.json 6.62 GB, the judge
died with `Codex exited with code -9` (SIGKILL) and harbor reported
RewardFileNotFoundError. b292e10a captured MORE - 7.82 GB - and scored 0.875.
So this is not a size threshold; it is whether the judge happened to read the
file whole. Converting removes the choice.

STREAMED, NEVER PARSED. A mirror of workspace.stream_to_sqlite, whose own
measurements are why it exists:

    senior_mobile        1.85 GiB json ->  6.6 GiB peak     3.4x
    frontend-engineer   10.16 GiB json -> >60 GiB, OOM     >5.9x

It is a COPY because a bundle cannot import the taskgen package. The two are
held together by tests/test_to_sqlite_template.py, which runs both over the
same fixtures and compares the resulting databases. Change one, change both.

The .json is deleted ONLY after a database is written, and the exit code is
always 0: a judge left with the original JSON is worse off than one with a
database, and far better off than one with neither.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

_COLUMN_SAMPLE = 200


def _cell(value):
    """Scalars as themselves; anything else as JSON text, so a row round-trips."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return json.dumps(value, default=str)


def stream_to_sqlite(src: Path, dest: Path, *, app: str):
    """Returns the app slugs written, or None if the shape was not recognised."""
    import ijson
    from ijson.common import ObjectBuilder

    dest.unlink(missing_ok=True)
    con = sqlite3.connect(dest)
    apps: list[str] = []
    try:
        con.execute("PRAGMA journal_mode=OFF")
        con.execute("PRAGMA synchronous=OFF")
        current = None
        buffer: list[dict] = []
        cols = None
        builder = None
        depth = 0

        def flush(key, rows, columns):
            if not rows or not columns:
                return
            name = f"{key[0]}.{key[1]}"
            con.execute(f'CREATE TABLE IF NOT EXISTS "{name}" '
                        f'({", ".join(chr(34) + c + chr(34) for c in columns)})')
            con.executemany(
                f'INSERT INTO "{name}" VALUES ({", ".join("?" * len(columns))})',
                [[_cell(r.get(c)) for c in columns] for r in rows])

        with src.open("rb") as fh:
            for prefix, event, value in ijson.parse(fh):
                parts = prefix.split(".")
                # apps.<app>.state.<table>.item | state.<table>.item, plus the
                # BARE shapes apps.<app>.<table>.item and <table>.item - not
                # every app wraps its export in {"schema","state"}.
                if parts[0] == "apps" and len(parts) >= 5 and parts[2] == "state":
                    key, tail = (parts[1], parts[3]), parts[4:]
                elif (parts[0] == "apps" and len(parts) >= 4
                        and parts[2] not in ("schema", "state", "error")):
                    key, tail = (parts[1], parts[2]), parts[3:]
                elif parts[0] == "state" and len(parts) >= 3:
                    key, tail = (app, parts[1]), parts[2:]
                elif parts[0] not in ("apps", "schema", "state") and len(parts) >= 2:
                    key, tail = (app, parts[0]), parts[1:]
                else:
                    continue
                if tail[0] != "item":
                    continue

                if key != current:
                    if current is not None:
                        flush(current, buffer,
                              cols if cols is not None
                              else sorted({k for r in buffer for k in r}))
                    current, buffer, cols = key, [], None
                    if key[0] not in apps:
                        apps.append(key[0])

                if len(tail) == 1:
                    if event == "start_map":
                        builder, depth = ObjectBuilder(), 1
                        builder.event(event, value)
                        continue
                    if event == "end_map":
                        depth -= 1
                        if builder is not None:
                            builder.event(event, value)
                            row = builder.value
                            builder = None
                            if isinstance(row, dict):
                                if cols is None:
                                    buffer.append(row)
                                    if len(buffer) >= _COLUMN_SAMPLE:
                                        cols = sorted({k for r in buffer for k in r})
                                        flush(key, buffer, cols)
                                        buffer = []
                                else:
                                    flush(key, [row], cols)
                        continue
                if builder is not None:
                    if event in ("start_map", "start_array"):
                        depth += 1
                    elif event in ("end_map", "end_array"):
                        depth -= 1
                    builder.event(event, value)

        if current is not None:
            if cols is None:
                cols = sorted({k for r in buffer for k in r})
            flush(current, buffer, cols)
        con.commit()
    except Exception as exc:                      # noqa: BLE001
        print(f"[to_sqlite] streaming {src.name} failed: {exc}", file=sys.stderr)
        con.close()
        dest.unlink(missing_ok=True)
        return None
    con.close()
    return tuple(apps) or None


def main(argv: list[str]) -> int:
    # --expect carries the bundle's own `apps` list — the only trustworthy
    # roster. Reading it out of the document would mean a second full pass over
    # gigabytes, and a regex over the head mistakes nested keys ("state") for
    # app slugs.
    expect: set[str] = set()
    args = []
    for raw in argv:
        if raw.startswith("--expect="):
            expect = {s for s in raw.split("=", 1)[1].split(",") if s}
        else:
            args.append(raw)
    rc = 0
    for raw in args:
        src = Path(raw)
        if not src.exists() or src.stat().st_size == 0:
            continue
        dest = src.with_suffix(".db")
        app = src.parent.name or "app"
        try:
            written = stream_to_sqlite(src, dest, app=app)
        except Exception as exc:                  # noqa: BLE001
            print(f"[to_sqlite] {src.name}: {exc}", file=sys.stderr)
            written = None
        # A PARTIAL database is the one outcome worse than no conversion: the
        # judge prefers .db (verification.evidence.find_final_state) and would
        # grade against a state missing an app, scoring wrongly instead of
        # failing loudly. The bare-`<table>.item` shape did exactly this to jira
        # on 45 of 45 tasks before the original was fixed for it. Keep the JSON.
        if written and expect:
            missing = sorted(expect - set(written))
            if missing:
                print(f"[to_sqlite] {src.name}: INCOMPLETE — {', '.join(missing)} "
                      f"did not stream; keeping the JSON rather than grading "
                      f"against a partial state", file=sys.stderr)
                dest.unlink(missing_ok=True)
                written = None
        if written:
            gb_json, gb_db = src.stat().st_size / 1e9, dest.stat().st_size / 1e9
            src.unlink()          # only now: the judge must never see both
            print(f"[to_sqlite] {src.name} {gb_json:.2f} GB -> {dest.name} "
                  f"{gb_db:.2f} GB, apps: {', '.join(written)}")
        else:
            print(f"[to_sqlite] {src.name}: left as JSON (shape not recognised)",
                  file=sys.stderr)
    return rc


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
