"""`wd world-serve`: the World Driver as a sidecar inside a task environment (Harbor export, phase 3).

Three services share a private network in an exported task (see harbor.py):
  app    the clone's backend, from its own image, on a network only the world can reach;
  world  this process: it runs the world against the app, and stands between the agent and the app;
  main   the agent's container (Harbor installs the agent there and runs the verifier there).

This process:
- waits for the app, takes the change-log marker, and starts the world with the task's seed, aim, busy and time
  policy (wall: real time beside the agent; paused / step: the world moves only when the agent acts, so a trial
  replays). The aimed events fire first, like in a TaskRun: the agent meets an already changed world.
- serves the agent on :8080 a pass-through proxy of the app's API. RL plumbing (SQL, state export, grading, change
  log, seed, reset) is blocked, as in the World Driver's own API agent. Each API call is recorded (it is the
  agent's step) and, under paused / step, moves the world's clock (step: step_seconds per call; paused: the call's
  own time + think_seconds).
- serves the verifier on :8790 (every route but /health needs the X-WD-Token the export put in tests/meta.json and
  in this container's environment; the agent sees neither):
    GET  /health   ready once the world has started (the compose healthcheck gates `main` on it)
    POST /finish   stop the world (the last events land), snapshot the changes
    GET  /state    the app's state, as the graders read it (/api/v2/state?scope=user, else /api/state)
    GET  /report   marker, the world's events, the agent's calls, the changes by author, the impact on the task
    POST /neutral  undo the world's changes the agent did not build on (fairgrade.neutral_grade, logged)
    POST /verdict  {raw, neutral, expected_tables} -> the fair verdict (fairgrade.verdict, collateral, met_world)
    POST /collect  {out}: all of the above as files for Harbor's separate verifier (`wd world-collect /evidence`,
                   run by Harbor in this container after the agent's container is stopped):
                   final_state.json, report.json, fair.json (void inputs, met_world, collateral), changes.jsonl
                   (the attempt's change-log rows) and, when the world changed something, neutral.json (with the
                   ids undone and kept) + neutral_state.json (the world's changes undone).
Nothing here needs an LLM; the world's text comes from the clone's own data and templates.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import hmac
import json
import os
import threading
import time
import traceback
from collections import Counter
from typing import Any

import aiohttp
from aiohttp import web

from . import events as events_mod
from . import fairgrade
from .agent import BLOCKED
from .client import Change
from .engine import Engine
from .registry import client_for, entry as registry_entry
from .world import load_world

HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
       "transfer-encoding", "upgrade", "host", "content-length", "content-encoding"}
NOT_STEPS = ("/api/openapi.json", "/api/docs", "/api/redoc")


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


class Sidecar:
    def __init__(self, clone: str, task_id: str, *, seed: int, aim: str, busy: float, policy: str,
                 step_seconds: float, think_seconds: float, token: str, wait_s: float = 300.0,
                 events: list[dict[str, Any]] | None = None, noise: dict[str, Any] | None = None,
                 rows: dict[str, list[Any]] | None = None):
        self.entry = registry_entry(clone)
        # a task variant (phase 4, events.py): its own events, and noise (tool failures, busier world)
        self.task_events = list(events or [])
        self.noise = dict(noise or {})
        if self.noise.get("busy") is not None:
            busy = max(float(busy), float(self.noise["busy"]))
        if self.noise.get("aim") is not None:
            aim = str(self.noise["aim"])
        self.faults = (events_mod.Faults(float(self.noise["tool_failures"]), f"{seed}:{task_id}")
                       if self.noise.get("tool_failures") else None)
        self.call_events: events_mod.CallEvents | None = None
        self.rows = rows
        self.client = client_for(clone)
        self.task_id, self.seed, self.aim, self.busy = task_id, seed, aim, busy
        self.policy = policy if policy in ("wall", "paused", "step") else "step"
        self.step_seconds, self.think_seconds = step_seconds, think_seconds
        self.token, self.wait_s = token, wait_s
        self.lock = threading.Lock()  # the engine and the undo are single-threaded
        self.events: list[dict[str, Any]] = []
        self.steps: list[dict[str, Any]] = []
        self.ready = False
        self.error: str | None = None
        self.engine: Engine | None = None
        self.marker: int | None = None
        self.summary: dict[str, Any] | None = None
        self.changes: list[Change] | None = None
        self.impact: dict[str, Any] | None = None
        self.neutral: dict[str, Any] | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.aimed = 0

    # ── the world ──────────────────────────────────────────────────────────
    def _on_event(self, rec: dict[str, Any]) -> None:
        self.events.append({"at": rec["at"], "wall": _now(), "process": rec["process"], "status": rec["status"],
                            "actor": rec["actor"], "target": rec.get("target"),
                            "note": (rec.get("note") or "")[:160], "attempt": "dynamic"})

    def start(self) -> None:
        try:
            deadline = time.monotonic() + self.wait_s
            while True:
                try:
                    if self.client.t.request("GET", "/api/openapi.json", timeout=10).status_code == 200:
                        break
                except Exception:
                    pass
                if time.monotonic() > deadline:
                    raise RuntimeError(f"the app did not answer within {self.wait_s:g} s")
                time.sleep(1.0)
            from .taskrun import aimed_events

            world = load_world(self.entry)
            prot_path = self.entry.dir / "protected.json"
            prot = json.loads(prot_path.read_text()) if prot_path.exists() else {}
            rows = self.rows if self.rows is not None else \
                ((prot.get("tasks") or {}).get(self.task_id) or {}).get("rows") or {}
            extra = aimed_events(world, self.client, rows, self.aim) if self.aim != "none" else []
            self.aimed = len(extra)
            self.marker = self.client.marker()
            driven = self.policy != "wall"
            self.call_events = events_mod.CallEvents(self.task_events, world)
            self.engine = eng = Engine(self.entry, world, self.client, mode="live", seed=self.seed, busy=self.busy,
                                       reply_in=(3.0, 8.0), protect=False, extra=extra, impact_tasks=[self.task_id],
                                       llm=None, label=f"harbor-{self.task_id[:8]}", log=lambda _m: None,
                                       driven=driven, task_events=events_mod.scheduled(self.task_events, world))
            if driven:
                with self.lock:
                    eng.begin(self._on_event)
                    if self.aim in ("heavy", "all"):
                        eng.advance_until(lambda: eng.extra_done >= len(extra), step=1.0, limit=900.0)
                    else:
                        eng.advance(2.0)
            else:
                self._thread = threading.Thread(target=eng.run, kwargs={
                    "should_stop": self._stop.is_set, "on_event": self._on_event}, daemon=True, name="world")
                self._thread.start()
                end = time.monotonic() + (240 if self.aim in ("heavy", "all") else 2.0)
                time.sleep(2.0)
                while self.aim in ("heavy", "all") and time.monotonic() < end and eng.extra_done < len(extra):
                    time.sleep(0.5)
            self.ready = True
        except Exception as exc:
            self.error = f"{type(exc).__name__}: {exc}"
            traceback.print_exc()

    def step(self, method: str, path: str, status: int, tool_s: float, body: bytes) -> None:
        """Record one agent API call; under a driven policy move the world by it."""
        world_s = None
        wait_for = None
        with self.lock:
            eng = self.engine
            if eng is not None and eng.driven and self.summary is None:
                move = self.step_seconds if self.policy == "step" else tool_s + self.think_seconds
                eng.advance(move)
                world_s = round(eng.clock.elapsed, 3)
            if eng is not None and self.call_events is not None and self.summary is None:
                calls = sum(1 for s in self.steps) + 1
                due = self.call_events.due(calls)
                if due:
                    wait_for = len(eng.event_records) + len(due)
                    for event_id, proc in due:
                        eng.inject(proc, event_id)
                    if eng.driven:
                        eng.advance(0.0)
        if wait_for is not None and self.engine is not None and not self.engine.driven:
            end = time.monotonic() + 5.0  # the live world's thread fires it within a tick
            while len(self.engine.event_records) < wait_for and time.monotonic() < end:
                time.sleep(0.05)
        detail = body[:300].decode("utf-8", "replace") if body else ""
        self.steps.append({"attempt": "dynamic", "n": len(self.steps) + 1, "at": _now(), "tool": "call_api",
                           "call": f"{method} {path}", "status": status, "detail": detail, "world_s": world_s,
                           "tool_s": round(tool_s, 3)})

    def finish(self) -> dict[str, Any]:
        with self.lock:
            if self.summary is not None:
                return self.summary
            eng = self.engine
            if eng is None:
                raise RuntimeError(self.error or "the world never started")
            if eng.driven:
                eng.advance(2.0)  # the last replies land
                summ = eng.end()
            else:
                time.sleep(2.0)
                self._stop.set()
                if self._thread is not None:
                    self._thread.join(timeout=60)
                summ = eng.end()
            self.changes = self.client.since(self.marker or 0)
            rep = eng.impact.report() if eng.impact else {"tasks": {}}
            self.impact = rep["tasks"].get(self.task_id) or {"level": "untouched", "count": 0, "hits": []}
            self.summary = {"policy": self.policy, "virtual_elapsed_s": summ.get("virtual_elapsed_s"),
                            "events": summ.get("events"), "checksums": summ.get("checksums"),
                            "world_run_id": eng.run_id, "task_events": summ.get("task_events"),
                            "tool_failures": None if self.faults is None else
                            {"p": self.faults.p, "calls": self.faults.calls, "failed": self.faults.failed}}
            return self.summary

    def report(self) -> dict[str, Any]:
        changes = self.changes if self.changes is not None else self.client.since(self.marker or 0)
        by = Counter((("world" if fairgrade.is_world(c) else "event" if events_mod.is_event(c.author) else "agent"),
                      c.table, c.op) for c in changes)
        return {"marker": self.marker, "seed": self.seed, "aim": self.aim, "busy": self.busy, "policy": self.policy,
                "aimed_events": self.aimed, "finished": self.summary is not None, "summary": self.summary,
                "events": self.events, "steps": self.steps, "impact": self.impact,
                "task_events": (self.summary or {}).get("task_events"),
                "tool_failures": (self.summary or {}).get("tool_failures"),
                "changes": {"agent": sum(n for (w, _t, _o), n in by.items() if w == "agent"),
                            "world": sum(n for (w, _t, _o), n in by.items() if w == "world"),
                            "event": sum(n for (w, _t, _o), n in by.items() if w == "event"),
                            "by_table": [{"who": w, "table": t, "op": o, "n": n}
                                         for (w, t, o), n in sorted(by.items())]},
                "neutral": self.neutral}

    def undo_world(self) -> dict[str, Any]:
        self.finish()
        with self.lock:
            if self.neutral is None:
                res = fairgrade.neutral_grade(self.client, {"id": self.task_id}, self.changes or [],
                                              lambda *_a: None, lambda _c: b"", "")
                self.neutral = {k: res.get(k) for k in ("undone", "skipped", "kept", "errors", "note",
                                                        "undone_ids", "kept_ids")}
            return self.neutral

    def verdict(self, raw: float | None, neutral: float | None, expected: list[str], task_tables: list[str]
                ) -> dict[str, Any]:
        self.finish()
        world = load_world(self.entry)
        kinds = {p["name"]: p["kind"] for p in world.enabled()}
        until = self.steps[-1]["at"] if self.steps else None
        ex_all = fairgrade.exhausted(self.events, kinds, "dynamic", until)
        ex = fairgrade.exhausted(self.events, kinds, "dynamic", until, only=fairgrade.USE_UP)
        first = fairgrade.first_agent_write(self.steps, "dynamic")
        met = fairgrade.met_world(self.impact, self.events, first, "dynamic", self.changes)
        agent_changes = [c for c in self.changes or [] if fairgrade.is_agent(c)]
        allowed = set((world.overrides or {}).get("allowed_tables") or [])
        col = fairgrade.collateral({"tables": task_tables}, agent_changes, set(expected), allowed)
        v = fairgrade.verdict(raw, neutral, None, ex)
        return {**v, "raw": raw, "neutral": neutral, "static": None, "exhausted": ex, "ran_out": ex_all,
                "met_world": met, "collateral": col, "policy": self.policy,
                "agent_calls": len(self.steps), "world_events": len(self.events)}

    def fair_inputs(self, expected: list[str], task_tables: list[str]) -> dict[str, Any]:
        """Everything of the fair verdict that does not need the grader: which aimed taking processes ran out
        while the agent worked, met_world and collateral. The verifier adds the grades (fairgrade.verdict)."""
        self.finish()
        world = load_world(self.entry)
        kinds = {p["name"]: p["kind"] for p in world.enabled()}
        until = self.steps[-1]["at"] if self.steps else None
        first = fairgrade.first_agent_write(self.steps, "dynamic")
        agent_changes = [c for c in self.changes or [] if fairgrade.is_agent(c)]
        allowed = set((world.overrides or {}).get("allowed_tables") or [])
        return {"exhausted": fairgrade.exhausted(self.events, kinds, "dynamic", until, only=fairgrade.USE_UP),
                "ran_out": fairgrade.exhausted(self.events, kinds, "dynamic", until),
                "met_world": fairgrade.met_world(self.impact, self.events, first, "dynamic", self.changes),
                "collateral": fairgrade.collateral({"tables": task_tables}, agent_changes, set(expected), allowed),
                "policy": self.policy, "agent_calls": len(self.steps), "world_events": len(self.events)}

    def collect(self, out: str, expected: list[str], task_tables: list[str]) -> dict[str, Any]:
        """Write the evidence for a separate verifier into `out` (this container's own filesystem)."""
        from pathlib import Path

        d = Path(out)
        d.mkdir(parents=True, exist_ok=True)
        self.finish()
        status, content = self.state()
        if status != 200:
            raise RuntimeError(f"the app's state endpoint answered {status}")
        (d / "final_state.json").write_bytes(content)
        report = self.report()
        (d / "report.json").write_text(json.dumps(report, default=str))
        (d / "fair.json").write_text(json.dumps(self.fair_inputs(expected, task_tables), default=str))
        # the attempt's change-log rows (the app's own dbchangelog, world and agent), shown by the dashboard
        with (d / "changes.jsonl").open("w") as fh:
            for c in self.changes or []:
                fh.write(json.dumps({"id": c.id, "table": c.table, "op": c.op, "rowid": c.rowid, "author": c.author,
                                     "old": c.old, "new": c.new}, default=str) + "\n")
        written = ["final_state.json", "report.json", "fair.json", "changes.jsonl"]
        if report["changes"]["world"]:
            neutral = self.undo_world()
            (d / "neutral.json").write_text(json.dumps(neutral, default=str))
            written.append("neutral.json")
            if neutral.get("undone"):
                status, content = self.state()
                if status != 200:
                    raise RuntimeError(f"the app's state endpoint answered {status} after the undo")
                (d / "neutral_state.json").write_bytes(content)
                written.append("neutral_state.json")
        return {"out": str(d), "files": written, "world_changes": report["changes"]["world"],
                "agent_changes": report["changes"]["agent"]}

    def state(self) -> tuple[int, bytes]:
        r = self.client.t.request("GET", "/api/v2/state", params={"scope": "user"}, timeout=180)
        if r.status_code == 404:
            r = self.client.t.request("GET", "/api/state", timeout=180)
        return r.status_code, r.content


# ── the two servers ──────────────────────────────────────────────────────────

def build_apps(side: Sidecar, upstream: str) -> tuple[web.Application, web.Application]:
    session: dict[str, aiohttp.ClientSession] = {}

    async def _session() -> aiohttp.ClientSession:
        s = session.get("s")
        if s is None or s.closed:
            s = session["s"] = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=300))
        return s

    async def proxy(request: web.Request) -> web.StreamResponse:
        path = request.path
        if path.startswith("/api") and BLOCKED.match(path):
            return web.json_response({"detail": "this endpoint is not available to you"}, status=403)
        body = await request.read()
        is_step = path.startswith("/api") and not path.startswith(NOT_STEPS)
        if is_step and side.faults is not None and side.faults.next_fails():  # noise: fails before the app
            sent = body or (request.query_string.encode() if request.query_string else b"")
            await asyncio.get_running_loop().run_in_executor(
                None, side.step, request.method, path, events_mod.FAULT_STATUS, 0.0, sent)
            return web.json_response(events_mod.FAULT_BODY, status=events_mod.FAULT_STATUS,
                                     headers={"Retry-After": "1"})
        headers = {k: v for k, v in request.headers.items() if k.lower() not in HOP}
        t0 = time.monotonic()
        s = await _session()
        async with s.request(request.method, upstream + request.path_qs, headers=headers, data=body or None,
                             allow_redirects=False) as r:
            data = await r.read()
            out_headers = {k: v for k, v in r.headers.items() if k.lower() not in HOP}
            status = r.status
        tool_s = time.monotonic() - t0
        if is_step:
            sent = body or (request.query_string.encode() if request.query_string else b"")
            await asyncio.get_running_loop().run_in_executor(
                None, side.step, request.method, path, status, tool_s, sent)
        return web.Response(body=data, status=status, headers=out_headers)

    def _authorized(request: web.Request) -> bool:
        return hmac.compare_digest(request.headers.get("X-WD-Token", ""), side.token)

    async def health(_request: web.Request) -> web.Response:
        if side.error:
            return web.json_response({"ready": False, "error": side.error}, status=500)
        return web.json_response({"ready": side.ready}, status=200 if side.ready else 503)

    def guarded(fn: Any) -> Any:
        async def handler(request: web.Request) -> web.StreamResponse:
            if not _authorized(request):
                return web.json_response({"detail": "not found"}, status=404)
            try:
                return await fn(request)
            except Exception as exc:
                return web.json_response({"error": f"{type(exc).__name__}: {exc}",
                                          "traceback": traceback.format_exc(limit=5)}, status=500)
        return handler

    loop_run = lambda fn, *a: asyncio.get_running_loop().run_in_executor(None, fn, *a)  # noqa: E731

    async def finish(_r: web.Request) -> web.Response:
        return web.json_response(await loop_run(side.finish))

    async def state(_r: web.Request) -> web.Response:
        status, content = await loop_run(side.state)
        return web.Response(body=content, status=status, content_type="application/json")

    async def report(_r: web.Request) -> web.Response:
        return web.json_response(json.loads(json.dumps(await loop_run(side.report), default=str)))

    async def neutral(_r: web.Request) -> web.Response:
        return web.json_response(json.loads(json.dumps(await loop_run(side.undo_world), default=str)))

    async def verdict(request: web.Request) -> web.Response:
        b = await request.json()
        res = await loop_run(side.verdict, b.get("raw"), b.get("neutral"), list(b.get("expected_tables") or []),
                             list(b.get("task_tables") or []))
        return web.json_response(json.loads(json.dumps(res, default=str)))

    async def collect(request: web.Request) -> web.Response:
        b = await request.json()
        res = await loop_run(side.collect, str(b.get("out") or "/evidence"), list(b.get("expected_tables") or []),
                             list(b.get("task_tables") or []))
        return web.json_response(res)

    agent_app = web.Application(client_max_size=64 * 1024 * 1024)
    agent_app.router.add_route("*", "/{tail:.*}", proxy)
    control = web.Application()
    control.router.add_get("/health", health)
    control.router.add_post("/finish", guarded(finish))
    control.router.add_get("/state", guarded(state))
    control.router.add_get("/report", guarded(report))
    control.router.add_post("/neutral", guarded(neutral))
    control.router.add_post("/verdict", guarded(verdict))
    control.router.add_post("/collect", guarded(collect))
    return agent_app, control


