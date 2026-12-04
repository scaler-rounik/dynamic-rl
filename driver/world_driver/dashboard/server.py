"""`wd dashboard`: a local web dashboard for everything the World Driver does. Everything stays on this machine.

Serves a single-page app (static/) and a JSON API (see API.md). It manages, as child processes it can stop:
sandboxes (scripts/sandbox.sh), live worlds (`wd run`), and live-update proxies (`wd proxy`); runs jobs (wd init,
wd check, task sync, task generation) with their logs; and queues task runs (one at a time per clone).
It never stops a process it did not start.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import functools
import json
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
import traceback
import uuid
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable

import httpx
import yaml
from aiohttp import web

from .. import datasets as datasets_mod
from .. import dockerview as docker_mod
from .. import evals as evals_mod
from .. import features as feats
from .. import harbor as harbor_mod
from .. import oracles as oracles_mod
from .. import review as review_mod
from .. import variants as variants_mod
from .. import metrics as metrics_mod
from .. import tasks as tasks_mod
from .. import changelog_view as cv
from ..registry import CLONES_DIR, ROOT, RUNS_DIR, CloneEntry, client_for, client_of, load_env, load_registry
from ..taskrun import TaskQueue, TaskRun, load_runs, TASKRUNS

STATIC = Path(__file__).parent / "static"
STATE = ROOT / "state"
REPOS = (ROOT / ".." / "dynamic-rl").resolve()
WD = str(ROOT / ".venv" / "bin" / "wd")


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.2)
        return s.connect_ex(("127.0.0.1", port)) != 0


# ── managed child processes ─────────────────────────────────────────────────

class Procs:
    """Sandboxes, worlds and proxies started from the dashboard (state/procs.json survives a restart)."""

    def __init__(self) -> None:
        self.path = STATE / "procs.json"
        self.lock = threading.Lock()
        self.items: dict[str, dict[str, Any]] = json.loads(self.path.read_text()) if self.path.exists() else {}

    def _save(self) -> None:
        STATE.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.items, indent=1))

    @staticmethod
    def alive(p: dict[str, Any]) -> bool:
        try:
            pid = int(p["pid"])
        except (ValueError, KeyError):
            return False
        try:  # reap our own exited children (else they linger as zombies and look alive)
            if os.waitpid(pid, os.WNOHANG)[0] == pid:
                return False
        except ChildProcessError:
            pass
        except OSError:
            pass
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False

    def start(self, kind: str, clone: str, cmd: list[str], env: dict[str, str] | None = None,
              ports: dict[str, int] | None = None) -> dict[str, Any]:
        pid_id = f"{kind}:{clone}"
        with self.lock:
            cur = self.items.get(pid_id)
            if cur and self.alive(cur):
                return cur
            log = STATE / "logs" / f"{kind}-{clone}-{dt.datetime.now().strftime('%Y%m%d-%H%M%S')}.log"
            log.parent.mkdir(parents=True, exist_ok=True)
            fh = log.open("w")
            proc = subprocess.Popen(cmd, cwd=str(ROOT), env={**os.environ, **(env or {})}, stdout=fh,
                                    stderr=subprocess.STDOUT, start_new_session=True)
            item = {"id": pid_id, "kind": kind, "clone": clone, "pid": proc.pid, "pgid": os.getpgid(proc.pid),
                    "cmd": cmd, "log": str(log), "started": _now(), "ports": ports or {}}
            self.items[pid_id] = item
            self._save()
            return item

    def stop(self, pid_id: str) -> bool:
        with self.lock:
            item = self.items.get(pid_id)
        if not item or not self.alive(item):
            return False
        try:
            os.killpg(int(item["pgid"]), signal.SIGTERM)
        except OSError:
            pass
        for _ in range(40):
            if not self.alive(item):
                break
            time.sleep(0.25)
        if self.alive(item):
            try:
                os.killpg(int(item["pgid"]), signal.SIGKILL)
            except OSError:
                pass
        return True

    def get(self, kind: str, clone: str) -> dict[str, Any] | None:
        item = self.items.get(f"{kind}:{clone}")
        if item:
            item = {**item, "alive": self.alive(item)}
        return item

    def snapshot(self) -> list[dict[str, Any]]:
        return [{**v, "alive": self.alive(v)} for v in self.items.values()]


# ── background jobs with logs ────────────────────────────────────────────────

class Jobs:
    def __init__(self) -> None:
        self.items: dict[str, dict[str, Any]] = {}
        self.lock = threading.Lock()

    def start(self, title: str, clone: str | None, fn: Callable[[Callable[[str], None]], Any]) -> dict[str, Any]:
        job_id = dt.datetime.now().strftime("%H%M%S") + "-" + uuid.uuid4().hex[:6]
        job = {"id": job_id, "title": title, "clone": clone, "status": "running", "started": _now(), "log": [],
               "result": None}
        with self.lock:
            self.items[job_id] = job

        def log(line: str) -> None:
            job["log"].append(line.rstrip()[:2000])
            del job["log"][:-800]

        def main() -> None:
            try:
                job["result"] = fn(log)
                job["status"] = "done"
            except Exception as exc:
                job["status"] = "failed"
                log(f"{type(exc).__name__}: {exc}")
                log(traceback.format_exc(limit=4))
            job["finished"] = _now()
        threading.Thread(target=main, daemon=True, name=f"job-{job_id}").start()
        return job

    def run_cmd(self, cmd: list[str], log: Callable[[str], None], env: dict[str, str] | None = None) -> int:
        log("$ " + " ".join(cmd))
        proc = subprocess.Popen(cmd, cwd=str(ROOT), env={**os.environ, **(env or {})}, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True)
        for line in proc.stdout:  # type: ignore[union-attr]
            log(line)
        code = proc.wait()
        if code != 0:
            raise RuntimeError(f"{cmd[1] if len(cmd) > 1 else cmd[0]} exited with {code}")
        return code

    def list(self) -> list[dict[str, Any]]:
        with self.lock:
            return [{k: v for k, v in j.items() if k != "log"} | {"last": (j["log"] or [""])[-1]}
                    for j in sorted(self.items.values(), key=lambda j: j["started"], reverse=True)]


# ── the app ─────────────────────────────────────────────────────────────────

def blocking(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Run a sync handler in a thread; JSON-encode its result; errors become {"error": ...} with status 400/500."""

    @functools.wraps(fn)
    async def handler(self: "Dashboard", request: web.Request) -> web.StreamResponse:
        body = None
        if request.can_read_body:
            try:
                body = await request.json()
            except (json.JSONDecodeError, ValueError):
                body = None
        try:
            result = await asyncio.get_running_loop().run_in_executor(None, lambda: fn(self, request, body or {}))
        except (KeyError, ValueError, FileNotFoundError) as exc:
            msg = exc.args[0] if isinstance(exc, KeyError) and exc.args else str(exc)
            return web.json_response({"error": str(msg)}, status=400)
        except Exception as exc:
            return web.json_response({"error": f"{type(exc).__name__}: {exc}",
                                      "traceback": traceback.format_exc(limit=5)}, status=500)
        if isinstance(result, web.StreamResponse):
            return result
        return web.Response(text=json.dumps(result, default=str), content_type="application/json",
                            headers={"Cache-Control": "no-store"})
    return handler


