"""Run one grader task in the dynamic world, grade it, and explain what happened.

A task run:
 1. marks the change log and grades the start state ("before"; a task that already passes cannot measure anything);
 2. starts the world, fully dynamic (protection off), optionally aimed at the task: the world's own processes,
    restricted to the rows the task names and the rows pointing at them (that doctor's slots, that channel's
    messages), fire early and often;
 3. the task is done by the API agent, by the task's reference solution (doer "oracle", see oracles.py), or by a
    person in the browser (the run waits for "grade now");
 4. grades the end state ("after") and records every change, the agent's and the world's, plus the impact;
 5. optionally repeats the agent on the same start state with the world off ("static"), for comparison;
 6. optionally runs the negative controls (industry practice: a task must not pass without the agent):
    - "nop": the grade of the untouched start state (step 1: nobody acted, the world was off);
    - "world-only": the same world (seed, aim, busy) runs alone for a while, nobody does the task, then grade.
    Either one passing means the task is broken: its pass would not show that the agent did anything;
 7. explains a failure with the LLM: why the grader failed, whether the world caused it, and how the feature's
    FEATURES.md section could change so the task holds up in a dynamic world;
 8. undoes everything since the mark, so the next task starts from the same state.
Everything is written to runs/tasks/<run id>/ (run.json, reward.json, llm.jsonl, changes-*.jsonl).
reward.json holds the labelled rewards in Harbor's format (flat numbers): see `reward_breakdown`.
"""

from __future__ import annotations

import copy
import datetime as dt
import json
import threading
import time
import traceback
from collections import Counter
from pathlib import Path
from typing import Any, Callable

from . import events as events_mod
from . import fairgrade
from . import features as feats
from . import stats
from . import tasks as tasks_mod
from .agent import ApiAgent
from .client import TRIGGER_AUTHOR, CloneClient
from .clock import clone_now
from .engine import Engine
from .llm import LLMClient, LLMWriter, load_config
from .registry import RUNS_DIR, CloneEntry, client_of
from .sqlutil import ident, in_list
from .undo import revert
from .world import load_world

TASKRUNS = RUNS_DIR / "tasks"
# Aimed events per process: (for processes that use something up: take/cancel, for the others, gap in seconds).
# "all" fires the taking processes until nothing related is left, before the doer starts.
AIM = {"none": (0, 0, 0.0), "light": (3, 3, 3.0), "heavy": (60, 10, 0.2), "all": (400, 5, 0.01)}
TAKING = ("take", "cancel")
EXPLAIN_SYSTEM = """\
You review a grader task that was run in a *dynamic* copy of a web app: while the agent worked, simulated other
people and the passage of time also changed the app's data. Decide why the result is what it is, from the evidence
only. `computed_verdict` compares the runs and is reliable: if the same agent also failed with the world off
(`grader_after_static_run_world_off` reward < 1), the world did not cause the failure. Then say how the feature's
FEATURES.md section (from which tasks and graders are generated) should change so
tasks generated from it stay fair in a dynamic world: for example grade the agent's own outcome instead of a fixed
row, accept equivalent outcomes, pick targets the world cannot take away, or tell the agent what to do when the
target is gone. The section is a template for many tasks, not this one: change only what is needed, keep its
format, wording and example ids/placeholders (never put this task's ids into it); prefer adding a short note or rule.
If `control_world_alone_no_agent` passed, the world by itself satisfies the grader: the task is broken in a dynamic
world (a pass does not show the agent did anything); say which world change did it and how the grader should tell the
agent's work from the world's.
Answer with one JSON object only:
{"verdict": "world-caused" | "agent-error" | "grader-too-strict" | "task-impossible" | "data-mismatch" | "passed"
            | "world-solves-task",
 "why": "<2-4 plain sentences>",
 "evidence": ["<short fact>", ...],
 "features_md": {"problem": "<one sentence>", "change": "<what to change, 1-3 sentences>",
                 "new_section": "<the full replacement markdown of that feature section, or empty>"}}
"""


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def aimed_events(world: Any, client: CloneClient, rows: dict[str, list[Any]], aim: str | int) -> list[dict[str, Any]]:
    """The world's processes, each restricted to the task's rows (or rows pointing at them), fired early.
    `aim` is a level from AIM, or a number of events per process."""
    out: list[dict[str, Any]] = []
    n_take, n_other, gap = (aim, aim, 3.0) if isinstance(aim, int) else AIM.get(aim, AIM["none"])
    if max(n_take, n_other) <= 0 or not rows:
        return out
    for proc in world.enabled():
        if proc["kind"] in ("talk", "cascade"):
            continue
        table = proc["table"]
        conds = []
        pk = client.primary_key(table)
        if table in rows and len(pk) == 1:
            conds.append(f"{ident(pk[0])} IN {in_list(rows[table])}")
        for fk in client.foreign_keys(table):
            if fk.ref_table in rows:
                conds.append(f"{ident(fk.column)} IN {in_list(rows[fk.ref_table])}")
        if not conds:
            continue
        p = copy.deepcopy(proc)
        p["name"] = proc["name"] + "@task"
        target = p.setdefault("target", {})
        target["where"] = f"({' OR '.join(conds)})" + (f" AND ({target['where']})" if target.get("where") else "")
        n = n_take if proc["kind"] in TAKING else n_other
        out += [{"t": round(1.0 + k * gap + 0.001 * len(out), 3), "id": f"{p['name']}#{k}", "proc": p}
                for k in range(n)]
    return out


