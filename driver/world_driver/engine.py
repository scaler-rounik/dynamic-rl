"""The World Driver engine: schedule, fire, record.

Two modes:
- live: always on (for humans and demos); the schedule is generated window by window, forever.
- episode: seeded, scheduled up front, recorded and replayable (for training).

Processes fire as seeded Poisson streams (one RNG stream per (seed, process)), thinned by the pack's 24-hour
activity curve. Each event is fired at its *scheduled* virtual time, so what gets written never depends on wall
time or tick jitter. A failing operation is logged; a process that keeps failing is paused; the run never crashes.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import random
import re
import time
import traceback
from collections import Counter
from pathlib import Path
from typing import Any, Callable

from .client import CloneClient
from .clock import UTC, VirtualClock, clone_now, parse_anchor
from .processes import (EXECUTORS, Context, NoOp, Outcome, Protected, cascade, pick_actor, target_ref)
from .registry import RUNS_DIR, ROOT, CloneEntry
from .undo import Writer, revert
from .world import World

LIVE_WINDOW_S = 3600.0


def parse_duration(text: str | None) -> float | None:
    if not text:
        return None
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([smhd]?)\s*", text)
    if not m:
        raise ValueError(f"bad duration {text!r} (use e.g. 90s, 10m, 2h)")
    return float(m.group(1)) * {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}[m.group(2)]


def rates(world: World) -> dict[str, float]:
    """Events per virtual hour for each scheduled process: an override `rate`, else the pack's rate for the kind
    shared between the enabled processes of that kind."""
    procs = [p for p in world.enabled() if p["kind"] not in ("cascade", "talk")]
    per_kind = Counter(p["kind"] for p in procs)
    pack_rates = world.pack.get("rates") or {}
    return {p["name"]: float(p["rate"]) if "rate" in p else float(pack_rates.get(p["kind"], 0)) / per_kind[p["kind"]]
            for p in procs}


def build_schedule(world: World, seed: int, start: dt.datetime, t0: float, t1: float,
                   window: int = 0) -> list[dict[str, Any]]:
    """Seeded Poisson stream per process between virtual seconds t0..t1, thinned by the activity curve."""
    curve = [float(x) for x in (world.pack.get("activity") or [0.5] * 24)]
    peak, mean = max(curve) or 1.0, (sum(curve) / len(curve)) or 1.0
    tz = int(world.pack.get("timezone_offset_hours", 0))
    events = []
    for name, rate in sorted(rates(world).items()):
        if rate <= 0:
            continue
        lam = rate * peak / mean / 3600.0
        rng = random.Random(f"{seed}:schedule:{name}:{window}")
        t, n = t0, 0
        while True:
            t += rng.expovariate(lam)
            if t >= t1:
                break
            hour = ((start + dt.timedelta(seconds=t)).hour + tz) % 24
            if rng.random() < curve[hour] / peak:
                events.append({"t": round(t, 3), "process": name, "id": f"{name}#w{window}.{n}"})
                n += 1
    return sorted(events, key=lambda e: (e["t"], e["process"]))


def change_digest(changes: list[Any]) -> dict[str, str]:
    """Per-table checksums of changes, ignoring the change log's wall-clock fields (id, change_id, dates)."""
    per: dict[str, list[Any]] = {}
    for c in changes:
        per.setdefault(c.table, []).append([c.op, c.rowid, c.old, c.new, c.author])
    return {t: hashlib.sha256(json.dumps(v, sort_keys=True, default=str).encode()).hexdigest()
            for t, v in sorted(per.items())}