class Dashboard:
    def __init__(self) -> None:
        load_env()
        self.procs = Procs()
        self.jobs = Jobs()
        self.queue = TaskQueue()
        self.harbor_ops: dict[str, dict[str, Any]] = {}
        self.ops: dict[str, dict[str, Any]] = {}  # phase 4 background operations (variants, audits, datasets)
        self._docker: tuple[float, bool] = (0.0, False)
        self._reach: dict[str, tuple[float, bool]] = {}
        self._cache: dict[str, tuple[float, Any]] = {}
        self._mark_interrupted()

    def cached(self, key: str, ttl: float, fn: Callable[[], Any]) -> Any:
        hit = self._cache.get(key)
        if hit and time.monotonic() - hit[0] < ttl:
            return hit[1]
        value = fn()
        self._cache[key] = (time.monotonic(), value)
        return value

    def _mark_interrupted(self) -> None:
        """Runs left active by an earlier dashboard process can no longer finish: say so (and how to clean up)."""
        for p in TASKRUNS.glob("*/run.json"):
            try:
                r = json.loads(p.read_text())
            except json.JSONDecodeError:
                continue
            if r.get("status") in ("queued", "running", "waiting-for-person", "grading"):
                was = r.get("status")
                r.update(status="interrupted", phase="interrupted: the dashboard stopped during this run",
                         error=f"the dashboard stopped while the run was {was}; changes since change-log id "
                               f"{r.get('start_marker')} may not have been undone (wd reset {r.get('clone')} undoes "
                               "the world's; agent changes need wd reset --all on the world run)")
                p.write_text(json.dumps(r, indent=1, default=str))

    # helpers
    def registry(self) -> dict[str, CloneEntry]:
        return load_registry()

    def docker_all(self) -> dict[str, dict[str, dict[str, Any]]]:
        """Every Docker-view container, by clone and role (one docker call, cached 3 s)."""
        return self.cached("docker:containers", 3, docker_mod.containers)

    def live_world(self, e: CloneEntry) -> str | None:
        """What live world (if any) acts on this copy of the clone now (a task run, evaluation or oracle run starts
        its own). The Mac copy and the Docker copy are separate apps, so each has its own live world."""
        if e.runs_on == "docker":
            if ((self.docker_all().get(e.name) or {}).get("world") or {}).get("running"):
                return "a live world in Docker"
            return None
        w = self.procs.get("world", e.name)
        if w and w.get("alive"):
            return "a live world"
        return None

    def on_copy(self, e: CloneEntry, runs_on: str | None) -> CloneEntry:
        """The clone as reached on the chosen copy: the Mac copy (clones.yaml url, the default) or its Docker copy."""
        if (runs_on or "mac") == "mac":
            return e
        if runs_on != "docker":
            raise ValueError("runs_on must be mac or docker")
        self._cache.pop("docker:containers", None)
        try:
            return docker_mod.docker_entry(e)
        except RuntimeError as exc:
            raise ValueError(str(exc)) from exc

    def entry(self, name: str) -> CloneEntry:
        reg = self.registry()
        if name not in reg:
            raise KeyError(f"{name} is not registered")
        return reg[name]

    def reachable(self, url: str) -> bool:
        hit = self._reach.get(url)
        if hit and time.monotonic() - hit[0] < (5 if hit[1] else 1):  # "down" is re-checked soon (a sandbox starting)
            return hit[1]
        try:
            ok = httpx.get(url.rstrip("/") + "/api/openapi.json", timeout=1.5).status_code == 200
        except httpx.HTTPError:
            ok = False
        self._reach[url] = (time.monotonic(), ok)
        return ok

    def web_status(self, entry: CloneEntry, web_port: int | None) -> dict[str, Any] | None:
        """Does the web page itself work? The API can answer while the page fails to build (a Next dev build
        error is a 500 page carrying the message). Cached 10 s; a slow first compile reads as "compiling"."""
        if web_port is None:
            return None

        def probe() -> dict[str, Any]:
            try:
                r = httpx.get(entry.url.rstrip("/") + "/", timeout=8, follow_redirects=True)
            except httpx.TimeoutException:
                return {"status": "compiling", "message": "the page did not answer within 8 s (first compile?)"}
            except httpx.HTTPError:
                return {"status": "down", "message": f"nothing answers on {entry.url}"}
            if r.status_code < 400:
                return {"status": "ok", "http": r.status_code}
            m = re.search(r"(Module not found[^<\"]{0,200}|Failed to compile[^<\"]{0,200}|Build Error[^<\"]{0,200})",
                          r.text)
            msg = m.group(1).replace("\\n", " ").replace("\\u003e", ">") if m else r.text[:200]
            return {"status": "build-error" if m else "error", "http": r.status_code, "message": msg[:240]}
        return self.cached(f"web:{entry.name}", 10, probe)

    @staticmethod
    def ports(entry: CloneEntry) -> tuple[int, int | None]:
        """(api port, web port). An entry whose url is an 8xxx port is a backend-only sandbox (no web)."""
        port = int(re.search(r":(\d+)", entry.url).group(1))  # type: ignore[union-attr]
        if 8000 <= port < 9000:
            return port, None
        return port + 5000, port

    def world_info(self, entry: CloneEntry) -> dict[str, Any]:
        path = CLONES_DIR / entry.name / "world.yaml"
        if not path.exists():
            return {"initialised": False}
        raw = yaml.safe_load(path.read_text()) or {}
        gen = raw.get("generated") or {}
        procs = gen.get("processes") or []
        ready = CLONES_DIR / entry.name / "readiness.json"
        rd = json.loads(ready.read_text()) if ready.exists() else None
        checks = rd.get("results") if isinstance(rd, dict) else None
        over = ((raw.get("overrides") or {}).get("processes") or {})

        def on(p: dict[str, Any]) -> Any:  # the effective state: a person's override wins over what init generated
            o = over.get(p["name"]) or {}
            return o["enabled"] if "enabled" in o else p.get("enabled")

        def count(name: str) -> int:
            p = CLONES_DIR / entry.name / name
            try:
                return len(json.loads(p.read_text())) if p.exists() else 0
            except ValueError:
                return 0

        learned = {"reads": count("web_reads.json"), "writes": count("web_writes.json")}
        return {"initialised": True, "generated_at": gen.get("generated_at"), "category": gen.get("category"),
                "learned": learned,
                "clock": (gen.get("clock") or {}).get("mode"), "agent": gen.get("agent"),
                "processes": [{"name": p["name"], "kind": p["kind"], "enabled": on(p),
                               "switched": "enabled" in (over.get(p["name"]) or {}),
                               "reason": p.get("reason")} for p in procs],
                "overrides": raw.get("overrides"),
                "readiness": {"passed": sum(1 for r in checks if r.get("status") == "pass"),
                              "total": len(checks)} if isinstance(checks, list) else None}

    def clone_row(self, entry: CloneEntry, live: list[dict[str, Any]]) -> dict[str, Any]:
        api, web_port = self.ports(entry)
        try:
            branches = self.cached(f"branches:{entry.name}", 30, lambda: tasks_mod.branch_info(entry))
        except Exception as exc:
            branches = {"present": False, "branches": [], "error": str(exc)}
        try:
            tlist = self.cached(f"tasks:{entry.name}", 10, lambda: tasks_mod.list_tasks(entry))
        except Exception:
            tlist = []
        counts: dict[str, int] = {}
        for t in tlist:
            counts[t["runnable"]["status"]] = counts.get(t["runnable"]["status"], 0) + 1
        sandbox = self.procs.get("sandbox", entry.name)
        world = self.procs.get("world", entry.name)
        proxy = self.procs.get("proxy", entry.name)
        engine = next((s for s in live if s.get("clone") == entry.name and not s.get("container")), None)
        docker_engine = next((s for s in live if s.get("clone") == entry.name and s.get("container")), None)
        reachable = self.reachable(entry.url)
        return {"name": entry.name, "repo": entry.repo, "url": entry.url, "api_port": api, "web_port": web_port,
                "sandbox_ref": entry.sandbox_ref, "seed_db": entry.seed_db, "turbopack": entry.turbopack,
                "pack": entry.pack,
                "reachable": reachable, "web": self.web_status(entry, web_port) if reachable else None,
                "sandbox": sandbox, "world_proc": world, "proxy": proxy, "engine": engine,
                "docker": docker_mod.status(entry, self.docker_all()) | {"engine": docker_engine},
                "world": self.world_info(entry), "branches": branches,
                "tasks": {"total": len(tlist), "by_status": counts}}

    # ── clones ─────────────────────────────────────────────────────────────
    @blocking
    def get_clones(self, request: web.Request, body: dict[str, Any]) -> Any:
        live = metrics_mod.live_engines()
        reg = self.registry()
        rows = [self.clone_row(e, live) for e in reg.values()]
        registered = {e.repo for e in reg.values()}
        repos = []
        for d in sorted(REPOS.iterdir()):
            if (d / ".git").exists() and (d / "backend").is_dir():
                local_db = d / "backend" / "data" / "data.db"
                in_git = subprocess.run(["git", "--no-optional-locks", "-C", str(d), "cat-file", "-e",
                                         "HEAD:backend/data/data.db"], capture_output=True).returncode == 0
                repos.append({"repo": d.name, "registered": d.name in registered,
                              "has_frontend": (d / "frontend").is_dir(), "data_in_git": in_git,
                              "local_db_mb": round(local_db.stat().st_size / 1e6, 1) if local_db.exists() else None})
        return {"clones": rows, "repos": repos}

    @blocking
    def repo_branches(self, request: web.Request, body: dict[str, Any]) -> Any:
        """atomic-feature-tasks branches of any repo in ../dynamic-rl (read-only for-each-ref), and whether each
        carries a data.db (a task sandbox can use it)."""
        from .. import repo as repo_mod

        repo = request.match_info["repo"]
        path = REPOS / repo
        if not (path / ".git").exists() or "/" in repo:
            raise KeyError(f"no repo {repo}")
        out = []
        for ref in repo_mod.task_branches(path):
            sha, date, subject = repo_mod.git(path, "log", "-1", "--format=%H%x09%cI%x09%s", ref).strip().split("\t", 2)
            has_db = bool(repo_mod.git(path, "ls-tree", "--name-only", ref, "--", "backend/data/data.db").strip())
            out.append({"ref": ref, "commit": sha, "date": date, "subject": subject, "has_data_db": has_db})
        return {"repo": repo, "present": bool(out), "branches": out}

    @blocking
    def register(self, request: web.Request, body: dict[str, Any]) -> Any:
        repo = body["repo"]
        if not (REPOS / repo / ".git").exists():
            raise ValueError(f"no repo {repo} in {REPOS}")
        variant = (body.get("variant") or "").strip()
        name = f"{repo}@{variant}" if variant else repo
        if name in self.registry():
            raise ValueError(f"{name} is already registered")
        used = {p for e in self.registry().values() for p in self.ports(e) if p}
        web_port = next(p for p in range(3101, 3200) if p not in used and p + 5000 not in used
                        and port_free(p) and port_free(p + 5000))
        lines = [f"\n{name}:", f"  url: http://localhost:{web_port}", f"  repo_path: ../dynamic-rl/{repo}"]
        if body.get("pack"):
            lines.append(f"  pack: {body['pack']}")
        lines += ["  auth: none", "  agent_user_id: null"]
        if body.get("ref") and body.get("seed_db"):
            raise ValueError("choose one data source: a task branch (data ref) or the repo's local data.db")
        if body.get("ref"):
            lines.append(f"  sandbox_ref: {body['ref']}")
        if body.get("seed_db"):  # a repo whose data is not in git (e.g. rl_uber): its local data.db, copied read-only
            if not (REPOS / repo / "backend" / "data" / "data.db").exists():
                raise ValueError(f"{repo} has no backend/data/data.db: run `pnpm reset` in ../dynamic-rl/{repo} first")
            lines.append(f"  seed_db: ../dynamic-rl/{repo}/backend/data/data.db")
        with (ROOT / "clones.yaml").open("a") as fh:
            fh.write("\n".join(lines) + "\n")
        return {"registered": name, "url": f"http://localhost:{web_port}"}

    @blocking
    def sandbox_start(self, request: web.Request, body: dict[str, Any]) -> Any:
        e = self.entry(request.match_info["name"])
        api, web_port = self.ports(e)
        if self.reachable(e.url):
            return {"already_running": True, "note": "the clone already answers on its port (started elsewhere)"}
        busy = [p for p in (api, web_port) if p and not port_free(p)]
        if busy:
            raise ValueError(f"port(s) {busy} are in use by another process; stop it there first")
        env = {"SANDBOX_REF": e.sandbox_ref} if e.sandbox_ref else {}
        if e.turbopack:
            env["SANDBOX_TURBOPACK"] = "1"
        if body.get("api_only") or web_port is None:
            env["API_ONLY"] = "1"
        cmd = ["bash", "scripts/sandbox.sh", e.name, str(api), str(web_port or api - 5000)]
        if e.seed_db and not e.sandbox_ref:
            if not Path(e.seed_db).exists():
                raise ValueError(f"{e.seed_db} does not exist: run `pnpm reset` in the repo to create it")
            cmd.append(e.seed_db)  # copied into the sandbox on its first start only (scripts/sandbox.sh)
        item = self.procs.start("sandbox", e.name, cmd, env, {"api": api, "web": web_port})
        return {"started": item}

    @blocking
    def proc_stop(self, request: web.Request, body: dict[str, Any]) -> Any:
        kind, name = request.match_info["kind"], request.match_info["name"]
        if kind not in ("sandbox", "world", "proxy"):
            raise ValueError("kind must be sandbox, world or proxy")
        ok = self.procs.stop(f"{kind}:{name}")
        if not ok:
            raise ValueError(f"no running {kind} for {name} started from the dashboard (processes started elsewhere "
                             "are never stopped from here)")
        return {"stopped": f"{kind}:{name}"}

    @blocking
    def job_cmd(self, request: web.Request, body: dict[str, Any]) -> Any:
        e = self.entry(request.match_info["name"])
        what = request.match_info["what"]
        cmds = {"init": [WD, "init", e.name], "check": [WD, "check", e.name] + (["--ui"] if body.get("ui") else []),
                "reset": [WD, "reset", e.name],
                "reset-all": [WD, "reset", e.name, "--all"]}  # also people's own changes (a booking made by hand)
        if what not in cmds:
            raise ValueError(f"unknown action {what}")
        if what in ("init", "check") and not self.reachable(e.url):
            raise ValueError(f"{e.name} is not running at {e.url}; start its sandbox first")
        return self.jobs.start(f"wd {what} {e.name}", e.name, lambda log: self.jobs.run_cmd(cmds[what], log))

    @blocking
    def fire_now(self, request: web.Request, body: dict[str, Any]) -> Any:
        """One event of a process now (`wd fire`), optionally aimed with a SQL condition on its table."""
        e = self.entry(request.match_info["name"])
        if not self.reachable(e.url):
            raise ValueError(f"{e.name} is not running; start its sandbox first")
        process = str(body.get("process") or "")
        names = [p["name"] for p in self.world_info(e).get("processes") or []]
        if process not in names:
            raise ValueError(f"unknown process {process!r}")
        cmd = [WD, "fire", e.name, process] + (["--unprotected"] if body.get("unprotected", True) else [])
        if (body.get("where") or "").strip():
            cmd += ["--where", body["where"].strip()]
        return self.jobs.start(f"fire {process} on {e.name}", e.name, lambda log: self.jobs.run_cmd(cmd, log))

    @blocking
    def world_start(self, request: web.Request, body: dict[str, Any]) -> Any:
        e = self.entry(request.match_info["name"])
        if not self.reachable(e.url):
            raise ValueError(f"{e.name} is not running; start its sandbox first")
        if not (CLONES_DIR / e.name / "world.yaml").exists():
            raise ValueError(f"{e.name} has no world yet; run init first")
        if self.queue.current.get(e.name):
            raise ValueError("a task run is using this clone's world right now")
        cmd = [WD, "run", e.name, "--mode", "live", "--quiet", "--busy", str(float(body.get("busy") or 1))]
        if body.get("unprotected", True):
            cmd.append("--unprotected")
        cmd.append("--llm-text" if body.get("llm_text", True) else "--no-llm-text")
        if body.get("reply_in"):
            cmd += ["--reply-in", str(body["reply_in"])]
        if body.get("seed") not in (None, ""):
            cmd += ["--seed", str(int(body["seed"]))]
        item = self.procs.start("world", e.name, cmd)
        return {"started": item}

    @blocking
    def process_switch(self, request: web.Request, body: dict[str, Any]) -> Any:
        """Turn one world process on or off (overrides in world.yaml, kept by every init)."""
        from ..world import load_world, set_process_override

        e = self.entry(request.match_info["name"])
        name = str(body.get("process") or "")
        load_world(e).process(name)  # KeyError for an unknown process
        patch = set_process_override(e, name, {"enabled": bool(body.get("enabled"))})
        return {"process": name, "override": patch, "world": self.world_info(e)}

    @blocking
    def proxy_start(self, request: web.Request, body: dict[str, Any]) -> Any:
        e = self.entry(request.match_info["name"])
        cur = self.procs.get("proxy", e.name)
        if cur and cur.get("alive"):
            return {"started": cur, "url": f"http://localhost:{cur['ports']['proxy']}"}
        port = next(p for p in range(9100, 9200) if port_free(p))
        item = self.procs.start("proxy", e.name, [WD, "proxy", e.name, "--port", str(port)], ports={"proxy": port})
        return {"started": item, "url": f"http://localhost:{port}"}

    # ── Docker view (dockerview.py): the clone, its live proxy and a live world as containers ─────
    @blocking
    def docker_get(self, request: web.Request, body: dict[str, Any]) -> Any:
        e = self.entry(request.match_info["name"])
        ok, why = docker_mod.docker_ok()
        self._cache.pop("docker:containers", None)
        return {"available": ok, "why": why, **docker_mod.status(e, self.docker_all())}

    @blocking
    def docker_action(self, request: web.Request, body: dict[str, Any]) -> Any:
        e = self.entry(request.match_info["name"])
        action = request.match_info["action"]
        self._cache.pop("docker:containers", None)
        cur_run = self.queue.current.get(e.name)
        busy_run = cur_run is not None and cur_run.entry.runs_on == "docker"  # a run on the Docker copy right now
        if action == "up":
            return self.jobs.start(f"Docker: start {e.name}", e.name, lambda log: docker_mod.up(e, log))
        if action == "down":
            if busy_run:
                raise ValueError("a task run is using the Docker copy right now; wait for it to finish")
            return self.jobs.start(f"Docker: stop {e.name}", e.name, lambda log: docker_mod.down(e, log))
        lines: list[str] = []
        try:
            if action == "world-up":
                if busy_run:
                    raise ValueError("a task run is using the Docker copy right now (it brings its own world)")
                if self.live_world(replace(e, runs_on="docker")):
                    raise ValueError(f"{e.name} already has a live world in Docker")
                if not (CLONES_DIR / e.name / "world.yaml").exists():
                    raise ValueError(f"{e.name} has no world yet; run Init first")
                seed = body.get("seed")
                st = docker_mod.world_up(e, float(body.get("busy") or 1), int(seed) if seed not in (None, "") else None,
                                         bool(body.get("unprotected", True)), log=lines.append)
            elif action == "world-down":
                st = docker_mod.world_down(e, log=lines.append)
            else:
                raise ValueError(f"unknown Docker action {action} (up, down, world-up, world-down)")
        except RuntimeError as exc:
            raise ValueError(f"{exc} ({' / '.join(lines[-3:])})" if lines else str(exc)) from exc
        self._cache.pop("docker:containers", None)
        return {"log": lines, "status": st}

    @blocking
    def docker_logs(self, request: web.Request, body: dict[str, Any]) -> Any:
        e = self.entry(request.match_info["name"])
        svc = request.match_info["service"]
        return {"service": svc, "log": docker_mod.logs(e, svc, 300)}

    @blocking
    def proc_log(self, request: web.Request, body: dict[str, Any]) -> Any:
        item = self.procs.get(request.match_info["kind"], request.match_info["name"])
        if not item:
            raise KeyError("no such process")
        lines = Path(item["log"]).read_text(errors="replace").splitlines()[-200:] if Path(item["log"]).exists() else []
        return {"process": item, "log": lines}

    # ── tasks ──────────────────────────────────────────────────────────────
    @blocking
    def tasks_sync(self, request: web.Request, body: dict[str, Any]) -> Any:
        e = self.entry(request.match_info["name"])

        def work(log: Callable[[str], None]) -> Any:
            info = tasks_mod.sync(e)
            for b in info["branches"]:
                log(f"{b['ref']}: {b['commit'][:10]} {b['date'][:10]} {'synced' if b['synced'] else 'not synced'}")
            if not info["present"]:
                log("no atomic-feature-tasks branch in this repo")
            if self.reachable(e.url):
                from ..protected import build_protected

                prot = build_protected(e, client_for(e.name))
                (CLONES_DIR / e.name).mkdir(parents=True, exist_ok=True)
                (CLONES_DIR / e.name / "protected.json").write_text(json.dumps(prot, indent=1) + "\n")
                log(f"protected.json: {len(prot['tasks'])} tasks, missing target ids checked against the database")
            else:
                log("clone not running: task targets were not checked against its database")
            return info
        return self.jobs.start(f"sync tasks {e.name}", e.name, work)

    @blocking
    def get_tasks(self, request: web.Request, body: dict[str, Any]) -> Any:
        e = self.entry(request.match_info["name"])
        last: dict[str, dict[str, Any]] = {}
        for r in load_runs(500):
            if r.get("clone") == e.name and r["task"]["id"] not in last:
                last[r["task"]["id"]] = {"id": r["id"], "status": r.get("status"), "verdict": r.get("verdict"),
                                         "after": (r.get("after") or {}).get("reward"),
                                         "static": ((r.get("static") or {}).get("grade") or {}).get("reward"),
                                         "impact": (r.get("impact") or {}).get("level"),
                                         "reward": r.get("reward"), "eval_id": r.get("eval_id"),
                                         "finished_at": r.get("finished_at")}
        out = []
        for t in tasks_mod.list_tasks(e):
            out.append({k: t[k] for k in ("id", "source", "kind", "feature", "instructions", "starting_url", "category",
                                          "criteria", "runnable", "tables", "rows")} | {"last_run": last.get(t["id"])})
        return {"clone": e.name, "tasks": out, "branches": tasks_mod.branch_info(e)}

    @blocking
    def get_task(self, request: web.Request, body: dict[str, Any]) -> Any:
        e = self.entry(request.match_info["name"])
        t = tasks_mod.get_task(e, request.match_info["task"])
        d = Path(t["dir"])
        files = {n: (d / n).read_text() for n in ("task.json", "grader.py", "auxiliary_data.json", "check.json")
                 if (d / n).exists()}
        runs = [r for r in load_runs(500) if r.get("clone") == e.name and r["task"]["id"] == t["id"]]
        return {"task": t, "files": files, "runs": [{k: r.get(k) for k in ("id", "status", "verdict", "finished_at")}
                                                    for r in runs]}

    @blocking
    def post_runs(self, request: web.Request, body: dict[str, Any]) -> Any:
        e = self.on_copy(self.entry(body["clone"]), body.get("runs_on"))
        if not self.reachable(e.url):
            raise ValueError(f"{e.name} is not running at {e.url}; start its {'Docker copy' if e.runs_on == 'docker' else 'sandbox'} first")
        if self.live_world(e):
            raise ValueError(f"{e.name} has {self.live_world(e)} running; stop it first (a task run starts its own world)")
        doer = body.get("doer", "agent")
        started = []
        for task_id in body.get("task_ids") or []:
            t = tasks_mod.get_task(e, task_id)
            run = TaskRun(e, t, doer=doer, world_on=bool(body.get("world", True)), aim=body.get("aim", "light"),
                          busy=float(body.get("busy") or 6), seed=body.get("seed"),
                          static_baseline=bool(body.get("static_baseline", True)),
                          explain=bool(body.get("explain", True)), controls=bool(body.get("controls", False)),
                          control_seconds=float(body.get("control_seconds") or 20),
                          time_policy=str(body.get("time_policy") or "wall"),
                          step_seconds=float(body.get("step_seconds") or 10),
                          think_seconds=float(body.get("think_seconds") if body.get("think_seconds") is not None else 5),
                          fair=bool(body.get("fair", True)))
            self.queue.submit(run)
            started.append(run.id)
        return {"queued": started}

    @blocking
    def get_runs(self, request: web.Request, body: dict[str, Any]) -> Any:
        out = []
        for r in load_runs(1500):
            out.append({k: r.get(k) for k in ("id", "clone", "doer", "world", "aim", "status", "phase", "verdict",
                                              "queued_at", "started_at", "finished_at", "error", "eval_id", "trial",
                                              "seed", "reward", "controls_on", "time_policy", "runs_on")}
                       | {"task": {k: r["task"].get(k) for k in ("id", "feature", "source")},
                          "before": (r.get("before") or {}).get("reward"), "after": (r.get("after") or {}).get("reward"),
                          "static": ((r.get("static") or {}).get("grade") or {}).get("reward"),
                          "impact": (r.get("impact") or {}).get("level"), "changes": {
                              k: v for k, v in (r.get("changes") or {}).items() if k != "by_table"}})
        return {"runs": out, "queue": self.queue.snapshot()}

    @blocking
    def get_run(self, request: web.Request, body: dict[str, Any]) -> Any:
        rid = request.match_info["id"]
        live = self.queue.runs.get(rid)
        if live:
            return live.state
        p = TASKRUNS / rid / "run.json"
        if not p.exists():
            raise KeyError(f"no run {rid}")
        return json.loads(p.read_text())

    @blocking
    def run_action(self, request: web.Request, body: dict[str, Any]) -> Any:
        rid, action = request.match_info["id"], request.match_info["action"]
        run = self.queue.runs.get(rid)
        if not run:
            p = TASKRUNS / rid / "run.json"
            if p.exists():
                st = json.loads(p.read_text()).get("status")
                raise ValueError(f"run {rid} is {st}; only runs started by this dashboard process can be graded or "
                                 "cancelled")
            raise KeyError(f"no run {rid}")
        if action == "grade":
            run.grade_now.set()
        elif action == "cancel":
            self.queue.cancel(rid)
        else:
            raise ValueError(f"unknown action {action}")
        return {"ok": True}

    async def run_features_md(self, request: web.Request) -> web.StreamResponse:
        p = TASKRUNS / request.match_info["id"] / "FEATURES.suggested.md"
        if not p.exists():
            raise web.HTTPNotFound(text="this run has no FEATURES.md suggestion")
        return web.Response(text=p.read_text(), content_type="text/markdown",
                            headers={"Content-Disposition": f'attachment; filename="FEATURES.suggested.md"'})

    # ── transparency: change logs and the files behind every grade (read-only) ──
    def _run_state(self, rid: str) -> tuple[Path, dict[str, Any]]:
        if not cv.SAFE_NAME.match(rid):
            raise KeyError(f"no run {rid}")
        live = self.queue.runs.get(rid)
        d = TASKRUNS / rid
        if live:
            return d, live.state
        if not (d / "run.json").exists():
            raise KeyError(f"no run {rid}")
        return d, json.loads((d / "run.json").read_text())

    @blocking
    def run_changes(self, request: web.Request, body: dict[str, Any]) -> Any:
        d, state = self._run_state(request.match_info["id"])
        return cv.run_changes(d, RUNS_DIR, state, request.query.get("attempt") or "dynamic")

    @blocking
    def run_files(self, request: web.Request, body: dict[str, Any]) -> Any:
        d, state = self._run_state(request.match_info["id"])
        return {"dir": str(d), "files": cv.run_files(d, RUNS_DIR, state) if d.is_dir() else []}

    @staticmethod
    def _send_file(request: web.Request, p: Path) -> web.StreamResponse:
        """A saved file, as text in the browser (?download=1: as a download). Too big to show: download only."""
        download = request.query.get("download") == "1" or p.stat().st_size > cv.TEXT_MAX
        headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                   "Content-Disposition": f'{"attachment" if download else "inline"}; filename="{p.name}"'}
        resp = web.FileResponse(p, headers=headers)
        resp.content_type = "application/octet-stream" if download else "text/plain"
        resp.charset = None if download else "utf-8"
        return resp

    async def run_file(self, request: web.Request) -> web.StreamResponse:
        rid = request.match_info["id"]
        try:
            if not cv.SAFE_NAME.match(rid):
                raise KeyError(rid)
            p = cv.safe_file(TASKRUNS / rid, request.match_info["name"])
        except KeyError:
            raise web.HTTPNotFound(text="no such file") from None
        return self._send_file(request, p)

    async def world_run_file(self, request: web.Request) -> web.StreamResponse:
        wr = request.match_info["id"]
        try:
            if not cv.SAFE_NAME.match(wr):
                raise KeyError(wr)
            p = cv.safe_file(RUNS_DIR / wr, request.match_info["name"])
        except KeyError:
            raise web.HTTPNotFound(text="no such file") from None
        return self._send_file(request, p)

    @blocking
    def clone_changelog(self, request: web.Request, body: dict[str, Any]) -> Any:
        """The running app's own dbchangelog, newest first (read through its SQL endpoint)."""
        e = self.on_copy(self.entry(request.match_info["name"]), request.query.get("runs_on"))
        if not self.reachable(e.url):
            raise ValueError(f"{e.name} is not running at {e.url}: start its sandbox to read its change log")
        q = request.query
        num = lambda k: int(q[k]) if q.get(k, "").strip().lstrip("-").isdigit() else None  # noqa: E731
        client = client_of(e)
        try:
            out = cv.live_changelog(client, who_=q.get("who") or "", table=q.get("table") or "",
                                    before=num("before"), after=num("after"), q=(q.get("q") or "").strip(),
                                    limit=num("limit") or 200)
        finally:
            client.close()
        return {"clone": e.name, "url": e.url, "runs_on": request.query.get("runs_on") or "mac",
                "db": str(ROOT / ".sandboxes" / e.name / "backend" / "data" / "data.db")
                if (request.query.get("runs_on") or "mac") == "mac" else None, **out}

    @blocking
    def harbor_trial(self, request: web.Request, body: dict[str, Any]) -> Any:
        return cv.trial_view(harbor_mod.JOBS, request.match_info["job"], request.match_info["trial"])

    async def harbor_trial_file(self, request: web.Request) -> web.StreamResponse:
        try:
            p = cv.trial_file(harbor_mod.JOBS, request.match_info["job"], request.match_info["trial"],
                              request.match_info["path"])
        except KeyError:
            raise web.HTTPNotFound(text="no such file") from None
        return self._send_file(request, p)

    # ── FEATURES.md ────────────────────────────────────────────────────────
    def _suggestions(self, e: CloneEntry) -> dict[str, list[dict[str, Any]]]:
        out: dict[str, list[dict[str, Any]]] = {}
        for r in load_runs(500):
            if r.get("clone") != e.name:
                continue
            fm = (r.get("explanation") or {}).get("features_md") or {}
            if fm.get("feature"):
                out.setdefault(feats.norm(fm["feature"]), []).append(
                    {"run_id": r["id"], "verdict": r.get("verdict"), "problem": fm.get("problem"),
                     "change": fm.get("change"), "diff": fm.get("diff"), "has_file": True,
                     "finished_at": r.get("finished_at")})
        return out

    @blocking
    def get_features(self, request: web.Request, body: dict[str, Any]) -> Any:
        e = self.entry(request.match_info["name"])
        cur = feats.current(e)
        tlist = tasks_mod.list_tasks(e)
        sugg = self._suggestions(e)
        if not cur:
            return {"source": None, "features": [], "uploads": [p.name for p in feats.uploads(e)],
                    "unmatched_tasks": len(tlist)}
        parsed = feats.parse(cur[1])
        by_feature: dict[str, list[str]] = {}
        for t in tlist:
            by_feature.setdefault(feats.norm(t.get("feature")), []).append(t["id"])
        rows = []
        matched = set()
        for f in parsed["features"]:
            ids = by_feature.get(feats.norm(f["title"]), [])
            matched.update(ids)
            rows.append({k: f[k] for k in ("uuid", "group", "title", "tables", "apis")}
                        | {"tasks": ids, "suggestions": sugg.get(feats.norm(f["title"]), []), "text": f["text"]})
        return {"source": cur[0], "features": rows, "uploads": [p.name for p in feats.uploads(e)],
                "unmatched_tasks": len([t for t in tlist if t["id"] not in matched])}

    @blocking
    def upload_features(self, request: web.Request, body: dict[str, Any]) -> Any:
        e = self.entry(request.match_info["name"])
        text = body.get("text") or ""
        if "### " not in text:
            raise ValueError("this does not look like a FEATURES.md (no '### ' feature sections)")
        path = feats.save_upload(e, text, body.get("filename") or "FEATURES.md")
        return {"saved": path.name, "features": len(feats.parse(text)["features"])}

    @blocking
    def generate_tasks(self, request: web.Request, body: dict[str, Any]) -> Any:
        e = self.entry(request.match_info["name"])
        if not self.reachable(e.url):
            raise ValueError(f"{e.name} is not running; generation reads real rows and checks each grader")
        cur = feats.current(e)
        if not cur:
            raise ValueError("no FEATURES.md: upload one, or sync a task branch that has one")
        titles = body.get("titles") or None
        set_id = dt.datetime.now().strftime("%Y%m%d-%H%M%S")

        def work(log: Callable[[str], None]) -> Any:
            from ..taskgen import generate

            return generate(e, client_for(e.name), cur[1], titles, set_id, log=log)
        return self.jobs.start(f"generate tasks {e.name} ({len(titles) if titles else 'all'} features)", e.name, work)

    @blocking
    def suggested_features(self, request: web.Request, body: dict[str, Any]) -> Any:
        """The current FEATURES.md with the newest suggestion applied to each feature that has one, and its diff."""
        e = self.entry(request.match_info["name"])
        cur = feats.current(e)
        if not cur:
            raise ValueError("no FEATURES.md")
        md = cur[1]
        applied = []
        for r in load_runs(500):
            if r.get("clone") != e.name:
                continue
            fm = (r.get("explanation") or {}).get("features_md") or {}
            p = TASKRUNS / r["id"] / "FEATURES.suggested.md"
            if not fm.get("feature") or not p.exists() or fm["feature"] in [a["feature"] for a in applied]:
                continue
            f_new = feats.find(p.read_text(), fm["feature"])
            f_cur = feats.find(md, fm["feature"])
            if f_new and f_cur:
                md = feats.replace_section(md, f_cur, f_new["text"])
                applied.append({"feature": fm["feature"], "run_id": r["id"]})
        if request.query.get("download"):
            return web.Response(text=md, content_type="text/markdown",
                                headers={"Content-Disposition": 'attachment; filename="FEATURES.md"'})
        return {"source": cur[0], "applied": applied, "diff": feats.diff(cur[1], md), "text": md}

    # ── evaluations (k runs per task, statistics) ──────────────────────────
    def _live_states(self) -> dict[str, Any]:
        return {rid: run.state for rid, run in list(self.queue.runs.items())
                if run.state.get("status") in ("queued", "running", "waiting-for-person", "grading")}

    @blocking
    def post_evals(self, request: web.Request, body: dict[str, Any]) -> Any:
        e = self.on_copy(self.entry(body["clone"]), body.get("runs_on"))
        if not self.reachable(e.url):
            raise ValueError(f"{e.name} is not running at {e.url}; start its {'Docker copy' if e.runs_on == 'docker' else 'sandbox'} first")
        if self.live_world(e):
            raise ValueError(f"{e.name} has {self.live_world(e)} running; stop it first (each run starts its own world)")
        from ..llm import load_config

        if not load_config():
            raise ValueError("an evaluation uses the API agent, which needs an LLM key (OPENAI_API_KEY in .env)")
        ids = body.get("task_ids") or []
        tasks = [tasks_mod.get_task(e, tid) for tid in ids]
        ev, runs = evals_mod.create(e, tasks, k=int(body.get("k") or 5), aims=body.get("aims") or ["light"],
                                    busy=float(body.get("busy") or 6), base_seed=body.get("base_seed"),
                                    static_baseline=bool(body.get("static_baseline", True)),
                                    controls=bool(body.get("controls", True)),
                                    control_seconds=float(body.get("control_seconds") or 20),
                                    explain=bool(body.get("explain", False)), name=str(body.get("name") or ""),
                                    time_policy=str(body.get("time_policy") or "wall"),
                                    step_seconds=float(body.get("step_seconds") or 10),
                                    think_seconds=float(body.get("think_seconds") if body.get("think_seconds")
                                                        is not None else 5))
        for run in runs:
            self.queue.submit(run)
        return {"eval": ev["id"], "runs": len(runs)}

    @blocking
    def get_nav(self, request: web.Request, body: dict[str, Any]) -> Any:
        """Small counts for the sidebar badges (polled every few seconds)."""
        active = [r for r in list(self.queue.runs.values())
                  if r.state.get("status") in ("queued", "running", "waiting-for-person", "grading")]
        return {"active_runs": len([r for r in active if not isinstance(r, oracles_mod.OracleJob)]),
                "running_evals": len({r.state.get("eval_id") for r in active if r.state.get("eval_id")}),
                "oracle_jobs": len([r for r in active if isinstance(r, oracles_mod.OracleJob)]),
                "harbor_ops": len([o for o in self.harbor_ops.values() if o.get("status") == "running"]),
                "phase4_ops": len([o for o in self.ops.values() if o.get("status") == "running"])}

    @blocking
    def get_evals(self, request: web.Request, body: dict[str, Any]) -> Any:
        live = self._live_states()
        out = []
        for eid in evals_mod.list_ids():
            try:
                out.append(evals_mod.summary(evals_mod.load(eid), live))
            except (KeyError, json.JSONDecodeError):
                continue
        return {"evals": out}

    @blocking
    def get_eval(self, request: web.Request, body: dict[str, Any]) -> Any:
        ev = evals_mod.load(request.match_info["id"])
        rep = evals_mod.report(ev, self._live_states())
        if request.query.get("download"):
            return web.Response(text=json.dumps(rep, indent=1, default=str), content_type="application/json",
                                headers={"Content-Disposition": f'attachment; filename="eval-{ev["id"]}.json"'})
        return rep

    @blocking
    def eval_resume(self, request: web.Request, body: dict[str, Any]) -> Any:
        """Rerun an evaluation's trials that have no result (LLM failure, error, stopped), same seeds."""
        ev = evals_mod.load(request.match_info["id"])
        e = self.on_copy(self.entry(ev["clone"]), ev.get("runs_on"))
        if not self.reachable(e.url):
            raise ValueError(f"{e.name} is not running; start its sandbox first")
        from ..llm import LLMClient, load_config

        cfg = load_config()
        if not cfg:
            raise ValueError("an evaluation uses the API agent, which needs an LLM key (OPENAI_API_KEY in .env)")
        if LLMClient(cfg).complete("Reply with the word ok.", "ok?", purpose="check", max_tokens=5) is None:
            raise ValueError("the LLM does not answer (check the key in .env with `wd llm test`, then restart the "
                             "dashboard so it reads the new key)")
        tasks = {t["id"]: t for t in tasks_mod.list_tasks(e)}
        runs = evals_mod.resume(ev, e, tasks, self._live_states())
        for run in runs:
            self.queue.submit(run)
        return {"queued": len(runs)}

    @blocking
    def eval_cancel(self, request: web.Request, body: dict[str, Any]) -> Any:
        ev = evals_mod.load(request.match_info["id"])
        n = 0
        for it in ev["runs"]:
            run = self.queue.runs.get(it["run_id"])
            if run and run.state.get("status") in ("queued", "running", "waiting-for-person", "grading"):
                self.queue.cancel(run.id)
                n += 1
        return {"cancelled": n}

    # ── metrics, jobs, world runs ──────────────────────────────────────────
    @blocking
    def get_metrics(self, request: web.Request, body: dict[str, Any]) -> Any:
        reg = self.registry()
        not_queued: dict[str, dict[str, int]] = {}
        queued_ids = {rid for ids in self.queue.snapshot()["queued"].values() for rid in ids}
        for e in reg.values():
            try:
                tl = tasks_mod.list_tasks(e)
            except Exception:
                continue
            all_runs = [r for r in load_runs(500) if r.get("clone") == e.name]
            active = {r["task"]["id"] for r in all_runs if r.get("status") in ("queued", "running",
                                                                             "waiting-for-person", "grading")}
            ran = {r["task"]["id"] for r in all_runs}
            c: dict[str, int] = {}
            for t in tl:
                st = t["runnable"]["status"]
                key = "queued-or-running" if t["id"] in active else (
                    "never-run" if st in ("ok", "partial") and t["id"] not in ran else (
                        "run-before" if t["id"] in ran else f"not-runnable:{st}"))
                c[key] = c.get(key, 0) + 1
            if tl:
                not_queued[e.name] = c
        runs = load_runs(300)
        verdicts: dict[str, int] = {}
        for r in runs:
            if r.get("verdict"):
                verdicts[r["verdict"]] = verdicts.get(r["verdict"], 0) + 1
        return {"llm": metrics_mod.llm_usage(), "world": metrics_mod.world_events(),
                "live": metrics_mod.live_engines(),
                "queue": {"snapshot": self.queue.snapshot(), "active": [
                    {"id": r.id, "clone": r.entry.name, "status": r.state.get("status"), "phase": r.state.get("phase"),
                     "task": r.task.get("feature"), "doer": r.doer} for r in self.queue.runs.values()
                    if r.state.get("status") in ("queued", "running", "waiting-for-person", "grading")],
                    "queued_ids": sorted(queued_ids)},
                "tasks": {"by_clone": not_queued, "verdicts": verdicts, "runs": len(runs)},
                "processes": self.procs.snapshot(), "jobs": self.jobs.list()[:30]}

    @blocking
    def get_jobs(self, request: web.Request, body: dict[str, Any]) -> Any:
        return {"jobs": self.jobs.list()}

    @blocking
    def get_job(self, request: web.Request, body: dict[str, Any]) -> Any:
        job = self.jobs.items.get(request.match_info["id"])
        if not job:
            raise KeyError("no such job")
        return job

    @blocking
    def world_run(self, request: web.Request, body: dict[str, Any]) -> Any:
        rid = request.match_info["id"]
        d = RUNS_DIR / rid
        if not (d / "meta.json").exists():
            raise KeyError(f"no world run {rid}")
        out: dict[str, Any] = {"meta": json.loads((d / "meta.json").read_text())}
        for name in ("status.json", "impact.json"):
            if (d / name).exists():
                out[name.split(".")[0]] = json.loads((d / name).read_text())
        ev = d / "events.jsonl"
        out["events"] = [json.loads(x) for x in ev.read_text().splitlines()[-300:]] if ev.exists() else []
        for e in out["events"]:
            e.pop("ops", None)
        return out

    # ── oracles: reference solutions (phase 3) ─────────────────────────────
    def _oracle_jobs(self, clone: str | None = None) -> list[dict[str, Any]]:
        live = {r.id: r for r in list(self.queue.runs.values()) if isinstance(r, oracles_mod.OracleJob)}
        out = []
        for j in oracles_mod.list_jobs(400):
            if clone and j.get("clone") != clone:
                continue
            lj = live.get(j["id"])
            if lj is not None:
                j = lj.state
            elif j.get("status") in ("queued", "running"):
                fresh = time.time() - (oracles_mod.JOBS / j["id"] / "job.json").stat().st_mtime < 300
                if not fresh:  # (a job started from the command line keeps writing its job.json while it runs)
                    j = {**j, "status": "interrupted", "phase": "interrupted: the process running it stopped"}
            res = j.get("result") or {}
            out.append({k: j.get(k) for k in ("id", "mode", "clone", "task", "status", "phase", "queued_at",
                                              "started_at", "finished_at", "error")}
                       | {"rounds": len(j.get("rounds") or []), "runs": j.get("runs") or [],
                          "result": {k: res.get(k) for k in ("passed", "why", "dynamic_pass", "dynamic_runs", "voids")}})
        return out

    def _task_clones(self) -> list[str]:
        def compute() -> list[str]:
            return [n for n, e in self.registry().items() if tasks_mod.list_tasks(e)]
        return self.cached("task-clones", 15.0, compute)

    @blocking
    def get_oracles(self, request: web.Request, body: dict[str, Any]) -> Any:
        clones = self._task_clones()
        clone = request.query.get("clone") or next((c for c in clones if "@tasks" in c), clones[0] if clones else None)
        if not clone:
            return {"clone": None, "clones": [], "rows": [], "jobs": []}
        e = self.entry(clone)
        rows = oracles_mod.summary(e, oracles_mod.solvable_tasks(e))
        jobs = self._oracle_jobs(e.name)
        active = {}
        for j in jobs:
            if j["status"] in ("queued", "running"):
                active.setdefault((j.get("task") or {}).get("id"), j)
        for r in rows:
            r["job"] = active.get(r["task_id"])
        counts: dict[str, int] = {}
        for r in rows:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
        from ..llm import load_config

        return {"clone": e.name, "clones": clones, "rows": rows, "jobs": jobs[:80], "counts": counts,
                "llm": bool(load_config()), "reachable": self.reachable(e.url), "gate": oracles_mod.DEFAULT_GATE,
                "models": oracles_mod.drafting_models()}

    @blocking
    def get_oracle(self, request: web.Request, body: dict[str, Any]) -> Any:
        e = self.entry(request.match_info["clone"])
        tid = request.match_info["task"]
        t = tasks_mod.get_task(e, tid)
        return {"clone": e.name, "task": {k: t.get(k) for k in ("id", "feature", "instructions", "source", "starting_url",
                                                                 "criteria", "tables", "runnable")},
                "oracle": oracles_mod.load(e, tid, with_source=True),
                "jobs": [j for j in self._oracle_jobs(e.name) if (j.get("task") or {}).get("id") == tid],
                "exports": [x for x in harbor_mod.exports(e) if x.get("task_id") == tid],
                "models": oracles_mod.drafting_models()}

    @blocking
    def get_oracle_job(self, request: web.Request, body: dict[str, Any]) -> Any:
        jid = request.match_info["id"]
        live = self.queue.runs.get(jid)
        if isinstance(live, oracles_mod.OracleJob):
            return live.state
        p = oracles_mod.JOBS / jid / "job.json"
        if not p.exists():
            raise KeyError(f"no oracle job {jid}")
        return json.loads(p.read_text())

    @blocking
    def post_oracles(self, request: web.Request, body: dict[str, Any]) -> Any:
        """write | repair | validate the oracles of the given tasks (queued: one at a time per clone)."""
        e = self.entry(request.match_info["clone"])
        action = request.match_info["action"]
        if action not in ("write", "repair", "validate"):
            raise ValueError(f"unknown action {action}")
        if not self.reachable(e.url):
            raise ValueError(f"{e.name} is not running; start its sandbox first")
        if self.live_world(e):
            raise ValueError(f"{e.name} has {self.live_world(e)} running; stop it first (oracle runs start their own world)")
        from ..llm import load_config

        if action != "validate" and not load_config():
            raise ValueError("writing an oracle needs the LLM (OPENAI_API_KEY in .env); validating a saved one does not")
        ids = list(body.get("task_ids") or [])
        if body.get("all"):
            ids = [t["id"] for t in oracles_mod.solvable_tasks(e) if t["source"].startswith("branch:")]
        busy = {(j.get("task") or {}).get("id") for j in self._oracle_jobs(e.name) if j["status"] in ("queued", "running")}
        gate_cfg = {k: body[k] for k in ("aims", "seeds", "policy", "base_seed") if body.get(k) not in (None, "", [])}
        model = (body.get("model") or "").strip() or None  # the drafting model for these jobs (dashboard choice)
        if model and model not in oracles_mod.drafting_models()["choices"]:
            raise ValueError(f"unknown drafting model {model!r}")
        found = {tid: tasks_mod.get_task(e, tid) for tid in ids}  # every id must exist before anything is queued
        queued, skipped = [], []
        for tid in ids:
            meta = oracles_mod.load(e, tid)
            if tid in busy or (action != "write" and not meta) or \
                    (body.get("skip_validated") and (meta or {}).get("status") == "validated"):
                skipped.append(tid)
                continue
            job = oracles_mod.OracleJob(e, found[tid], mode=action,
                                        rounds=int(body.get("rounds") or 3), gate_cfg=gate_cfg, model=model)
            self.queue.submit(job)
            queued.append(job.id)
        return {"queued": queued, "skipped": skipped}

    @blocking
    def run_oracle(self, request: web.Request, body: dict[str, Any]) -> Any:
        """One TaskRun with the oracle as the doer (shows on the run page like an agent run)."""
        e = self.entry(request.match_info["clone"])
        if not self.reachable(e.url):
            raise ValueError(f"{e.name} is not running; start its sandbox first")
        t = tasks_mod.get_task(e, request.match_info["task"])
        if not oracles_mod.load(e, t["id"]):
            raise ValueError("this task has no oracle yet")
        run = TaskRun(e, t, doer="oracle", world_on=bool(body.get("world", True)), aim=body.get("aim", "light"),
                      busy=float(body.get("busy") or 6), seed=body.get("seed"),
                      static_baseline=bool(body.get("static_baseline", True)), explain=False,
                      controls=bool(body.get("controls", False)), time_policy=str(body.get("time_policy") or "step"))
        self.queue.submit(run)
        return {"queued": [run.id]}

    # ── Harbor export and runs (phase 3) ───────────────────────────────────
    def _docker_ok(self) -> bool:
        stamp, ok = self._docker
        if time.monotonic() - stamp > 30:
            try:
                ok = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"], capture_output=True,
                                    timeout=8).returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                ok = False
            self._docker = (time.monotonic(), ok)
        return ok

    @blocking
    def get_harbor(self, request: web.Request, body: dict[str, Any]) -> Any:
        clones = self._task_clones()
        clone = request.query.get("clone") or next((c for c in clones if "@tasks" in c), clones[0] if clones else None)
        if not clone:
            return {"clone": None, "clones": []}
        e = self.entry(clone)
        images = harbor_mod.image_tags(e)
        for v in images.values():
            v["present"] = bool(v.get("tag")) and harbor_mod._image_id(v["tag"]) is not None
        slug = harbor_mod.slug(e.name)
        rows = oracles_mod.summary(e, oracles_mod.solvable_tasks(e))
        return {"clone": e.name, "clones": clones, "installed": harbor_mod.HARBOR_BIN.exists(),
                "docker": self._docker_ok(), "images": images, "exports": harbor_mod.exports(e),
                "dataset_dir": str(harbor_mod.dataset_dir(e)),
                "jobs": [j for j in harbor_mod.list_jobs() if slug in j["job"]][:40],
                "op": self.harbor_ops.get(e.name), "validated": [r for r in rows if r["status"] == "validated"],
                "oracles": {r["task_id"]: r["status"] for r in rows}}

    @blocking
    def post_harbor(self, request: web.Request, body: dict[str, Any]) -> Any:
        """build | export | run | lint, as a background operation (one at a time per clone)."""
        e = self.entry(request.match_info["clone"])
        action = request.match_info["action"]
        op = self.harbor_ops.get(e.name)
        if op and op.get("status") == "running":
            raise ValueError(f"{op['op']} is still running for {e.name}")
        if action in ("build", "run") and not self._docker_ok():
            raise ValueError("docker is not running (start Docker Desktop)")
        if action in ("run", "lint") and not harbor_mod.HARBOR_BIN.exists():
            raise ValueError("Harbor is not installed (uv venv .venv-harbor && VIRTUAL_ENV=.venv-harbor uv pip install harbor)")
        state: dict[str, Any] = {"op": action, "status": "running", "started": _now(), "log": [], "body": body}
        self.harbor_ops[e.name] = state

        def log(line: str) -> None:
            state["log"].append(str(line)[:2000])
            del state["log"][:-400]

        def work() -> None:
            try:
                if action == "build":
                    state["result"] = harbor_mod.build(e, log=log)
                elif action == "export":
                    ids = list(body.get("task_ids") or [])
                    if body.get("all"):
                        ids = [r["task_id"] for r in oracles_mod.summary(e, oracles_mod.solvable_tasks(e))
                               if r["status"] == "validated"]
                    done = []
                    for tid in ids:
                        d = harbor_mod.export_task(e, tasks_mod.get_task(e, tid), seed=int(body.get("seed") or 1000),
                                                   aim=str(body.get("aim") or "light"),
                                                   busy=float(body.get("busy") or 6),
                                                   policy=str(body.get("policy") or "step"))
                        lint = harbor_mod.lint(d) if body.get("lint", True) and harbor_mod.HARBOR_BIN.exists() else None
                        log(f"exported {tid[:8]} -> {d}" + (f" (harbor lint: {'ok' if lint['ok'] else 'problems'})"
                                                            if lint else ""))
                        if lint and not lint["ok"]:
                            log(lint["output"])
                        done.append({"task_id": tid, "path": str(d), "lint_ok": (lint or {}).get("ok")})
                    state["result"] = {"exported": done}
                elif action == "run":
                    state["result"] = harbor_mod.run(e, str(body.get("agent") or "oracle"),
                                                     include=list(body.get("include") or []), k=int(body.get("k") or 1),
                                                     concurrency=int(body.get("concurrency") or 3),
                                                     model=body.get("model") or None, log=log)
                elif action == "lint":
                    state["result"] = [{"folder": x["folder"], **harbor_mod.lint(Path(x["path"]))}
                                       for x in harbor_mod.exports(e)]
                else:
                    raise ValueError(f"unknown action {action}")
                state["status"] = "done"
            except Exception as exc:
                state.update(status="failed", error=f"{type(exc).__name__}: {exc}",
                             traceback=traceback.format_exc(limit=5))
                log(state["error"])
            state["finished"] = _now()

        threading.Thread(target=work, daemon=True, name=f"harbor-{action}-{e.name}").start()
        return {"started": action}

    @blocking
    def get_harbor_job(self, request: web.Request, body: dict[str, Any]) -> Any:
        res = harbor_mod.results(request.match_info["job"])
        if not res["n"] and not (harbor_mod.JOBS / request.match_info["job"]).exists():
            raise KeyError("no such Harbor job")
        return res

    # ── phase 4: variants, review, datasets ────────────────────────────────
    def _op(self, key: str, what: str, body: dict[str, Any], work: Callable[[Callable[[str], None]], Any]) -> dict:
        """Run `work(log)` in a background thread as operation `key` (one at a time per key)."""
        op = self.ops.get(key)
        if op and op.get("status") == "running":
            raise ValueError(f"{op['op']} is still running")
        state: dict[str, Any] = {"op": what, "key": key, "status": "running", "started": _now(), "log": [],
                                 "body": body}
        self.ops[key] = state

        def log(line: str) -> None:
            state["log"].append(str(line)[:2000])
            del state["log"][:-400]

        def run() -> None:
            try:
                state["result"] = work(log)
                state["status"] = "done"
            except Exception as exc:
                state.update(status="failed", error=f"{type(exc).__name__}: {exc}",
                             traceback=traceback.format_exc(limit=5))
                log(state["error"])
            state["finished"] = _now()

        threading.Thread(target=run, daemon=True, name=f"op-{key}").start()
        return {"started": what, "key": key}

    def _op_view(self, key: str) -> dict[str, Any] | None:
        op = self.ops.get(key)
        return None if op is None else {k: op.get(k) for k in ("op", "status", "started", "finished", "error", "result")} \
            | {"log": (op.get("log") or [])[-60:]}

    @blocking
    def get_variants(self, request: web.Request, body: dict[str, Any]) -> Any:
        from ..llm import load_config

        clones = self._task_clones()
        clone = request.query.get("clone") or next((c for c in clones if "@tasks" in c), clones[0] if clones else None)
        if not clone:
            return {"clone": None, "clones": [], "variants": [], "bases": []}
        e = self.entry(clone)
        ts = tasks_mod.list_tasks(e)
        vs = variants_mod.summary(e)
        board = {r["task_id"]: r for r in review_mod.board(e, [t for t in ts if t.get("variant")])}
        for v in vs:
            v["review"] = {k: (board.get(v["id"]) or {}).get(k) for k in ("status", "band", "solver")}
        per_base: dict[str, dict[str, int]] = {}
        for v in vs:
            per_base.setdefault(v["base"], {}).setdefault(v["kind"], 0)
            per_base[v["base"]][v["kind"]] += 1
        bases = []
        for t in ts:
            if t.get("variant") or not t.get("has_grader"):
                continue
            meta = oracles_mod.load(e, t["id"]) or {}
            bases.append({"task_id": t["id"], "feature": t.get("feature"), "oracle": meta.get("status", "none"),
                          "rows": t.get("rows") or {}, "variants": per_base.get(t["id"], {})})
        return {"clone": e.name, "clones": clones, "variants": vs, "bases": bases, "llm": bool(load_config()),
                "reachable": self.reachable(e.url), "noise_default": variants_mod.DEFAULT_NOISE,
                "op": self._op_view(f"variants:{e.name}")}

    @blocking
    def get_variant_menu(self, request: web.Request, body: dict[str, Any]) -> Any:
        e = self.entry(request.match_info["clone"])
        t = tasks_mod.get_task(e, request.match_info["task"])
        return {"task_id": t["id"], "menu": variants_mod.event_menu(e, client_for(e.name), t),
                "trace": variants_mod.base_trace(t["id"])}

    @blocking
    def post_variants(self, request: web.Request, body: dict[str, Any]) -> Any:
        """make (reactive | noise) for the given base tasks, or delete one variant."""
        e = self.entry(request.match_info["clone"])
        action = request.match_info["action"]
        if action == "delete":
            vid = str(body.get("id") or "")
            ok = variants_mod.delete(e, vid)
            if ok:
                oracles_dir = oracles_mod.oracle_dir(e, vid)
                if oracles_dir.exists():
                    import shutil

                    shutil.rmtree(oracles_dir)
            return {"deleted": ok}
        if action != "make":
            raise ValueError(f"unknown action {action}")
        kind = str(body.get("kind") or "")
        if kind not in variants_mod.KINDS:
            raise ValueError("kind is reactive or noise")
        ids = list(body.get("task_ids") or [])
        if not ids:
            raise ValueError("pick at least one base task")
        found = {tid: tasks_mod.get_task(e, tid) for tid in ids}
        llm = None
        if kind == "reactive":
            llm = variants_mod.drafting_llm()
            if llm is None:
                raise ValueError("reactive variants are drafted by the LLM (OPENAI_API_KEY in .env)")
            if not self.reachable(e.url):
                raise ValueError(f"{e.name} is not running; the event menu reads the running app")
        noise = {k: float(body[k]) for k in ("tool_failures", "busy") if body.get(k) not in (None, "")}

        def work(log: Callable[[str], None]) -> Any:
            out = []
            existing = variants_mod.specs(e)
            for tid, t in found.items():
                if kind == "noise":
                    spec = variants_mod.make_noise(e, t, noise or None, by="dashboard")
                    log(f"noise variant {spec['id'][:8]} of {tid[:8]}: {spec['title']}")
                    out.append({"base": tid, "status": "ok", "id": spec["id"]})
                else:
                    avoid = [ev.get("describe") for v in existing if v.get("base") == tid
                             for ev in v.get("events") or []]
                    log(f"drafting a reactive variant of {tid[:8]} ...")
                    r = variants_mod.draft_reactive(e, client_for(e.name), t, llm, avoid=avoid or None, log=log)
                    log(f"  {r['status']}: {r.get('why') or (r.get('event') or {}).get('describe') or ''}")
                    out.append({"base": tid, **{k: r.get(k) for k in ("status", "id", "why")}})
            return out
        return self._op(f"variants:{e.name}", f"make {kind} variants", body, work)

    @blocking
    def get_review(self, request: web.Request, body: dict[str, Any]) -> Any:
        clones = self._task_clones()
        clone = request.query.get("clone") or next((c for c in clones if "@tasks" in c), clones[0] if clones else None)
        if not clone:
            return {"clone": None, "clones": [], "rows": []}
        e = self.entry(clone)
        rows = review_mod.board(e)
        counts: dict[str, int] = {}
        bands: dict[str, int] = {}
        for r in rows:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
            b = str(r.get("band") or "no evaluation")
            bands[b] = bands.get(b, 0) + 1
        from ..llm import load_config

        return {"clone": e.name, "clones": clones, "rows": rows, "counts": counts, "bands": bands,
                "order": review_mod.STATUS_ORDER, "llm": bool(load_config()), "op": self._op_view(f"audit:{e.name}")}

    @blocking
    def get_review_item(self, request: web.Request, body: dict[str, Any]) -> Any:
        e = self.entry(request.match_info["clone"])
        t = tasks_mod.get_task(e, request.match_info["task"])
        d = Path(t["dir"])
        aux = json.loads((d / "auxiliary_data.json").read_text()) if (d / "auxiliary_data.json").exists() else {}
        st = review_mod.status(e, t, diff=review_mod.difficulty_index(e.name).get(t["id"]))
        base = None
        if t.get("variant"):
            b = next((x for x in tasks_mod.list_tasks(e) if x["id"] == t["variant"].get("base")), None)
            if b:
                base = {k: b.get(k) for k in ("id", "feature", "instructions", "source")}
        runs = review_mod._runs_index().get(t["id"], [])[:40]
        return {"clone": e.name, "task": {k: t.get(k) for k in ("id", "feature", "instructions", "starting_url", "source",
                                                                 "criteria", "tables", "rows", "runnable", "variant")},
                "grader_py": (d / "grader.py").read_text() if (d / "grader.py").exists() else None,
                "criteria": aux.get("evaluation_criterias") or [],
                "oracle": oracles_mod.load(e, t["id"], with_source=True), "base": base, "review": st,
                "runs": runs, "hashes": review_mod.content_hashes(e, t)}

    @blocking
    def post_review(self, request: web.Request, body: dict[str, Any]) -> Any:
        """decide (a person's audit decision on one task) | audit-llm (the automatic review of given tasks)."""
        e = self.entry(request.match_info["clone"])
        action = request.match_info["action"]
        if action == "decide":
            t = tasks_mod.get_task(e, str(body.get("task_id") or ""))
            rec = review_mod.decide(e, t, str(body.get("decision") or ""), str(body.get("by") or ""),
                                    str(body.get("notes") or ""))
            return {"audits": rec.get("audits")}
        if action != "audit-llm":
            raise ValueError(f"unknown action {action}")
        from ..llm import LLMClient, load_config

        cfg = load_config()
        if cfg is None:
            raise ValueError("the LLM audit needs OPENAI_API_KEY in .env")
        ids = list(body.get("task_ids") or [])
        if body.get("all"):
            ids = [r["task_id"] for r in review_mod.board(e) if r["gate"]["passed"]
                   and not (r.get("llm_audit") or {}).get("verdict")]
        found = {tid: tasks_mod.get_task(e, tid) for tid in ids}
        llm = variants_mod.drafting_llm() or LLMClient(cfg)  # judgement: the drafting model

        def work(log: Callable[[str], None]) -> Any:
            out = {}
            for tid, t in found.items():
                res = review_mod.llm_audit(e, t, llm)
                log(f"{tid[:8]} {res.get('verdict')}: {res.get('summary', '')[:160]}")
                out[tid] = res.get("verdict")
            return out
        return self._op(f"audit:{e.name}", "LLM audit", body, work)

    @blocking
    def get_datasets(self, request: web.Request, body: dict[str, Any]) -> Any:
        out = []
        for n in datasets_mod.names():
            try:
                s = datasets_mod.summary(n)
                s["op"] = self._op_view(f"dataset:{n}")
                out.append(s)
            except Exception as exc:
                out.append({"name": n, "error": f"{type(exc).__name__}: {exc}"})
        return {"datasets": out, "clones": self._task_clones(), "defaults": datasets_mod.DEFAULTS}

    @blocking
    def get_dataset(self, request: web.Request, body: dict[str, Any]) -> Any:
        name = request.match_info["name"]
        s = datasets_mod.summary(name)
        boards: dict[str, dict[str, Any]] = {}
        for c in sorted({i["clone"] for i in s["items"]}):
            try:
                boards[c] = {r["task_id"]: r for r in review_mod.board(self.entry(c))}
            except Exception:
                boards[c] = {}
        s["item_rows"] = [{**it, **{k: (boards.get(it["clone"], {}).get(it["task_id"]) or {}).get(k)
                                    for k in ("kind", "title", "status", "band", "solver", "gate")}}
                          for it in s["items"]]
        s["op"] = self._op_view(f"dataset:{name}")
        s["harbor"] = harbor_mod.HARBOR_BIN.exists()
        return s

    @blocking
    def get_dataset_version(self, request: web.Request, body: dict[str, Any]) -> Any:
        return datasets_mod.manifest(request.match_info["name"], request.match_info["version"])

    @blocking
    def post_datasets(self, request: web.Request, body: dict[str, Any]) -> Any:
        ds = datasets_mod.create(str(body.get("name") or ""), str(body.get("title") or ""),
                                 str(body.get("description") or ""), min_status=body.get("min_status") or None)
        return {"name": ds["name"], "canary": ds["canary"]}

    @blocking
    def post_dataset(self, request: web.Request, body: dict[str, Any]) -> Any:
        """items | build | export | check | run for one dataset."""
        name = request.match_info["name"]
        action = request.match_info["action"]
        if action == "items":
            add = list(body.get("add") or [])
            for spec in body.get("add_all") or []:  # {"clone", "filter": validated | approved | awaiting-audit+}
                e = self.entry(spec["clone"])
                for r in review_mod.board(e):
                    ok = r["gate"]["passed"] if spec.get("filter") == "validated" else \
                        r["status"] == "approved" if spec.get("filter") == "approved" else \
                        r["status"] in ("awaiting-audit", "approved")
                    if ok:
                        add.append({"clone": e.name, "task_id": r["task_id"]})
            ds = datasets_mod.update_items(name, add=add, remove=list(body.get("remove") or []))
            return {"items": len(ds["items"])}
        if action == "check":
            return datasets_mod.check(name, body.get("version") or None)
        if action == "build":
            return self._op(f"dataset:{name}", "build a version", body,
                            lambda log: {k: v for k, v in datasets_mod.build(
                                name, body.get("version") or None, str(body.get("notes") or ""), log=log).items()
                                if k in ("version", "counts", "changes", "excluded")})
        if action == "export":
            split = str(body.get("split") or "dev")
            return self._op(f"dataset:{name}", f"export {split}", body,
                            lambda log: datasets_mod.export(name, body.get("version") or None, split, log=log,
                                                            lint=bool(body.get("lint"))))
        if action == "run":
            if not self._docker_ok():
                raise ValueError("docker is not running (start Docker Desktop)")
            man = datasets_mod.manifest(name, body.get("version") or None)
            split = str(body.get("split") or "dev")
            path = datasets_mod.export_dir(name, man["version"], split)
            if not path.exists():
                raise ValueError(f"export the {split} split of {name}@{man['version']} first")
            agent = str(body.get("agent") or "oracle")
            return self._op(f"dataset:{name}", f"harbor run ({agent}, {split})", body,
                            lambda log: harbor_mod.run_path(path, agent, label=f"{name}-{man['version']}-{split}",
                                                            k=int(body.get("k") or 1),
                                                            concurrency=int(body.get("concurrency") or 3),
                                                            model=body.get("model") or None, log=log))
        raise ValueError(f"unknown action {action}")

    # ── wiring ─────────────────────────────────────────────────────────────
    def app(self) -> web.Application:
        app = web.Application(client_max_size=50 * 1024 ** 2)
        r = app.router
        r.add_get("/api/clones", self.get_clones)
        r.add_post("/api/clones/register", self.register)
        r.add_get("/api/repos/{repo}/branches", self.repo_branches)
        r.add_post("/api/clones/{name}/sandbox/start", self.sandbox_start)
        r.add_post("/api/clones/{name}/world/start", self.world_start)
        r.add_post("/api/clones/{name}/fire", self.fire_now)
        r.add_post("/api/clones/{name}/proxy/start", self.proxy_start)
        r.add_post("/api/clones/{name}/world/process", self.process_switch)
        r.add_get("/api/clones/{name}/changelog", self.clone_changelog)
        r.add_get("/api/clones/{name}/docker", self.docker_get)
        r.add_get("/api/clones/{name}/docker/logs/{service}", self.docker_logs)
        r.add_post("/api/clones/{name}/docker/{action}", self.docker_action)
        r.add_post("/api/clones/{name}/{kind}/stop", self.proc_stop)
        r.add_get("/api/clones/{name}/{kind}/log", self.proc_log)
        r.add_post("/api/clones/{name}/do/{what}", self.job_cmd)
        r.add_post("/api/clones/{name}/tasks/sync", self.tasks_sync)
        r.add_get("/api/clones/{name}/tasks", self.get_tasks)
        r.add_get("/api/clones/{name}/tasks/{task}", self.get_task)
        r.add_get("/api/clones/{name}/features", self.get_features)
        r.add_post("/api/clones/{name}/features", self.upload_features)
        r.add_post("/api/clones/{name}/features/generate", self.generate_tasks)
        r.add_get("/api/clones/{name}/features/suggested", self.suggested_features)
        r.add_post("/api/runs", self.post_runs)
        r.add_get("/api/runs", self.get_runs)
        r.add_get("/api/runs/{id}", self.get_run)
        r.add_post("/api/runs/{id}/{action}", self.run_action)
        r.add_get("/api/runs/{id}/features.md", self.run_features_md)
        r.add_get("/api/runs/{id}/changes", self.run_changes)
        r.add_get("/api/runs/{id}/files", self.run_files)
        r.add_get("/api/runs/{id}/files/{name}", self.run_file)
        r.add_get("/api/nav", self.get_nav)
        r.add_post("/api/evals", self.post_evals)
        r.add_get("/api/evals", self.get_evals)
        r.add_get("/api/evals/{id}", self.get_eval)
        r.add_post("/api/evals/{id}/cancel", self.eval_cancel)
        r.add_post("/api/evals/{id}/resume", self.eval_resume)
        r.add_get("/api/oracles", self.get_oracles)
        r.add_get("/api/oracles/jobs/{id}", self.get_oracle_job)
        r.add_get("/api/oracles/{clone}/{task}", self.get_oracle)
        r.add_post("/api/oracles/{clone}/{task}/run", self.run_oracle)
        r.add_post("/api/oracles/{clone}/{action}", self.post_oracles)
        r.add_get("/api/harbor", self.get_harbor)
        r.add_get("/api/harbor/jobs/{job}", self.get_harbor_job)
        r.add_get("/api/harbor/jobs/{job}/trials/{trial}", self.harbor_trial)
        r.add_get("/api/harbor/jobs/{job}/trials/{trial}/files/{path:.+}", self.harbor_trial_file)
        r.add_post("/api/harbor/{clone}/{action}", self.post_harbor)
        r.add_get("/api/variants", self.get_variants)
        r.add_get("/api/variants/{clone}/menu/{task}", self.get_variant_menu)
        r.add_post("/api/variants/{clone}/{action}", self.post_variants)
        r.add_get("/api/review", self.get_review)
        r.add_get("/api/review/{clone}/{task}", self.get_review_item)
        r.add_post("/api/review/{clone}/{action}", self.post_review)
        r.add_get("/api/datasets", self.get_datasets)
        r.add_post("/api/datasets", self.post_datasets)
        r.add_get("/api/datasets/{name}", self.get_dataset)
        r.add_get("/api/datasets/{name}/versions/{version}", self.get_dataset_version)
        r.add_post("/api/datasets/{name}/{action}", self.post_dataset)
        r.add_get("/api/metrics", self.get_metrics)
        r.add_get("/api/jobs", self.get_jobs)
        r.add_get("/api/jobs/{id}", self.get_job)
        r.add_get("/api/world-runs/{id}", self.world_run)
        r.add_get("/api/world-runs/{id}/files/{name}", self.world_run_file)

        async def index(_request: web.Request) -> web.StreamResponse:
            # stamp each asset with its modification time, so a browser never runs a stale app.js after an update
            text = (STATIC / "index.html").read_text()
            for name in ("app.js", "help.js", "style.css"):
                stamp = int((STATIC / name).stat().st_mtime)
                text = text.replace(f"/static/{name}\"", f"/static/{name}?v={stamp}\"")
            return web.Response(text=text, content_type="text/html", headers={"Cache-Control": "no-store"})
        r.add_get("/", index)
        r.add_static("/static/", STATIC, show_index=False)
        return app


def serve(port: int = 8700) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    print(f"World Driver dashboard: http://localhost:{port}/  (local only; Ctrl-C to stop)", flush=True)
    web.run_app(Dashboard().app(), host="127.0.0.1", port=port, print=None)
