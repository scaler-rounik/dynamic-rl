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
from .client import TRIGGER_AUTHOR
from .events import EVENT_PREFIX
from .impact import ImpactTracker, TaskIndex
from .processes import (EXECUTORS, Context, NoOp, Outcome, Protected, _plain, addressing, cascade, pick_actor,
                        talk, target_ref)
from .registry import RUNS_DIR, ROOT, CloneEntry
from .undo import Writer, revert
from .world import World

LIVE_WINDOW_S = 3600.0
ACTIVITY_FLOOR = 0.2  # quietest hour = this share of the busiest (pack `activity_floor` overrides)
SETTLE_S = 1.5  # wait this long after an agent message before deciding who it addresses


def parse_duration(text: str | None) -> float | None:
    if not text:
        return None
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([smhd]?)\s*", text)
    if not m:
        raise ValueError(f"bad duration {text!r} (use e.g. 90s, 10m, 2h)")
    return float(m.group(1)) * {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}[m.group(2)]


def rates(world: World, busy: float = 1.0) -> dict[str, float]:
    """Events per virtual hour for each scheduled process: an override `rate`, else the pack's rate for the kind
    shared between the enabled processes of that kind."""
    procs = [p for p in world.enabled() if p["kind"] not in ("cascade", "talk")]
    pack_rates = world.pack.get("rates") or {}
    # A kind's pack rate is shared by its processes in proportion to their tables' sizes (bigger tables move more).
    sizes = {e["table"]: max(int(e.get("rows") or 0), 1) for e in (world.generated.get("blocks") or {}).get("entity", [])}
    totals: Counter[str] = Counter()
    for p in procs:
        totals[p["kind"]] += sizes.get(p["table"], 1)
    return {p["name"]: busy * (float(p["rate"]) if "rate" in p else
                               float(pack_rates.get(p["kind"], 0)) * sizes.get(p["table"], 1) / totals[p["kind"]])
            for p in procs}