class DirtySandbox(RuntimeError):
    """The clone's change log holds changes no run owns: the start state is not the data the task was written for."""


class LLMUnavailable(RuntimeError):
    """The agent's LLM did not answer (bad key, quota, outage): the run has no result, it is not a failure."""


def reward_breakdown(state: dict[str, Any]) -> dict[str, float | None]:
    """The run's labelled rewards, flat numbers as in Harbor's reward.json (None = not measured):
    reward       the grader's reward on the main attempt (world on, or the only attempt)
    success      1 when reward is 1.0
    criteria     the share of the grader's criteria that passed on the main attempt
    goal_static  the grader's reward when the same agent ran with the world off (static baseline)
    adapted      1 when the agent passed with the world on and off, 0 when only the static run passed
                 (the world beat it); None when the static run failed or did not run
    nop          control: the grader on the untouched start state; must be 0
    world_only   control: the grader after the world ran alone, nobody doing the task; must be 0
    controls_ok  1 when every control that ran stayed below 1
    gated_reward reward counted only when controls_ok (a required-pass gate), else 0
    fair (phase 2, see fairgrade.py; None when the world was off):
    neutral      the grader on the end state with the world's changes undone (the agent's own work)
    fair_reward  neutral (or reward when nothing was undone); None when the run is void
    void         1 when the world used up every option the task needed (the run says nothing about the agent)
    no_collateral 1 when the agent changed nothing outside the expected and side-effect tables
    met_world    1 when the world changed the task's rows before the agent's first write
    adapted_to_change 1/0: fair pass/fail when met_world; None otherwise
    variants (phase 4, events.py; absent otherwise):
    event_fired  1 when every task event fired in the main attempt (0: one could not, e.g. nothing to take)
    adapted_to_event 1/0: the fair (else raw) pass when the events fired; None otherwise
    tool_failures the number of the doer's calls that failed on purpose (noise)
    """
    after = (state.get("after") or {})
    reward = after.get("reward")
    crit = after.get("criteria") or []
    static = ((state.get("static") or {}).get("grade") or {}).get("reward")
    nop = (state.get("before") or {}).get("reward")
    world_only = (((state.get("controls") or {}).get("world_only") or {}).get("grade") or {}).get("reward")
    ran = [x for x in (nop, world_only) if x is not None]
    controls_ok = None if not ran else float(all(not stats.success(x) for x in ran))
    adapted = None
    if static is not None and stats.success(static) and reward is not None:
        adapted = float(stats.success(reward))
    out = {"reward": reward, "success": None if reward is None else float(stats.success(reward)),
           "criteria": (sum(1 for c in crit if c.get("passed")) / len(crit)) if crit else None,
           "goal_static": static, "adapted": adapted, "nop": nop, "world_only": world_only,
           "controls_ok": controls_ok,
           "gated_reward": None if reward is None else (reward if controls_ok != 0.0 else 0.0)}
    evs = state.get("task_events")
    if evs is not None:  # phase 4: a variant with task events
        fired = all(e.get("status") == "ok" for e in evs) and bool(evs)
        out["event_fired"] = float(fired)
        main = (state.get("fair") or {}).get("reward")
        main = reward if main is None and not (state.get("fair") or {}).get("void") else main
        out["adapted_to_event"] = None if not fired or main is None else float(stats.success(main))
    tf = state.get("tool_failures")
    if tf is not None:
        out["tool_failures"] = float(tf.get("failed") or 0)
    f = state.get("fair")
    if f:
        met = (f.get("met_world") or {}).get("met")
        out.update({"neutral": f.get("neutral"), "fair_reward": f.get("reward"), "void": float(bool(f.get("void"))),
                    "no_collateral": float(bool((f.get("collateral") or {}).get("ok"))),
                    "met_world": None if met is None else float(bool(met)),
                    "adapted_to_change": None if not met or f.get("void") or f.get("reward") is None
                    else float(stats.success(f.get("reward")))})
    return out