class Engine:
    def __init__(self, entry: CloneEntry, world: World, client: CloneClient, *, mode: str = "live",
                 seed: int | None = None, speed: float = 1.0, duration: float | None = None,
                 start: dt.datetime | None = None, instant: bool = False, record: bool = True,
                 llm: Callable[..., str | None] | None = None, log: Callable[[str], None] = print):
        self.entry, self.world, self.c = entry, world, client
        self.mode = mode
        self.seed = seed if seed is not None else (42 if mode == "episode" else int(time.time()))
        self.speed = speed
        self.duration = duration if duration is not None else (600.0 if mode == "episode" else None)
        self.instant = instant
        self.log = log
        self.start = start or clone_now(world.clock, entry)
        self.clock = VirtualClock(self.start, speed, manual=instant)
        prot_path = entry.dir / "protected.json"
        protected = Protected(json.loads(prot_path.read_text()) if prot_path.exists() else None,
                              world.overrides.get("dynamic_tasks"))
        self.ctx = Context(client, world, self.seed, protected, lambda: clone_now(world.clock, entry), llm)
        self.followers: dict[str, list[dict[str, Any]]] = {}
        for p in world.enabled():
            if p["kind"] == "cascade" and p.get("follows"):
                self.followers.setdefault(p["follows"], []).append(p)
        self.failures: Counter[str] = Counter()
        self.paused: set[str] = set()
        self.pause_after = int((world.pack.get("failures") or {}).get("pause_after", 3))
        self.run_dir: Path | None = None
        self.start_marker = client.marker()
        if record:
            stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
            base = f"{entry.name}-{mode}-s{self.seed}-{stamp}"
            self.run_id, n = base, 1
            while (RUNS_DIR / self.run_id).exists():  # two runs in the same second get their own folders
                n += 1
                self.run_id = f"{base}-{n}"
            self.run_dir = RUNS_DIR / self.run_id
            self.run_dir.mkdir(parents=True)
            self._write_meta()

    # ── recording ──────────────────────────────────────────────────────────
    def _write_meta(self, **extra: Any) -> None:
        if not self.run_dir:
            return
        fp_path = self.entry.dir / "fingerprint.json"
        baselines = sorted((ROOT / ".baselines").glob("*.json"))
        meta = {
            "run_id": self.run_id, "clone": self.entry.name, "url": self.entry.url, "mode": self.mode,
            "seed": self.seed, "speed": self.speed, "instant": self.instant,
            "start": self.start.isoformat(), "duration_s": self.duration, "start_marker": self.start_marker,
            "clock": self.world.clock, "world_sha256": self.world.sha256,
            "fingerprint": json.loads(fp_path.read_text()) if fp_path.exists() else None,
            "baselines_sha256": hashlib.sha256(b"".join(p.read_bytes() for p in baselines)).hexdigest(),
            "processes": {n: r for n, r in rates(self.world).items()},
            "followers": {k: [p["name"] for p in v] for k, v in self.followers.items()},
            "started_wall": dt.datetime.now(UTC).isoformat(),
            **extra,
        }
        (self.run_dir / "meta.json").write_text(json.dumps(meta, indent=2, default=str) + "\n")

    def _append(self, name: str, record: dict[str, Any]) -> None:
        if self.run_dir:
            with (self.run_dir / name).open("a") as fh:
                fh.write(json.dumps(record, default=str, sort_keys=True) + "\n")

    # ── firing one event ───────────────────────────────────────────────────
    def fire(self, proc: dict[str, Any], when: dt.datetime, event_id: str, t: float = 0.0) -> dict[str, Any]:
        out = Outcome()
        w = Writer(self.c, "pending")

        def pick(row: dict[str, Any] | None) -> Any:
            label, key = pick_actor(proc, row, self.ctx, when)
            out.actor = label
            w.author = f"world:{label}"
            return key

        try:
            if proc["kind"] not in EXECUTORS:
                raise NoOp(f"{proc['kind']} runs only as a follow-up")
            row = EXECUTORS[proc["kind"]](proc, self.ctx, w, when, out, pick)
            out.target = target_ref(self.ctx, proc["table"], row)
            for follower in self.followers.get(proc["name"], []):
                try:
                    cascade(follower, self.ctx, w, when, out, row, proc)
                except NoOp as exc:
                    out.note += f" [{follower['name']}: {exc}]"
            out.changes = [{"id": c.id, "table": c.table, "op": c.op, "rowid": c.rowid, "new": c.new, "old": c.old}
                           for c in w.finish()]
            if out.target and out.target.get("rowid") is None:  # a new row: its rowid is in the change log
                out.target["rowid"] = next((c["rowid"] for c in out.changes
                                            if c["table"] == proc["table"] and c["op"] == "INSERT"), None)
            self.failures[proc["name"]] = 0
        except NoOp as exc:
            out.status, out.note = "noop", str(exc)
        except Exception as exc:  # the run never crashes: log, undo any partial write, maybe pause
            out.status, out.note = "failed", f"{type(exc).__name__}: {exc}"
            if w.statements:
                try:
                    revert(self.c, w.finish())
                    out.note += " (partial writes undone)"
                except Exception as undo_exc:
                    out.note += f" (UNDO FAILED: {undo_exc})"
            self.failures[proc["name"]] += 1
            if self.failures[proc["name"]] >= self.pause_after:
                self.paused.add(proc["name"])
                out.note += f" -> paused after {self.failures[proc['name']]} failures in a row"
            if self.mode != "live":
                out.note += " | " + traceback.format_exc(limit=2).replace("\n", " ")[-300:]
        record = {"id": event_id, "process": proc["name"], "kind": proc["kind"], "t": t, "at": when.isoformat(),
                  "status": out.status, "actor": out.actor, "target": out.target, "ops": w.ops,
                  "changes": out.changes, "text": out.text, "note": out.note.strip()}
        self._append("events.jsonl", record)
        return record

    # ── the run loop ───────────────────────────────────────────────────────
    def run(self, should_stop: Callable[[], bool] = lambda: False, on_event: Callable[[dict], None] | None = None,
            tick: float = 1.0) -> dict[str, Any]:
        horizon = self.duration if self.duration is not None else LIVE_WINDOW_S
        schedule = build_schedule(self.world, self.seed, self.start, 0.0, horizon, window=0)
        window = 0
        for e in schedule:
            self._append("schedule.jsonl", e)
        self.log(f"{self.mode} run {getattr(self, 'run_id', '-')}: seed {self.seed}, start {self.start.isoformat()}, "
                 f"speed {self.speed}{' (instant)' if self.instant else ''}, {len(schedule)} events scheduled")
        i, fired = 0, Counter()
        while not should_stop():
            if self.instant:
                if i >= len(schedule):
                    break
                self.clock.advance(schedule[i]["t"] - self.clock.elapsed)
            elapsed = self.clock.elapsed
            while i < len(schedule) and schedule[i]["t"] <= elapsed:
                e = schedule[i]
                i += 1
                if e["process"] in self.paused:
                    continue
                proc = self.world.process(e["process"])
                rec = self.fire(proc, self.start + dt.timedelta(seconds=e["t"]), e["id"], e["t"])
                fired[rec["status"]] += 1
                if on_event:
                    on_event(rec)
            if self.duration is not None and elapsed >= self.duration and i >= len(schedule):
                break
            if self.duration is None and elapsed > horizon - 60:  # live: schedule the next window
                window += 1
                nxt = build_schedule(self.world, self.seed, self.start, horizon, horizon + LIVE_WINDOW_S, window)
                schedule.extend(nxt)
                for e in nxt:
                    self._append("schedule.jsonl", e)
                horizon += LIVE_WINDOW_S
            if not self.instant:
                time.sleep(tick)
        changes = self.c.since(self.start_marker)
        mine = [c for c in changes if c.author.startswith("world:")]
        digest = change_digest(mine)
        summary = {"events": dict(fired), "paused": sorted(self.paused), "world_changes": len(mine),
                   "other_changes": len(changes) - len(mine), "checksums": digest,
                   "end_marker": self.c.marker(), "virtual_end": self.clock.now().isoformat()}
        if self.run_dir:
            (self.run_dir / "checksums.json").write_text(json.dumps(digest, indent=2) + "\n")
            self._write_meta(summary=summary)
        return summary


def default_start(world: World, entry: CloneEntry, start: str | None) -> dt.datetime | None:
    return parse_anchor(start) if start else None