def build_schedule(world: World, seed: int, start: dt.datetime, t0: float, t1: float,
                   window: int = 0, busy: float = 1.0) -> list[dict[str, Any]]:
    """Seeded Poisson stream per process between virtual seconds t0..t1, thinned by the activity curve."""
    curve = [float(x) for x in (world.pack.get("activity") or [0.5] * 24)]
    # Never fully asleep: some people are always around (other time zones, night owls). The floor is a share of the
    # peak hour; the day's average rate stays the pack's.
    floor = float(world.pack.get("activity_floor", ACTIVITY_FLOOR)) * (max(curve) or 1.0)
    curve = [max(x, floor) for x in curve]
    peak, mean = max(curve) or 1.0, (sum(curve) / len(curve)) or 1.0
    tz = int(world.pack.get("timezone_offset_hours", 0))
    events = []
    for name, rate in sorted(rates(world, busy).items()):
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
                 llm: Callable[..., str | None] | None = None, log: Callable[[str], None] = print,
                 busy: float = 1.0, reply_in: tuple[float, float] | None = None, protect: bool = True,
                 extra: list[dict[str, Any]] | None = None, impact_tasks: list[str] | None = None,
                 label: str | None = None, llm_text: bool | None = None, driven: bool = False,
                 task_events: list[dict[str, Any]] | None = None):
        self.entry, self.world, self.c = entry, world, client
        # protect=False: fully dynamic. protected.json is not used to hold rows still; instead the impact on the
        # tasks it lists is tracked and written to impact.json. `extra` = additional scheduled events
        # [{"t", "id", "proc"}] (a task run aims the world at the task's rows); `label` names the run folder.
        self.protect = protect
        self.extra_procs = {e["proc"]["name"]: e["proc"] for e in (extra or [])}
        self.extra = [{"t": e["t"], "process": e["proc"]["name"], "id": e["id"]} for e in (extra or [])]
        self.extra_ids = {e["id"] for e in self.extra}
        self.extra_done = 0  # aimed events fired so far (a task run waits for them before the doer starts)
        # task events (events.py): part of the task, not of the world; timed ones are scheduled like the world's
        # events, after_calls ones are injected by the run as the doer's calls happen (inject())
        self.extra_procs.update({e["proc"]["name"]: e["proc"] for e in (task_events or [])})
        self.task_events = [{"t": e["t"], "process": e["proc"]["name"], "id": e["id"]} for e in (task_events or [])]
        self._injected: list[tuple[dict[str, Any], str]] = []
        self.event_records: list[dict[str, Any]] = []
        self.status: dict[str, Any] = {}
        self._status_at = 0.0
        self.mode = mode
        self.seed = seed if seed is not None else (42 if mode == "episode" else int(time.time()))
        self.speed = speed
        self.duration = duration if duration is not None else (600.0 if mode == "episode" else None)
        self.instant = instant
        self.busy = busy  # demo knob: multiplies every rate (the pack's realistic numbers stay as they are)
        self.reply_in = reply_in  # demo knob: seconds before a person answers (else the pack's talk delay)
        self.log = log
        self.start = start or clone_now(world.clock, entry)
        # driven: no loop of its own; the caller moves virtual time with advance() (a task run's time policy:
        # the world waits while the agent thinks, or moves a fixed step per action), so a run replays exactly
        self.driven = driven
        self.clock = VirtualClock(self.start, speed, manual=instant or driven)
        prot_path = entry.dir / "protected.json"
        prot_data = json.loads(prot_path.read_text()) if prot_path.exists() else None
        protected = Protected(prot_data if protect else None, world.overrides.get("dynamic_tasks"))
        self.ctx = Context(client, world, self.seed, protected, lambda: clone_now(world.clock, entry), llm)
        # "LLM writes people's text": default on for live worlds when an LLM is configured, off for episodes.
        self.llm_text = bool(llm is not None and (llm_text if llm_text is not None else mode == "live"))
        self.ctx.text.prefer_llm = self.llm_text
        self.impact: ImpactTracker | None = None
        if not protect or impact_tasks is not None:
            self.impact = ImpactTracker(client, TaskIndex((prot_data or {}).get("tasks") or {}, impact_tasks))
        self.followers: dict[str, list[dict[str, Any]]] = {}
        for p in world.enabled():
            if p["kind"] == "cascade" and p.get("follows"):
                self.followers.setdefault(p["follows"], []).append(p)
        self.failures: Counter[str] = Counter()
        self.paused: set[str] = set()
        self.pause_after = int((world.pack.get("failures") or {}).get("pause_after", 3))
        self.run_dir: Path | None = None
        self.start_marker = client.marker()
        self.llm = llm
        self.talk_procs = [p for p in world.enabled() if p["kind"] == "talk"] if llm is not None else []
        self.talk_marker = self.start_marker
        self.pending_talk: list[dict[str, Any]] = []
        self.to_address: list[dict[str, Any]] = []  # agent messages waiting a moment for their mention rows
        if record:
            stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
            base = f"{entry.name}-{label or mode}-s{self.seed}-{stamp}"
            self.run_id, n = base, 1
            while (RUNS_DIR / self.run_id).exists():  # two runs in the same second get their own folders
                n += 1
                self.run_id = f"{base}-{n}"
            self.run_dir = RUNS_DIR / self.run_id
            self.run_dir.mkdir(parents=True)
            self._write_meta()
        if llm is not None:
            llm.seed = self.seed
            if self.run_dir:
                llm.client.log_path = self.run_dir / "llm.jsonl"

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
            "processes": {n: r for n, r in rates(self.world, self.busy).items()}, "busy": self.busy,
            "reply_in": self.reply_in, "protect": self.protect, "extra_events": len(self.extra),
            "llm_text": getattr(self, "llm_text", False),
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
    def fire(self, proc: dict[str, Any], when: dt.datetime, event_id: str, t: float = 0.0,
             reply: dict[str, Any] | None = None) -> dict[str, Any]:
        out = Outcome()
        w = Writer(self.c, "pending")
        if self.llm is not None:
            self.llm.event_id = event_id

        def pick(row: dict[str, Any] | None) -> Any:
            label, key = pick_actor(proc, row, self.ctx, when)
            out.actor = label
            w.author = f"world:{label}"
            return key

        try:
            if proc["kind"] == "talk":
                if reply is None or self.llm is None:
                    raise NoOp("talk answers a message addressed to someone; it needs an LLM")
                row = talk(proc, self.ctx, w, when, out, reply["message"], reply["person"], self.llm,
                           broadcast=reply.get("broadcast", False))
            elif proc["kind"] not in EXECUTORS:
                raise NoOp(f"{proc['kind']} runs only as a follow-up")
            else:
                row = EXECUTORS[proc["kind"]](proc, self.ctx, w, when, out, pick)
            out.target = target_ref(self.ctx, proc["table"], row)
            if proc.get("task_event"):  # a task event: labelled apart from the world (fair grading keeps it)
                out.actor = f"event:{proc['task_event']}"
                w.author = EVENT_PREFIX + str(proc["task_event"])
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
        if proc.get("task_event"):
            self.event_records.append(record)
        if self.impact is not None and out.status == "ok" and not proc.get("task_event"):
            for ch in out.changes:
                try:
                    self.impact.add(ch, actor=out.actor, at=record["at"], event=event_id)
                except Exception as exc:  # impact is a report; it never stops the world
                    self.log(f"(impact tracking failed: {type(exc).__name__}: {exc})")
        return record

    def _proc(self, name: str) -> dict[str, Any]:
        return self.extra_procs.get(name) or self.world.process(name)

    # ── live status (status.json, read by the dashboard) ───────────────────
    def write_status(self, schedule: list[dict[str, Any]], i: int, fired: Counter, by_process: Counter,
                     elapsed: float, done: bool = False, force: bool = False) -> None:
        if not self.run_dir or (not force and time.monotonic() - self._status_at < 1.0):
            return
        self._status_at = time.monotonic()
        import os

        upcoming = [{"in_s": round(e["t"] - elapsed, 1), "process": e["process"], "id": e["id"]}
                    for e in schedule[i:i + 12] if e["process"] not in self.paused]
        talk = [{"in_s": round(x["t"] - elapsed, 1), "person": str(x["person"]), "process": x["proc"]["name"],
                 "id": x["id"], "message": _plain(x["message"].get(x["proc"]["params"].get("text") or "body"))[:120]}
                for x in sorted(self.pending_talk, key=lambda x: x["t"])]
        self.status = {
            "run_id": getattr(self, "run_id", None), "clone": self.entry.name, "mode": self.mode, "pid": os.getpid(),
            "container": os.environ.get("WD_CONTAINER") or None,  # set in the Docker view: the pid is not this host's
            "protect": self.protect, "busy": self.busy, "reply_in": self.reply_in, "seed": self.seed,
            "speed": self.speed, "updated_wall": dt.datetime.now(UTC).isoformat(), "elapsed_s": round(elapsed, 1),
            "virtual_now": (self.start + dt.timedelta(seconds=elapsed)).isoformat(), "done": done,
            "fired": dict(fired), "by_process": dict(by_process), "paused": sorted(self.paused),
            "scheduled_total": len(schedule), "scheduled_left": max(len(schedule) - i, 0), "upcoming": upcoming,
            "talk_queue": talk, "talk_waiting": len(self.to_address),
            "impact": self.impact.report()["counts"] if self.impact is not None else None,
        }
        tmp = self.run_dir / "status.json.tmp"
        tmp.write_text(json.dumps(self.status, default=str))
        tmp.replace(self.run_dir / "status.json")
        if self.impact is not None:
            tmp = self.run_dir / "impact.json.tmp"
            tmp.write_text(json.dumps(self.impact.report(), default=str, indent=1))
            tmp.replace(self.run_dir / "impact.json")

    # ── LLM: episode text up front, and talk ───────────────────────────────
    def _pregenerate(self, schedule: list[dict[str, Any]]) -> None:
        """Episode text from the LLM is generated before the run and cached by (seed, event id)."""
        if self.llm is None or self.mode != "episode":
            return
        for e in schedule:
            proc = self.world.process(e["process"])
            spec = proc.get("text") or {}
            if spec.get("source") != "llm":
                continue
            self.llm.event_id = e["id"]
            for col in spec.get("columns", []):
                examples = [str(self.ctx.text.seed_reuse(proc["table"], col, random.Random(f"ex:{proc['table']}:{col}:{k}")))
                            for k in range(3)]
                self.llm(proc["table"], col, {"process": proc["name"]}, self.ctx.rng(f"pregen:{e['id']}"),
                         examples=examples, now=self.start + dt.timedelta(seconds=e["t"]))

    def _talk(self, elapsed: float) -> list[dict[str, Any]]:
        """Queue responses to new agent messages addressed to someone; fire the responses that are due.

        A message is looked at a few seconds after it appears, because an app may write its mention rows just after
        the message. A broadcast (more than two people mentioned, e.g. @channel) gets at most two responders."""
        if not self.talk_procs:
            return []
        fresh = self.c.since(self.talk_marker)
        if fresh:
            self.talk_marker = fresh[-1].id
        for ch in fresh:
            if ch.op != "INSERT" or ch.author != TRIGGER_AUTHOR or not ch.new:
                continue
            for proc in self.talk_procs:
                mine = {str(i) for i in self.ctx.agent_ids(proc["params"].get("author_table"))}
                if ch.table == proc["table"] and str(ch.new.get(proc["params"]["author"])) in mine:
                    self.to_address.append({"at": time.monotonic() + SETTLE_S, "proc": proc, "change": ch, "t": elapsed})
        ready = [x for x in self.to_address if time.monotonic() >= x["at"] or self.instant]
        self.to_address = [x for x in self.to_address if x not in ready]
        for item in ready:
            proc, ch = item["proc"], item["change"]
            people, how = addressing(proc, self.ctx, ch.new)
            broadcast = how == "group" or len(people) > 2  # a group message or @channel: a couple may respond
            if broadcast:
                rng = self.ctx.rng(f"talk-pick:{proc['name']}")
                people = sorted(rng.sample(people, k=min(2, len(people))), key=str)
            where = _where(proc, ch.new)
            for person in people:
                # Several messages in a row to the same person in the same conversation get one answer, to the latest
                # (keeping the first one's timing), not one near-identical answer each.
                waiting = next((x for x in self.pending_talk if x["proc"]["name"] == proc["name"]
                                and x["person"] == person and x["where"] == where), None)
                if waiting is not None:
                    waiting.update(message=ch.new, broadcast=broadcast,
                                   id=f"{proc['name']}#reply-to-{ch.id}-{person}")
                    continue
                rng = self.ctx.rng(f"talk-delay:{proc['name']}")
                delay = rng.uniform(*self.reply_in) if self.reply_in else _talk_delay(self.world.pack, rng)
                self.pending_talk.append({"t": elapsed + delay, "proc": proc, "message": ch.new, "person": person,
                                          "broadcast": broadcast, "where": where,
                                          "id": f"{proc['name']}#reply-to-{ch.id}-{person}"})
        due = sorted((x for x in self.pending_talk if x["t"] <= elapsed), key=lambda x: (x["t"], x["id"]))
        self.pending_talk = [x for x in self.pending_talk if x["t"] > elapsed]
        return [self.fire(x["proc"], self.start + dt.timedelta(seconds=x["t"]), x["id"], x["t"],
                          reply={"message": x["message"], "person": x["person"], "broadcast": x["broadcast"]})
                for x in due]

    # ── the run loop ───────────────────────────────────────────────────────
    def begin(self, on_event: Callable[[dict], None] | None = None) -> None:
        """Build the schedule and get ready to fire. run() calls it; a driven engine's owner calls it, then
        advance() as its virtual time moves, then end()."""
        if on_event is not None:  # a failing observer (printing, UI) must never stop the world
            raw_on_event = on_event

            def on_event(rec: dict) -> None:
                try:
                    raw_on_event(rec)
                except Exception as exc:
                    self.log(f"(event display failed: {type(exc).__name__}: {exc})")
        self._on_event = on_event
        self._horizon = self.duration if self.duration is not None else LIVE_WINDOW_S
        schedule = build_schedule(self.world, self.seed, self.start, 0.0, self._horizon, window=0, busy=self.busy)
        self._schedule = sorted(schedule + self.extra + self.task_events,
                                key=lambda e: (e["t"], e["process"], e["id"]))
        self._window = 0
        for e in self._schedule:
            self._append("schedule.jsonl", e)
        self.log(f"{self.mode} run {getattr(self, 'run_id', '-')}: seed {self.seed}, start {self.start.isoformat()}, "
                 f"speed {self.speed}{' (instant)' if self.instant else ' (driven)' if self.driven else ''}, "
                 f"{len(self._schedule)} events scheduled")
        self._pregenerate(self._schedule)
        self._i, self._fired, self._by_process = 0, Counter(), Counter()
        self._elapsed = 0.0

    def _process(self, elapsed: float) -> list[dict[str, Any]]:
        """Fire every scheduled event and reply due by `elapsed` virtual seconds."""
        self._elapsed = elapsed
        out: list[dict[str, Any]] = []
        schedule = self._schedule
        while self._injected:  # task events due after the doer's last call fire first, at this moment
            proc, event_id = self._injected.pop(0)
            out.append(self.fire(proc, self.start + dt.timedelta(seconds=elapsed), event_id, elapsed))
        while self._i < len(schedule) and schedule[self._i]["t"] <= elapsed:
            e = schedule[self._i]
            self._i += 1
            if e["process"] in self.paused:
                self.extra_done += e["id"] in self.extra_ids
                continue
            proc = self._proc(e["process"])
            rec = self.fire(proc, self.start + dt.timedelta(seconds=e["t"]), e["id"], e["t"])
            if e["id"] in self.extra_ids:
                self.extra_done += 1
            out.append(rec)
        out += self._talk(elapsed)
        for rec in out:
            self._fired[rec["status"]] += 1
            self._by_process[f"{rec['process']}|{rec['status']}"] += 1
            if self._on_event:
                self._on_event(rec)
        if self.duration is None and elapsed > self._horizon - 60:  # live: schedule the next window
            self._window += 1
            nxt = build_schedule(self.world, self.seed, self.start, self._horizon, self._horizon + LIVE_WINDOW_S,
                                 self._window, busy=self.busy)
            schedule.extend(nxt)
            for e in nxt:
                self._append("schedule.jsonl", e)
            self._horizon += LIVE_WINDOW_S
        return out

    def inject(self, proc: dict[str, Any], event_id: str) -> None:
        """Fire a task event at the next moment the world moves (a driven run calls advance() right after;
        a live run's own loop picks it up within a tick). Thread-safe enough: list append/pop."""
        self._injected.append((proc, event_id))

    def advance(self, seconds: float) -> list[dict[str, Any]]:
        """Driven engines only: move virtual time on by `seconds` and fire what came due (in schedule order)."""
        if not self.driven:
            raise RuntimeError("advance() is for driven engines")
        self.clock.advance(max(0.0, float(seconds)))
        out = self._process(self.clock.elapsed)
        self.write_status(self._schedule, self._i, self._fired, self._by_process, self._elapsed, force=True)
        return out

    def advance_until(self, done: Callable[[], bool], step: float = 1.0, limit: float = 600.0) -> float:
        """Driven: advance in steps until done() or `limit` virtual seconds pass; returns the seconds moved."""
        moved = 0.0
        while not done() and moved < limit:
            self.advance(step)
            moved += step
        return moved

    def end(self) -> dict[str, Any]:
        changes = self.c.since(self.start_marker)
        mine = [c for c in changes if c.author.startswith("world:")]
        digest = change_digest(mine)
        summary = {"events": dict(self._fired), "paused": sorted(self.paused), "world_changes": len(mine),
                   "event_changes": sum(1 for c in mine if c.author.startswith(EVENT_PREFIX)),
                   "task_events": [{k: r.get(k) for k in ("id", "t", "at", "status", "note", "target")}
                                   for r in self.event_records],
                   "other_changes": len(changes) - len(mine), "checksums": digest,
                   "end_marker": self.c.marker(), "virtual_end": self.clock.now().isoformat(),
                   "virtual_elapsed_s": round(self.clock.elapsed, 3)}
        if self.impact is not None:
            summary["impact"] = self.impact.report()["counts"]
        self.write_status(self._schedule, self._i, self._fired, self._by_process, self._elapsed, done=True,
                          force=True)
        if self.run_dir:
            (self.run_dir / "checksums.json").write_text(json.dumps(digest, indent=2) + "\n")
            self._write_meta(summary=summary)
        return summary

    def run(self, should_stop: Callable[[], bool] = lambda: False, on_event: Callable[[dict], None] | None = None,
            tick: float = 1.0) -> dict[str, Any]:
        self.begin(on_event)
        while not should_stop():
            if self.instant:
                if self._i >= len(self._schedule):
                    break
                self.clock.advance(self._schedule[self._i]["t"] - self.clock.elapsed)
            elapsed = self.clock.elapsed
            self._process(elapsed)
            if not self.instant:
                self.write_status(self._schedule, self._i, self._fired, self._by_process, elapsed)
            if self.duration is not None and elapsed >= self.duration and self._i >= len(self._schedule) \
                    and not self.pending_talk:
                break
            if not self.instant:
                time.sleep(tick)
        return self.end()


def _where(proc: dict[str, Any], message: dict[str, Any]) -> Any:
    """The conversation/channel a message is in (the first container column it has)."""
    for c in (proc.get("params") or {}).get("containers") or []:
        if message.get(c.get("column")) is not None:
            return (c["column"], message[c["column"]])
    return None


def _talk_delay(pack: dict[str, Any], rng: random.Random) -> float:
    d = (pack.get("delays") or {}).get("talk") or {"min": 20, "max": 180}
    return rng.uniform(float(d["min"]), float(d["max"]))


def default_start(world: World, entry: CloneEntry, start: str | None) -> dt.datetime | None:
    return parse_anchor(start) if start else None
