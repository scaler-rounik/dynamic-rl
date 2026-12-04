"""Fair grading in a moving world (phase 2): grade the agent's own work, not the world's.

Industry graders diff the start and end state and credit every change to the agent. In a dynamic world that is
wrong both ways: the world can do part of the task (false credit), or break what the grader checks after the agent
did its part (false blame). The change log labels every world write (author "world:<actor>"), so after an attempt:

- raw:      the grader on the end state, as is.
- neutral:  the grader on the end state with the world's changes undone, except those the agent built on (a world
            row the agent later changed stays, so the agent's work on it counts). The undo happens in the sandbox
            (exact app state, the app's own /api/v2/state scoping) and is logged, so the run's final undo still
            restores the start state.
- void:     the world used up every option the task needed: an aimed "take"/"cancel" process found nothing left to
            take while the agent worked (for example every open slot of that doctor), the agent did not succeed,
            and the same agent succeeds with the world off. The run then says nothing about the agent; it is left
            out of fair pass rates and counted apart.
- collateral (AppWorld's C_expect / C_allow): the agent's changes outside the tables the task is expected to touch
            (the grader's tables, the feature's FEATURES.md tables, what the same agent changed with the world off
            when it passed) and outside side-effect tables (notifications, logs, sessions...). World changes never
            count as collateral.
- met_world (causality and timing): the world changed the task's rows (target or related) before the agent's
            first write, so a pass means the agent coped with a changed world.

fair_reward = neutral (or raw when nothing to undo), None when void.

Task events (phase 4, events.py) are part of the task, not of the world: their writes ("world:event:<name>") are
never undone by the neutral grade, never counted as the world meeting the task, and never the agent's.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from . import stats
from .client import Change, CloneClient
from .events import is_event
from .undo import revert

WRITE_METHODS = ("POST", "PUT", "PATCH", "DELETE")
# side-effect tables an agent may touch on any task (C_allow), by a word in the table name (split on "_");
# a world.yaml override `allowed_tables` adds more
SIDE_WORDS = {"notification", "notifications", "audit", "audits", "log", "logs", "session", "sessions", "history",
              "histories", "activity", "activities", "analytics", "token", "tokens", "cache", "recent", "presence",
              "typing", "views", "visit", "visits", "search", "searches", "sync", "receipt", "receipts", "seen"}


class _Allow:
    @staticmethod
    def search(table: str) -> bool:
        return any(w in SIDE_WORDS for w in re.split(r"[_\W]+", table.lower()) if w)


ALLOW = _Allow()
TAKING = ("take", "cancel")  # aimed processes whose running out is reported
USE_UP = ("take",)  # those that can make a task impossible: other people used up a shared resource (slots, seats)


def is_world(c: Change) -> bool:
    """The world's own change (not a task event's)."""
    return c.author.startswith("world:") and not is_event(c.author)


def is_agent(c: Change) -> bool:
    return not c.author.startswith("world:")


def neutral_plan(changes: list[Change]) -> tuple[list[Change], list[tuple[Change, int]]]:
    """Which world changes the neutral grade undoes, and which it keeps because a later change that is not the
    world's (the agent's, or a task event's) touched the same row: (to_undo, [(kept world change, id of that later
    change)]). The dashboard's change log marks rows with this same function."""
    last_other: dict[tuple[str, Any], int] = {}
    for c in changes:
        if not is_world(c):
            last_other[(c.table, c.rowid)] = max(c.id, last_other.get((c.table, c.rowid), -1))
    to_undo: list[Change] = []
    kept: list[tuple[Change, int]] = []
    for c in changes:
        if not is_world(c):
            continue
        later = last_other.get((c.table, c.rowid), -1)
        if later > c.id:
            kept.append((c, later))
        else:
            to_undo.append(c)
    return to_undo, kept


def neutral_grade(client: CloneClient, task: dict[str, Any], changes: list[Change], grade_fn: Any,
                  fetch_fn: Any, response: str) -> dict[str, Any]:
    """Undo the world's changes the agent did not build on, then grade. Leaves the undo in place (logged)."""
    to_undo, kept = neutral_plan(changes)
    ids = {"undone_ids": [c.id for c in to_undo], "kept_ids": [{"world": c.id, "by": by} for c, by in kept]}
    if not to_undo:
        return {"grade": None, "undone": 0, "kept": len(kept), "errors": [], "note": "no world change to undo", **ids}
    res = revert(client, to_undo, purge=False)
    grade = grade_fn(task, fetch_fn(client), response)
    return {"grade": grade, "undone": res.reverted, "skipped": res.skipped, "kept": len(kept),
            "errors": list(res.errors)[:5], **ids}