def serve(clone: str, task_id: str, *, seed: int, aim: str, busy: float, policy: str, step_seconds: float,
          think_seconds: float, token: str, proxy_port: int = 8080, control_port: int = 8790,
          events: list[dict[str, Any]] | None = None, noise: dict[str, Any] | None = None,
          rows: dict[str, list[Any]] | None = None) -> None:
    side = Sidecar(clone, task_id, seed=seed, aim=aim, busy=busy, policy=policy, step_seconds=step_seconds,
                   think_seconds=think_seconds, token=token, events=events, noise=noise, rows=rows)
    threading.Thread(target=side.start, daemon=True, name="world-start").start()
    agent_app, control = build_apps(side, side.entry.url)

    async def main() -> None:
        runners = []
        for app, port in ((agent_app, proxy_port), (control, control_port)):
            runner = web.AppRunner(app, access_log=None)
            await runner.setup()
            await web.TCPSite(runner, "0.0.0.0", port).start()
            runners.append(runner)
        print(f"world sidecar: {clone} task {task_id[:8]} seed {seed} aim {aim} policy {policy}; agent proxy "
              f":{proxy_port} -> {side.entry.url}, control :{control_port}", flush=True)
        while True:
            await asyncio.sleep(3600)

    asyncio.run(main())


def collect_cli(out: str) -> dict[str, Any]:
    """`wd world-collect <dir>`: ask this container's running sidecar to write the verifier's evidence."""
    import urllib.request

    e = os.environ
    body = json.dumps({"out": out, "expected_tables": json.loads(e.get("WD_EXPECTED_TABLES") or "[]"),
                       "task_tables": json.loads(e.get("WD_TASK_TABLES") or "[]")}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{e.get('WD_CONTROL_PORT', '8790')}/collect", data=body,
                                 method="POST", headers={"X-WD-Token": e["WD_TOKEN"],
                                                         "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.loads(r.read())


def from_env() -> dict[str, Any]:
    """The sidecar's settings from its container environment (written by `wd export harbor`)."""
    e = os.environ
    return {"clone": e["WD_CLONE"], "task_id": e["WD_TASK_ID"], "seed": int(e.get("WD_SEED", "1000")),
            "aim": e.get("WD_AIM", "light"), "busy": float(e.get("WD_BUSY", "6")),
            "policy": e.get("WD_TIME_POLICY", "step"), "step_seconds": float(e.get("WD_STEP_SECONDS", "10")),
            "think_seconds": float(e.get("WD_THINK_SECONDS", "5")), "token": e["WD_TOKEN"],
            "events": json.loads(e.get("WD_EVENTS") or "[]"), "noise": json.loads(e.get("WD_NOISE") or "{}"),
            "rows": json.loads(e["WD_TASK_ROWS"]) if e.get("WD_TASK_ROWS") else None}
