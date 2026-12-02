"""Task events and noise (phase 4): what a task variant adds to a run.

Task events. An event-reactive task (Gaia2 style) needs something to happen while the doer works: the slot it just
looked at is taken, Naomi sends the name to use, the clinic cancels. A task event is one concrete change, made by
one of the world's own processes pinned to a row (and, for a new row, to fixed column values), at a declared moment:
  when.after_calls = n   right after the doer's n-th API call: the doer has read the old state and meets the new
                         one on its next call (stale-read tests). The same moment in every time policy.
  when.at_s = s          s virtual seconds after the start (a person working in the browser has no recorded calls,
                         so after_calls falls back to 30 s per call for them).
Task events are part of the task, not of the world: they fire with the world off too, their writes are labelled
"world:event:<name>" (so the change log's undo, the live-update proxy and replay treat them like any driver write),
and fair grading never undoes them or counts them as interference (fairgrade.is_world excludes them).

Noise (Gaia2's noise splits: the ground truth stays the same, so no new grader is needed):
  tool_failures = p      each doer API call fails with 503 before reaching the app, with probability p (seeded by
                         the run's seed and the call's number, so a rerun fails the same calls)
  busy, aim              the world's background rate and its aim (noise: many irrelevant events, none aimed)
"""

from __future__ import annotations

import copy
import random
from typing import Any

EVENT_PREFIX = "world:event:"
FAULT_STATUS = 503
FAULT_BODY = {"detail": "Service temporarily unavailable. Please retry."}
HUMAN_CALL_S = 30.0


def is_event(author: str | None) -> bool:
    return str(author or "").startswith(EVENT_PREFIX)


def process_for(event: dict[str, Any], world: Any) -> dict[str, Any]:
    """The world process an event uses, pinned: its row (`where`), its values (`set` for an update, `values` for a
    new row's columns) and its actor label. Raises KeyError for an unknown process."""
    base = world.process(event["process"])
    p = copy.deepcopy(base)
    p["name"] = f"event:{event['name']}"
    p["task_event"] = event["name"]
    target = p.setdefault("target", {})
    if event.get("where"):
        target["where"] = event["where"]
        target["pinned"] = True
        target.pop("upcoming", None)  # the event names its row; the process's own time filter would hide it
        target.pop("due", None)
    params = p.setdefault("params", {})
    if event.get("set"):
        params.pop("decrement", None)
        params["set"] = dict(event["set"])
    if event.get("values"):
        params["values"] = dict(event["values"])
        params["children"] = []  # a sibling's mentions or notifications belong to the sibling's text, not this one
    return p


def events_of(task: dict[str, Any]) -> list[dict[str, Any]]:
    return list(((task.get("variant") or {}).get("events")) or [])


def noise_of(task: dict[str, Any]) -> dict[str, Any]:
    return dict(((task.get("variant") or {}).get("noise")) or {})


def scheduled(events: list[dict[str, Any]], world: Any, human: bool = False) -> list[dict[str, Any]]:
    """Events with a time (at_s, or after_calls for a person) as an engine's extra events [{"t", "id", "proc"}]."""
    out = []
    for ev in events:
        when = ev.get("when") or {}
        t = when.get("at_s")
        if t is None and human and when.get("after_calls") is not None:
            t = HUMAN_CALL_S * float(when["after_calls"])
        if t is not None:
            out.append({"t": max(0.5, float(t)), "id": f"event:{ev['name']}", "proc": process_for(ev, world)})
    return out


class CallEvents:
    """Fires the after_calls events of one attempt, in call order, through the engine's own thread or loop."""

    def __init__(self, events: list[dict[str, Any]], world: Any):
        self.pending = sorted(((int((e.get("when") or {})["after_calls"]), e) for e in events
                               if (e.get("when") or {}).get("after_calls") is not None), key=lambda x: x[0])
        self.world = world
        self.fired: list[str] = []

    def due(self, calls: int) -> list[tuple[str, dict[str, Any]]]:
        """(event id, pinned process) for the events due after `calls` API calls (each returned once)."""
        out = []
        while self.pending and self.pending[0][0] <= calls:
            _n, ev = self.pending.pop(0)
            self.fired.append(ev["name"])
            out.append((f"event:{ev['name']}", process_for(ev, self.world)))
        return out


class Faults:
    """Seeded tool failures: call n fails when its own RNG draw is below p (independent of other calls)."""

    def __init__(self, p: float, seed: int | str):
        self.p, self.seed = max(0.0, min(float(p or 0.0), 0.9)), seed  # seed: the run's seed, or "seed:task id"
        self.calls = 0
        self.failed = 0

    def next_fails(self) -> bool:
        self.calls += 1
        if self.p <= 0:
            return False
        if random.Random(f"{self.seed}:fault:{self.calls}").random() < self.p:
            self.failed += 1
            return True
        return False