def exhausted(events: list[dict[str, Any]], kinds: dict[str, str], attempt: str = "dynamic",
              until_wall: str | None = None, only: tuple[str, ...] = TAKING) -> list[str]:
    """Aimed processes of the given kinds that found nothing left during the attempt (before `until_wall`)."""
    out = set()
    for e in events:
        name = str(e.get("process") or "")
        if e.get("attempt") != attempt or not name.endswith("@task"):
            continue
        base = name[: -len("@task")]
        if kinds.get(base) in only and e.get("status") == "noop" and (until_wall is None or
                                                                       str(e.get("wall") or "") <= until_wall):
            out.add(base)
    return sorted(out)


def first_agent_write(steps: list[dict[str, Any]], attempt: str = "dynamic") -> str | None:
    """Wall time of the agent's first successful write call in an attempt."""
    for s in steps:
        if s.get("attempt") != attempt or s.get("tool") != "call_api":
            continue
        method = str(s.get("call") or "").split(" ", 1)[0].upper()
        status = s.get("status")
        if method in WRITE_METHODS and isinstance(status, int) and status < 400:
            return s.get("at")
    return None


def _key_matches(c: Change, table: str, key: Any) -> bool:
    if c.table != table:
        return False
    row = c.new or c.old or {}
    if isinstance(key, dict):
        return all(str(row.get(k)) == str(v) for k, v in key.items())
    return str(c.rowid) == str(key)


def met_world(impact: dict[str, Any] | None, events: list[dict[str, Any]], first_write: str | None,
              attempt: str = "dynamic", changes: list[Change] | None = None) -> dict[str, Any]:
    """Did the world change the task's rows (target or related) before the agent's first write? With no agent
    steps (a person did the task), the change log's order decides: world changes on those rows logged before the
    first change that is not the world's."""
    hits = [h for h in ((impact or {}).get("hits") or []) if h.get("level") in ("target", "related")]
    if first_write is None and changes:
        first_agent = next((c.id for c in changes if is_agent(c)), None)
        if first_agent is not None:
            before = sum(1 for h in hits if any(c.id < first_agent and is_world(c) and _key_matches(c, h.get("table"),
                                                                                                      h.get("key"))
                                                  for c in changes))
            return {"hits": len(hits), "before_first_write": before, "met": before > 0, "first_agent_write": None,
                    "by": "change log"}
    wall_of = {}
    for e in events:
        if e.get("attempt") == attempt and e.get("at") is not None:
            wall_of.setdefault(str(e["at"]), e.get("wall"))
    before = [h for h in hits if first_write is None or str(wall_of.get(str(h.get("at")), "")) <= first_write]
    return {"hits": len(hits), "before_first_write": len(before) if first_write else None,
            "met": bool(before) if first_write else bool(hits), "first_agent_write": first_write}


def collateral(task: dict[str, Any], agent_changes: list[Change], expected_extra: set[str],
               allowed_extra: set[str] | None = None) -> dict[str, Any]:
    expected = set(task.get("tables") or []) | set(expected_extra)
    allowed = set(allowed_extra or ())
    by = Counter((c.table, c.op) for c in agent_changes)
    unexpected = [{"table": t, "op": o, "n": n} for (t, o), n in sorted(by.items())
                  if t not in expected and t not in allowed and not ALLOW.search(t)]
    side = sorted({t for (t, _o) in by if t not in expected and (t in allowed or ALLOW.search(t))})
    return {"expected_tables": sorted(expected), "side_effect_tables": side, "unexpected": unexpected,
            "ok": not unexpected}


def verdict(raw: float | None, neutral: float | None, static: float | None, exhausted_procs: list[str]) -> dict[str, Any]:
    """The fair reward and what it means."""
    base = neutral if neutral is not None else raw
    if exhausted_procs and not stats.success(base) and not stats.success(raw) \
            and (static is None or stats.success(static)):
        off = ("the same agent succeeds with the world off" if static is not None
               else "there is no world-off run showing it would fail anyway")
        return {"reward": None, "void": True, "verdict": "void-world-used-up-options",
                "why": f"the world took every option this task needed ({', '.join(exhausted_procs)} found nothing "
                       f"left), and {off}: this run says nothing about the doer"}
    if base is None:
        return {"reward": None, "void": False, "verdict": "not-graded", "why": "no grade"}
    if stats.success(base) and (neutral is None or stats.success(raw)):
        v, why = "pass", "the agent's own changes satisfy the grader"
    elif stats.success(base):
        v, why = "pass-world-broke-raw-check", ("the agent's own changes satisfy the grader; the raw check failed "
                                                 "only because of what the world changed afterwards")
    elif stats.success(raw):
        v, why = "fail-relied-on-world", ("the raw check passed only with the world's changes; the agent's own "
                                          "changes do not satisfy the grader")
    else:
        v, why = "fail", "the agent's own changes do not satisfy the grader"
    return {"reward": base, "void": False, "verdict": v, "why": why}