class TaskRun:
    def __init__(self, entry: CloneEntry, task: dict[str, Any], *, doer: str = "agent", world_on: bool = True,
                 aim: str = "light", busy: float = 6.0, seed: int | None = None, static_baseline: bool = True,
                 reply_in: tuple[float, float] | None = (3.0, 8.0), max_steps: int = 30, explain: bool = True,
                 controls: bool = False, control_seconds: float = 20.0, eval_id: str | None = None,
                 trial: int | None = None, time_policy: str = "wall", step_seconds: float = 10.0,
                 think_seconds: float = 5.0, fair: bool = True, oracle_path: str | Path | None = None,
                 allow_dirty: bool = False, log: Callable[[str], None] = lambda _m: None):
        self.entry, self.task = entry, task
        self.doer, self.world_on, self.aim, self.busy = doer, world_on, aim, busy
        self.seed = seed if seed is not None else int(time.time()) % 100000
        self.static_baseline = static_baseline and doer in ("agent", "oracle") and world_on
        self.oracle_path = Path(oracle_path) if oracle_path else None
        self.controls, self.control_seconds = controls, control_seconds
        # time policy (phase 2): wall = the world runs on real time beside the doer; paused = the world waits
        # while the model thinks and moves by each action's own time + think_seconds; step = each action moves it
        # exactly step_seconds (same seed + same actions = the same world log). A person always works on wall time.
        self.time_policy = time_policy if time_policy in ("wall", "paused", "step") else "wall"
        if doer == "human":
            self.time_policy = "wall"
        self.step_seconds, self.think_seconds = float(step_seconds), float(think_seconds)
        self.fair_on = fair
        self.allow_dirty = allow_dirty
        # a task variant (phase 4, events.py): task events that fire in every attempt, and noise
        self.task_events = events_mod.events_of(task)
        self.noise = events_mod.noise_of(task)
        if self.noise.get("busy") is not None:
            self.busy = busy = max(float(busy), float(self.noise["busy"]))
        if self.noise.get("aim") is not None:
            self.aim = aim = str(self.noise["aim"])
        self._calls = 0
        self._call_events: events_mod.CallEvents | None = None
        self._faults: events_mod.Faults | None = None
        self._driven: Engine | None = None
        self._changes: dict[str, list[Any]] = {}
        self.reply_in, self.max_steps, self.explain_on, self.log = reply_in, max_steps, explain, log
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        base = f"{stamp}-{entry.name}-{task['id'][:8]}"
        self.id, n = base, 1
        while (TASKRUNS / self.id).exists():  # an evaluation queues many runs of one task in the same second
            n += 1
            self.id = f"{base}-{n}"
        self.dir = TASKRUNS / self.id
        self.dir.mkdir(parents=True, exist_ok=True)
        self.grade_now = threading.Event()
        self.stop = threading.Event()
        self.engine: Engine | None = None
        self.state: dict[str, Any] = {
            "id": self.id, "clone": entry.name, "doer": doer, "world": world_on, "aim": aim, "busy": busy,
            "runs_on": getattr(entry, "runs_on", "mac"), "app_url": getattr(entry, "url", None),  # docker: dockerview.py
            "seed": self.seed, "static_baseline": self.static_baseline, "controls_on": controls,
            "control_seconds": control_seconds, "eval_id": eval_id, "trial": trial,
            "time_policy": self.time_policy, "step_seconds": self.step_seconds, "think_seconds": self.think_seconds,
            "fair_on": fair, "oracle_path": str(oracle_path) if oracle_path else None,
            "variant": {k: (task.get("variant") or {}).get(k) for k in ("kind", "base", "events", "noise")}
            if task.get("variant") else None,
            "status": "queued", "phase": "queued",
            "queued_at": _now(), "task": {k: task.get(k) for k in ("id", "source", "feature", "instructions",
                                                                   "starting_url", "category", "criteria", "dir")},
            "steps": [], "events": [], "task_runnable": (task.get("runnable") or {}).get("status"),
        }
        self.save()

    # ── bookkeeping ────────────────────────────────────────────────────────
    def save(self) -> None:
        tmp = self.dir / "run.json.tmp"
        tmp.write_text(json.dumps(self.state, indent=1, default=str))
        tmp.replace(self.dir / "run.json")

    def phase(self, status: str, phase: str) -> None:
        self.state.update(status=status, phase=phase)
        self.log(f"[{self.id}] {phase}")
        self.save()

    def _llm(self) -> LLMClient | None:
        cfg = load_config()
        return LLMClient(cfg, self.dir / "llm.jsonl") if cfg else None

    # ── the run ────────────────────────────────────────────────────────────
    def run(self) -> dict[str, Any]:
        """The whole run holds the clone's lock: another process's run waits, never interleaves."""
        from .registry import clone_lock

        self.phase("queued", "waiting for the clone (another run may be using it)")
        with clone_lock(self.entry.name):
            return self._run()

    def _run(self) -> dict[str, Any]:
        client = client_of(self.entry)
        marker = None
        try:
            self.state["started_at"] = _now()
            # a clean start: every run undoes and purges its own changes, so change-log rows here mean an earlier
            # undo failed (or someone changed the app); grading on top of them would grade the wrong state
            left = int(client.scalar("SELECT COUNT(*) FROM dbchangelog") or 0)
            if left and not self.allow_dirty:
                raise DirtySandbox(
                    f"the sandbox is not clean: {left} change-log rows were never undone (an earlier run's undo failed, "
                    f"or someone changed the app). Undo them (`wd reset {self.entry.name} --all`) or restore "
                    f"the sandbox's data, then run again.")
            marker = client.marker()
            self.state["start_marker"] = marker
            self.phase("running", "grading the start state")
            self.state["before"] = tasks_mod.grade(self.task, tasks_mod.fetch_state(client))
            self.state["passes_before"] = self.state["before"]["reward"] >= 1.0

            dynamic = self._attempt(client, marker, world_on=self.world_on, label="dynamic")
            self.state["after"] = dynamic["grade"]
            self.state["agent"] = dynamic.get("agent")
            self.state["changes"] = dynamic["changes"]
            self.state["impact"] = dynamic.get("impact")
            self.state["world_run_id"] = dynamic.get("world_run_id")
            if dynamic.get("task_events") is not None:
                self.state["task_events"] = dynamic["task_events"]
            if dynamic.get("tool_failures") is not None:
                self.state["tool_failures"] = dynamic["tool_failures"]
            if dynamic.get("world_summary"):
                self.state["world_summary"] = dynamic["world_summary"]
            if self.fair_on and self.world_on and dynamic["changes"]["world"] and not self.stop.is_set():
                self.phase("grading", "fair grade: undoing the world's changes to grade the agent's own work")
                try:
                    self.state["neutral"] = fairgrade.neutral_grade(
                        client, self.task, client.since(marker), tasks_mod.grade, tasks_mod.fetch_state,
                        (dynamic.get("agent") or {}).get("answer") or tasks_mod.DEFAULT_RESPONSE)
                except Exception as exc:
                    self.state["neutral"] = {"grade": None, "error": f"{type(exc).__name__}: {exc}"}

            if self.static_baseline and not self.stop.is_set():
                self.phase("running", "undoing, then the same agent with the world off (baseline)")
                self.state["undo_between"] = self._undo(client, marker)
                static = self._attempt(client, client.marker(), world_on=False, label="static")
                self.state["static"] = {"grade": static["grade"], "agent": static.get("agent"),
                                        "changes": static["changes"], "task_events": static.get("task_events"),
                                        "tool_failures": static.get("tool_failures")}
            self.state["controls"] = {"nop": {"grade": self.state["before"],
                                              "passes": stats.success(self.state["before"].get("reward"))}}
            if self.controls and self.world_on and not self.stop.is_set():
                self.phase("running", "control: undoing, then the world alone (nobody does the task)")
                self.state["undo_before_control"] = self._undo(client, marker)
                wo = self._attempt(client, client.marker(), world_on=True, label="world-only", doer="none")
                self.state["controls"]["world_only"] = {
                    "grade": wo["grade"], "changes": wo["changes"], "impact": wo.get("impact"),
                    "seconds": self.control_seconds, "world_run_id": wo.get("world_run_id"),
                    "passes": stats.success(wo["grade"].get("reward"))}
            if self.fair_on and self.world_on:
                self.state["fair"] = self._fair()
            self.state["verdict"] = self._verdict()
            self.state["reward"] = reward_breakdown(self.state)
            (self.dir / "reward.json").write_text(json.dumps(self.state["reward"], indent=1) + "\n")
            if self.explain_on and not self.stop.is_set():
                self.phase("running", "explaining the result")
                self.state["explanation"] = self.explain()
            self.state["status"] = "stopped" if self.stop.is_set() else "done"
        except Exception as exc:
            self.state.update(status="failed", error=f"{type(exc).__name__}: {exc}",
                              error_kind="llm" if isinstance(exc, LLMUnavailable) else "error",
                              traceback=traceback.format_exc(limit=6))
        finally:
            if self.engine is not None:
                self.stop.set()
            if marker is not None:
                try:
                    self.state["phase"] = "undoing every change since the start"
                    self.save()
                    self.state["undo"] = self._undo(client, marker)
                except Exception as exc:
                    self.state["undo_error"] = f"{type(exc).__name__}: {exc}"
            self.state["finished_at"] = _now()
            self.state["phase"] = self.state["status"]
            self.save()
        return self.state

    def _attempt(self, client: CloneClient, marker: int, *, world_on: bool, label: str,
                 doer: str | None = None) -> dict[str, Any]:
        """One attempt: world (maybe) + doer, then grade and collect changes. Does not undo.
        doer "none" (the world-only control): nobody acts; the world runs for control_seconds."""
        doer = doer or self.doer
        out: dict[str, Any] = {}
        thread = None
        world_stop = threading.Event()
        machine = doer in ("agent", "none", "oracle")
        # task events make an engine run even with the world off (only they fire then); with the world off they
        # always move on a step clock, so they land at the same call every time
        events_only = not world_on and bool(self.task_events)
        driven = machine and ((world_on and self.time_policy != "wall") or events_only)
        self._calls = 0
        self._faults = (events_mod.Faults(float(self.noise.get("tool_failures") or 0), f"{self.seed}:{self.task['id']}")
                        if self.noise.get("tool_failures") and doer in ("agent", "oracle") else None)
        if world_on or events_only:
            world = load_world(self.entry)
            self._call_events = events_mod.CallEvents(self.task_events, world) if machine else None
            timed = events_mod.scheduled(self.task_events, world, human=not machine)
            if world_on:
                self.phase("running", f"{label}: starting the world (fully dynamic, aim {self.aim})")
                rows = self.task.get("rows") or {}
                extra = aimed_events(world, client, rows, self.aim)
                cfg = load_config()
                writer = LLMWriter(world, LLMClient(cfg)) if cfg else None
            else:
                self.phase("running", f"{label}: the world is off; only the task's own events will fire")
                extra, writer = [], None
            self.engine = Engine(self.entry, world, client_of(self.entry), mode="live", seed=self.seed,
                                 busy=self.busy if world_on else 0.0, reply_in=self.reply_in, protect=False,
                                 extra=extra, impact_tasks=[self.task["id"]], llm=writer,
                                 label=f"task-{self.task['id'][:8]}", log=lambda _m: None, driven=driven,
                                 task_events=timed)
            out["world_run_id"] = self.engine.run_id
            self.state["aimed_events"] = len(extra)

            def on_event(rec: dict[str, Any]) -> None:
                self.state["events"].append({"at": rec["at"], "wall": _now(), "process": rec["process"],
                                             "status": rec["status"], "actor": rec["actor"],
                                             "target": rec.get("target"), "note": (rec.get("note") or "")[:160],
                                             "attempt": label})
            if driven:
                # the world moves only when this run moves its clock (time policy paused or step)
                eng = self.engine
                eng.begin(on_event)
                self._driven = eng
                if world_on and self.aim in ("heavy", "all"):
                    eng.advance_until(lambda: eng.extra_done >= len(extra) or self.stop.is_set(), step=1.0,
                                      limit=900.0)
                else:
                    eng.advance(2.0)
            else:
                thread = threading.Thread(target=self.engine.run, kwargs={
                    "should_stop": lambda: world_stop.is_set() or self.stop.is_set(), "on_event": on_event},
                    name=f"world-{self.id}", daemon=True)
                thread.start()
                # The aimed events fire from t=1s: the world moves first, like a busy app would. With heavy/all,
                # wait until they have all fired, so the doer meets the changed world.
                deadline = time.monotonic() + (240 if self.aim in ("heavy", "all") else 2.0)
                time.sleep(2.0)
                while world_on and self.aim in ("heavy", "all") and time.monotonic() < deadline \
                        and not self.stop.is_set() and self.engine.extra_done < len(extra):
                    time.sleep(0.5)
        try:
            if doer == "none":
                self.phase("running", f"{label}: the world runs alone for {self.control_seconds:g} s, nobody acts")
                # nobody makes calls, so a task event due "after n calls" fires after n steps' worth of time
                if driven:
                    moved = 0.0
                    while moved < self.control_seconds and not self.stop.is_set():
                        step = min(self.step_seconds if self.time_policy == "step" else 1.0,
                                   self.control_seconds - moved)
                        self._driven.advance(step)  # type: ignore[union-attr]
                        moved += step
                        if moved >= self.step_seconds * (self._calls + 1):
                            self._calls += 1
                            self._fire_call_events()
                else:
                    t0 = time.monotonic()
                    end = t0 + self.control_seconds
                    while time.monotonic() < end and not self.stop.is_set():
                        time.sleep(0.5)
                        if time.monotonic() - t0 >= self.step_seconds * (self._calls + 1):
                            self._calls += 1
                            self._fire_call_events()
            elif doer == "agent":
                out["agent"] = self._agent(client, label)
            elif doer == "oracle":
                out["agent"] = self._oracle(client, label)
            else:
                self.phase("waiting-for-person", f"{label}: waiting for you to do the task, then press Grade")
                while not self.grade_now.is_set() and not self.stop.is_set():
                    self.grade_now.wait(1.0)
                    self.save()
            if driven:
                self._driven.advance(2.0)  # type: ignore[union-attr]  # the last replies land
            else:
                time.sleep(2.0)  # let the last world events and replies land
        finally:
            world_stop.set()
            if thread is not None:
                thread.join(timeout=60)
            if driven and self._driven is not None:
                summ = self._driven.end()
                out["world_summary"] = {"policy": self.time_policy if world_on else "step (task events only)",
                                        "virtual_elapsed_s": summ.get("virtual_elapsed_s"),
                                        "events": summ.get("events"), "checksums": summ.get("checksums")}
                self._driven = None
            if self.engine is not None and self.task_events:
                out["task_events"] = [{k: r.get(k) for k in ("id", "t", "at", "status", "note", "target", "text")}
                                      for r in self.engine.event_records]
            if self._faults is not None:
                out["tool_failures"] = {"p": self._faults.p, "calls": self._faults.calls, "failed": self._faults.failed}
            self._call_events = None
        self.phase("grading", f"{label}: grading the end state")
        out["grade"] = tasks_mod.grade(self.task, tasks_mod.fetch_state(client),
                                       (out.get("agent") or {}).get("answer") or tasks_mod.DEFAULT_RESPONSE)
        changes = client.since(marker)
        self._changes[label] = changes
        with (self.dir / f"changes-{label}.jsonl").open("w") as fh:
            for c in changes:
                fh.write(json.dumps({"id": c.id, "table": c.table, "op": c.op, "rowid": c.rowid, "author": c.author,
                                     "old": c.old, "new": c.new}, default=str) + "\n")
        by = Counter((("event" if events_mod.is_event(c.author) else "world" if c.author.startswith("world:")
                       else "agent"), c.table, c.op) for c in changes)
        out["changes"] = {"agent": sum(n for (w, _t, _o), n in by.items() if w == "agent"),
                          "world": sum(n for (w, _t, _o), n in by.items() if w == "world"),
                          "event": sum(n for (w, _t, _o), n in by.items() if w == "event"),
                          "by_table": [{"who": w, "table": t, "op": o, "n": n} for (w, t, o), n in sorted(by.items())]}
        if self.engine is not None and world_on:
            rep = self.engine.impact.report() if self.engine.impact else {"tasks": {}}
            out["impact"] = rep["tasks"].get(self.task["id"]) or {"level": "untouched", "count": 0, "hits": []}
        self.engine = None
        return out

    def _agent(self, client: CloneClient, label: str) -> dict[str, Any]:
        llm = self._llm()
        if llm is None:
            raise RuntimeError("the API agent needs an LLM key (OPENAI_API_KEY in .env)")
        world = load_world(self.entry)
        self.phase("running", f"{label}: the agent is doing the task")
        product = self.entry.repo.replace("rl_", "").replace("_", " ").title()

        agent = ApiAgent(client, llm, product, clone_now(world.clock, self.entry).strftime("%A %B %d %Y, %H:%M"),
                         max_steps=self.max_steps, on_step=lambda st: self._record_step(label, st),
                         should_stop=self.stop.is_set, fault=self._fault)
        t0 = time.monotonic()
        res = agent.run(self.task.get("instructions") or self.task.get("simplified") or "",
                        self.task.get("starting_url"))
        if res["status"] == "llm-error":
            raise LLMUnavailable(f"the agent's LLM did not answer ({getattr(llm, 'last_error', None) or 'no answer'}); "
                                 "check the key in .env with `wd llm test`. This run has no result.")
        return {"status": res["status"], "answer": res["answer"], "steps": len(res["steps"]),
                "seconds": round(time.monotonic() - t0, 1)}

    def _record_step(self, label: str, s: dict[str, Any]) -> None:
        """One step of the doer (agent or oracle): recorded with its wall time, and under a driven time policy it
        moves the world (step: step_seconds per API call; paused: the call's own time + think_seconds)."""
        args = s.get("args") or {}
        world_s = None
        if self._driven is not None and s.get("tool") in ("call_api", "describe_endpoint"):
            if self.time_policy in ("step", "wall"):  # wall here: the world is off, task events on a step clock
                move = self.step_seconds if s.get("tool") == "call_api" else 0.0
            else:  # paused: the action's own time, plus a short human-like pause per action
                move = float(s.get("tool_s") or 0.0) + (self.think_seconds if s.get("tool") == "call_api" else 0.0)
            if move:
                self._driven.advance(move)
            world_s = round(self._driven.clock.elapsed, 3)
        if s.get("tool") == "call_api":
            self._calls += 1
            if self.doer == "oracle":  # full calls of a reference solution: a replay ("static oracle") needs them
                self.state.setdefault("calls", []).append({"attempt": label, **{k: args.get(k) for k in (
                    "method", "path", "query", "body")}})
            self._fire_call_events()
        self.state["steps"].append({"attempt": label, "n": s["n"], "at": s["at"], "tool": s["tool"],
                                    "call": f"{args.get('method', '')} {args.get('path', '')}".strip(),
                                    "status": (s.get("result") or {}).get("status"),
                                    "detail": json.dumps(args.get("body") or args.get("query") or
                                                         args.get("answer") or "", default=str)[:300],
                                    "result": str((s.get("result") or {}).get("body", ""))[:300],
                                    "world_s": world_s})
        self.save()

    def _fault(self) -> bool:
        """Noise: does the doer's next API call fail before it reaches the app? (seeded, see events.Faults)"""
        return self._faults.next_fails() if self._faults is not None else False

    def _fire_call_events(self) -> None:
        """Task events due after this many doer calls: fired now, before the doer's next call."""
        ce, eng = self._call_events, self.engine
        if ce is None or eng is None:
            return
        due = ce.due(self._calls)
        if not due:
            return
        want = len(eng.event_records) + len(due)
        for event_id, proc in due:
            eng.inject(proc, event_id)
        if self._driven is not None:
            self._driven.advance(0.0)
        else:  # the live world's own thread fires it within a tick; the doer waits for it
            end = time.monotonic() + 5.0
            while len(eng.event_records) < want and time.monotonic() < end:
                time.sleep(0.05)

    def _oracle(self, client: CloneClient, label: str) -> dict[str, Any]:
        """The task's reference solution does the task (a subprocess that reaches the API only through us)."""
        from . import oracles

        path = self.oracle_path or oracles.oracle_path(self.entry, self.task["id"])
        if not path.exists():
            raise RuntimeError("this task has no oracle yet (write one on the Oracles page, or `wd oracle write`)")
        source = path.read_text()
        self.state["oracle_sha256"] = oracles.hashlib.sha256(source.encode()).hexdigest()
        self.phase("running", f"{label}: the reference solution (oracle) is doing the task")
        res = oracles.run_source(client, source, on_call=lambda st: self._record_step(label, st),
                                 should_stop=self.stop.is_set, fault=self._fault)
        return {"status": res["status"], "answer": res["answer"], "steps": len(res["steps"]),
                "seconds": res["seconds"], "error": res.get("error"), "stderr": (res.get("stderr") or "")[-2000:]}

    def _undo(self, client: CloneClient, marker: int) -> dict[str, Any]:
        changes = client.since(marker)
        result = revert(client, changes)
        return {"changes": len(changes), "errors": list(getattr(result, "errors", []) or [])[:5]}

    def _fair(self) -> dict[str, Any]:
        """Fair grade of the main attempt (see fairgrade.py): neutral grade, void, collateral, met_world."""
        s = self.state
        raw = (s.get("after") or {}).get("reward")
        neutral = ((s.get("neutral") or {}).get("grade") or {}).get("reward")
        static = ((s.get("static") or {}).get("grade") or {}).get("reward")
        world = load_world(self.entry)
        kinds = {p["name"]: p["kind"] for p in world.enabled()}
        dyn_steps = [x for x in s.get("steps") or [] if x.get("attempt") == "dynamic"]
        until = dyn_steps[-1]["at"] if dyn_steps else None
        ex_all = fairgrade.exhausted(s.get("events") or [], kinds, "dynamic", until)
        ex = fairgrade.exhausted(s.get("events") or [], kinds, "dynamic", until, only=fairgrade.USE_UP)
        first = fairgrade.first_agent_write(s.get("steps") or [], "dynamic")
        met = fairgrade.met_world(s.get("impact"), s.get("events") or [], first, "dynamic",
                                  self._changes.get("dynamic"))
        expected: set[str] = set()
        try:
            md = feats.current(self.entry, self.task.get("root"))
            sec = feats.find(md[1], self.task.get("feature")) if md else None
            real = set(client_of(self.entry).tables())  # FEATURES.md lists may name columns too
            expected |= set((sec or {}).get("tables") or []) & real
        except Exception:
            pass
        if static is not None and stats.success(static):
            expected |= {c.table for c in self._changes.get("static", []) if fairgrade.is_agent(c)}
        allowed = set((world.overrides or {}).get("allowed_tables") or [])
        agent_changes = [c for c in self._changes.get("dynamic", []) if fairgrade.is_agent(c)]
        col = fairgrade.collateral(self.task, agent_changes, expected, allowed)
        v = fairgrade.verdict(raw, neutral, static, ex)
        return {**v, "raw": raw, "neutral": neutral, "static": static, "exhausted": ex, "ran_out": ex_all,
                "met_world": met,
                "collateral": col, "policy": self.time_policy}

    # ── judging ────────────────────────────────────────────────────────────
    def _verdict(self) -> str:
        s = self.state
        if s.get("task_runnable") == "data-mismatch":
            return "data-mismatch"
        after = (s.get("after") or {}).get("reward", 0.0)
        static = ((s.get("static") or {}).get("grade") or {}).get("reward")
        level = (s.get("impact") or {}).get("level", "untouched")
        if s.get("passes_before"):
            return "passes-before-acting"
        if ((s.get("controls") or {}).get("world_only") or {}).get("passes"):
            return "world-alone-passes"
        if after >= 1.0:
            return "passed" if level == "untouched" else "passed-despite-world"
        if static is not None and static >= 1.0:
            return "failed-because-of-world" if level != "untouched" else "failed-only-with-world"
        if static is not None:
            return "failed-even-without-world"
        return "failed" if level == "untouched" else "failed-world-touched-task"

    def explain(self) -> dict[str, Any] | None:
        s = self.state
        if (s.get("after") or {}).get("reward", 0.0) >= 1.0 and not s.get("passes_before") \
                and s.get("verdict") != "world-alone-passes":
            return {"verdict": "passed", "why": "The grader passed." + (
                " The world changed rows this task depends on, and the outcome still held." if
                (s.get("impact") or {}).get("level", "untouched") != "untouched" else ""), "features_md": None}
        llm = self._llm()
        if llm is None:
            return None
        md = feats.current(self.entry, self.task.get("root"))
        feature = feats.find(md[1], self.task.get("feature")) if md else None
        grader_src = Path(self.task["dir"], "grader.py").read_text()[:7000]
        steps = [f"{x['attempt']} #{x['n']} {x['tool']} {x['call']} -> {x['status']} {x['detail'][:120]}"
                 for x in s["steps"]][:60]
        hits = ((s.get("impact") or {}).get("hits") or [])[:15]
        user = json.dumps({
            "computed_verdict": s.get("verdict"),
            "task_instructions": self.task.get("instructions"),
            "grader_before_agent": s.get("before"), "grader_after_dynamic_run": s.get("after"),
            "grader_after_static_run_world_off": (s.get("static") or {}).get("grade"),
            "agent_final_answer": (s.get("agent") or {}).get("answer"), "agent_steps": steps,
            "world_changes_touching_this_task": hits, "impact_level": (s.get("impact") or {}).get("level"),
            "changes": s.get("changes"), "grader_py": grader_src,
            "control_world_alone_no_agent": ((s.get("controls") or {}).get("world_only") or {}).get("grade"),
            "features_md_section": feature["text"] if feature else None,
        }, default=str)[:24000]
        text = llm.complete(EXPLAIN_SYSTEM, user, purpose="explain", max_tokens=2000)
        try:
            import re as _re

            obj = json.loads(_re.search(r"\{.*\}", text or "", _re.S).group(0))
        except Exception:
            return {"verdict": s.get("verdict"), "why": "the explanation could not be parsed", "raw": (text or "")[:2000]}
        fm = obj.get("features_md") or {}
        if feature and md and fm.get("new_section"):
            new_md = feats.replace_section(md[1], feature, fm["new_section"])
            fm["feature"] = feature["title"]
            fm["source"] = md[0]
            fm["diff"] = feats.diff(md[1], new_md)
            (self.dir / "FEATURES.suggested.md").write_text(new_md)
        obj["features_md"] = fm or None
        return obj


# ── a queue per clone (used by the dashboard) ─────────────────────────────

class TaskQueue:
    """Runs queued task runs one at a time per clone (a clone has one database, so runs must not overlap)."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.queued: dict[str, list[TaskRun]] = {}
        self.current: dict[str, TaskRun] = {}
        self.workers: dict[str, threading.Thread] = {}
        self.runs: dict[str, TaskRun] = {}

    def submit(self, run: TaskRun) -> TaskRun:
        with self.lock:
            self.runs[run.id] = run
            self.queued.setdefault(run.entry.name, []).append(run)
            w = self.workers.get(run.entry.name)
            if w is None or not w.is_alive():
                w = threading.Thread(target=self._work, args=(run.entry.name,), daemon=True,
                                     name=f"tasks-{run.entry.name}")
                self.workers[run.entry.name] = w
                w.start()
        return run

    def _work(self, clone: str) -> None:
        while True:
            with self.lock:
                q = self.queued.get(clone) or []
                if not q:
                    self.current.pop(clone, None)
                    return
                run = q.pop(0)
                self.current[clone] = run
            if run.stop.is_set():
                run.state.update(status="stopped", phase=getattr(run, "skip_reason", None) or "removed from the queue")
                run.save()
                continue
            run.run()
            eid = run.state.get("eval_id")
            if run.state.get("error_kind") == "llm" and eid:
                # the LLM stopped answering: the evaluation's other queued runs would all fail the same way
                with self.lock:
                    for other in self.queued.get(clone) or []:
                        if other.state.get("eval_id") == eid:
                            other.skip_reason = "skipped: the LLM stopped answering (rerun it from the evaluation)"
                            other.stop.set()

    def cancel(self, run_id: str) -> bool:
        run = self.runs.get(run_id)
        if not run:
            return False
        run.stop.set()
        run.grade_now.set()
        return True

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return {"current": {k: v.id for k, v in self.current.items()},
                    "queued": {k: [r.id for r in v] for k, v in self.queued.items() if v}}


_RUN_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def load_runs(limit: int = 200) -> list[dict[str, Any]]:
    """The newest task runs' run.json (cached by mtime: evaluations make hundreds of runs)."""
    out = []
    for p in sorted(TASKRUNS.glob("*/run.json"), reverse=True)[:limit]:
        try:
            mtime = p.stat().st_mtime
            hit = _RUN_CACHE.get(str(p))
            if hit and hit[0] == mtime:
                out.append(hit[1])
                continue
            r = json.loads(p.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        _RUN_CACHE[str(p)] = (mtime, r)
        out.append(r)
    return out
