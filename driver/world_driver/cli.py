"""`wd`: the World Driver command line."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import click

from . import baseline as baseline_mod
from .registry import load_env, load_registry


def _llm_writer(world):  # filled in by the LLM layer (M7); None means no LLM
    try:
        from .llm import writer_for
    except ImportError:
        return None
    return writer_for(world)


def _todo(what: str) -> None:
    raise click.ClickException(f"{what} is not built yet")


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
def main() -> None:
    """Make RL clone apps dynamic from the outside: other people and time keep changing their state."""
    load_env()


@main.command()
@click.argument("clone")
@click.option("--learn/--no-learn", default=True, show_default=True,
              help="Learn write templates by calling each write endpoint once as the agent (always undone).")
@click.option("--protect/--no-protect", default=True, show_default=True,
              help="Read grader tasks (read-only git) and write protected.json.")
def init(clone: str, learn: bool, protect: bool) -> None:
    """Discover building blocks and processes; write clones/<clone>/world.yaml (keeps overrides)."""
    import json

    from .discovery import Discovery
    from .registry import client_for, entry
    from .world import write_generated

    e = entry(clone)
    client = client_for(clone)
    d = Discovery(e, client)
    generated = d.run()
    path = write_generated(e, generated)
    (e.dir / "fingerprint.json").write_text(json.dumps(
        {**d.fingerprint(), "generated_at": generated["generated_at"]}, indent=2) + "\n")
    agent = generated["agent"]
    click.echo(f"{clone}: category {generated['category']}, clock {generated['clock']['mode']}, "
               f"refresh {generated['refresh']}, agent "
               f"{agent['table'] + '#' + str(agent['id']) if agent else 'none'}")
    for p in generated["processes"]:
        click.echo(f"  {'on ' if p['enabled'] else 'off'} {p['confidence']:.2f}  {p['name']:55} {p.get('reason', '')[:70]}")
    for s in generated["skipped"]:
        click.echo(f"  skip {s['table']}: {s['reason']}")
    for n in generated["notes"]:
        click.echo(f"  note: {n}")
    click.echo(f"wrote {path.relative_to(path.parents[2])} and fingerprint.json")
    if learn:
        from .clock import clone_now
        from .templates import Learner

        before = client.marker()
        result = Learner(client, agent, clone_now(generated["clock"], e)).learn()
        if client.marker() != before:
            click.echo(f"  note: someone else used the clone during learning (change log {before} -> {client.marker()}). "
                       f"Their changes were left alone, except any made inside one learning call (a few hundred ms), "
                       f"which was undone with it. For clean templates run `wd init` while nobody uses the clone.",
                       err=True)
        (e.dir / "templates.json").write_text(json.dumps(result, indent=2, default=str) + "\n")
        click.echo(f"learned {len(result['templates'])} write templates, skipped {len(result['skipped'])} "
                   f"(clones/{clone}/templates.json); every call was undone")
        for t in result["templates"]:
            click.echo(f"  learned {t['endpoint']:60} -> {', '.join(t['tables'])}")
        for s in result["skipped"]:
            click.echo(f"  skipped {s['endpoint']:60} {s['reason'][:90]}")
    if protect:
        from .protected import build_protected

        prot = build_protected(e, client)
        (e.dir / "protected.json").write_text(json.dumps(prot, indent=2, default=str) + "\n")
        click.echo(f"protected set: {len(prot['tasks'])} tasks, {sum(len(v) for v in prot['rows'].values())} rows "
                   f"in {len(prot['rows'])} tables (clones/{clone}/protected.json)")


@main.command()
@click.argument("clone")
@click.option("--ui", is_flag=True, help="Also check on screen through the proxy (needs Playwright).")
def check(clone: str, ui: bool) -> None:
    """Readiness check: apply one event per process, read it back through the API, undo."""
    from .readiness import Checker, ui_check, write_report
    from .registry import RUNS_DIR, ROOT, client_for, entry
    from .world import load_world

    e = entry(clone)
    world = load_world(e)
    for p in world.processes:  # re-check processes an earlier check disabled
        if p.pop("disabled_by", None) == "readiness check":
            p["enabled"] = True
    client = client_for(clone)
    start = client.marker()
    checker = Checker(e, world, client)
    procs = [p for p in world.enabled() if p["kind"] not in ("cascade", "talk")]
    results = []
    for p in procs:
        try:
            r = checker.check(p)
        except Exception as exc:  # never leave a half-checked event behind
            from .undo import revert as _revert

            _revert(client, client.since(start))
            r = {"process": p["name"], "kind": p["kind"], "pass": False, "status": "fail",
                 "evidence": f"check crashed: {type(exc).__name__}: {exc}"[:300], "reason": "bug in the check; undone"}
        results.append(r)
        click.echo(f"  {r['status']:10} {p['name']:52} {r['evidence'][:110]}")
    cascades = [p for p in world.enabled() if p["kind"] == "cascade"]
    for p in cascades:  # a cascade is checked through the process it follows
        parent = next((r for r in results if r["process"] == p.get("follows")), None)
        ok = bool(parent and parent["pass"] and parent.get("rows_changed", 0) > 1)
        status = "pass" if ok else ("no target" if parent and parent["status"] == "no target" else "fail")
        results.append({"process": p["name"], "kind": "cascade", "pass": ok, "status": status, "follows": p.get("follows"),
                        "evidence": f"fired with {p.get('follows')}: " + (parent or {}).get("evidence", "not run"),
                        "reason": "" if ok else "Checked through the process it follows; see that row."})
        click.echo(f"  {status:10} {p['name']:52} (with {p.get('follows')})")
    disabled = [p for p in world.processes if not p.get("enabled")]
    drift = checker.drift()
    ui_results = None
    if ui:
        port = 9180
        ui_results = ui_check(e, world, client, results, port, checker)
        for u in ui_results:
            click.echo(f"  ui {'pass' if u['pass'] else 'FAIL'} {u['process']:50} {u.get('page') or ''} {u.get('detail', '')}")
            u["screenshots"] = [str(Path(s).relative_to(ROOT)) for s in u.get("screenshots", [])]
    path = write_report(e, results, drift, disabled, ui_results)
    if client.marker() != start:
        click.echo(f"  note: someone else used the clone during the check (change log {start} -> {client.marker()}); "
                   f"each process's own writes were undone, their changes were left alone.", err=True)
    passed = sum(r["status"] == "pass" for r in results)
    click.echo(f"{passed}/{len(results)} processes pass; report: {path.relative_to(ROOT)}; change log back to {start}")


def _event_line(rec: dict) -> str:
    tgt = rec.get("target") or {}
    key = ",".join(f"{k}={v}" for k, v in (tgt.get("key") or {}).items())
    where = f"{tgt.get('table')}[{key}]" if tgt else ""
    text = "; ".join(f"{c}: {str(v.get('value', v))[:50]!r}" for c, v in (rec.get("text") or {}).items()
                     if isinstance(v, dict))
    return (f"{rec['at'][:19]} {rec['status']:6} {rec['process']:48} {rec.get('actor') or '':18} {where} "
            f"{len(rec.get('changes') or [])} rows {text} {rec.get('note') or ''}").rstrip()


@main.command()
@click.argument("clone")
@click.option("--mode", type=click.Choice(["live", "episode"]), default="live", show_default=True)
@click.option("--seed", type=int, default=None, help="Episode seed (default 42 in episode mode).")
@click.option("--duration", default=None, help="How long to run, e.g. 10m, 90s, 2h (virtual time).")
@click.option("--speed", type=float, default=1.0, show_default=True, help="Virtual seconds per real second.")
@click.option("--port", type=int, default=None, help="Also serve the live-update proxy on this port.")
@click.option("--start", default=None, help="Virtual start (ISO). Default: the clone's own now.")
@click.option("--instant", is_flag=True, help="Episode only: fire the schedule back to back, no waiting.")
@click.option("--quiet", is_flag=True, help="Do not print each event.")
@click.option("--busy", type=float, default=1.0, show_default=True,
              help="Multiply every rate (for demos); the pack's realistic numbers stay as they are.")
@click.option("--reply-in", default=None, metavar="MIN-MAX",
              help="Seconds before a person answers a DM or mention, e.g. 3-8 (default: the pack's talk delay).")
@click.option("--unprotected", is_flag=True,
              help="Fully dynamic: ignore protected.json, so the world may change rows grader tasks use; the impact "
                   "on those tasks is written to the run's impact.json (see `wd impact`).")
@click.option("--llm-text/--no-llm-text", default=None,
              help="The LLM writes people's text (messages, reviews) to fit where it lands. Default: on for live runs "
                   "when an LLM key is set, off for episodes.")
def run(clone: str, mode: str, seed: int | None, duration: str | None, speed: float, port: int | None,
        start: str | None, instant: bool, quiet: bool, busy: float, reply_in: str | None, unprotected: bool,
        llm_text: bool | None) -> None:
    """Run the world: live (always on) or episode (seeded, recorded, replayable)."""
    import json
    import signal
    import threading

    from .clock import parse_anchor
    from .engine import Engine, parse_duration
    from .registry import client_for, entry
    from .world import load_world

    if instant and mode != "episode":
        raise click.ClickException("--instant is for episodes")
    window = None
    if reply_in:
        try:
            lo, hi = (float(x) for x in reply_in.split("-", 1))
        except ValueError as exc:
            raise click.ClickException("--reply-in takes MIN-MAX seconds, e.g. 3-8") from exc
        if not 0 <= lo <= hi:
            raise click.ClickException("--reply-in needs 0 <= MIN <= MAX")
        window = (lo, hi)
    e = entry(clone)
    world = load_world(e)
    eng = Engine(e, world, client_for(clone), mode=mode, seed=seed, speed=speed, reply_in=window,
                 duration=parse_duration(duration), start=parse_anchor(start), instant=instant,
                 llm=_llm_writer(world), log=click.echo, busy=busy, protect=not unprotected, llm_text=llm_text)
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_a: stop.set())  # the dashboard stops runs with SIGTERM: finish cleanly
    if port:
        from .proxy import serve_in_thread

        serve_in_thread(e, world, port, stop)
        click.echo(f"live-update proxy: http://localhost:{port}/  (clone at {e.url})")
    try:
        summary = eng.run(should_stop=stop.is_set, on_event=None if quiet else (lambda r: click.echo(_event_line(r))))
    except KeyboardInterrupt:
        stop.set()
        summary = {"interrupted": True}
    stop.set()
    click.echo(json.dumps(summary, indent=2, default=str))
    if eng.run_dir:
        click.echo(f"run recorded in runs/{eng.run_id}/ (wd replay {eng.run_id}; wd reset {eng.run_id})")
        if unprotected:
            click.echo(f"impact on grader tasks: wd impact {eng.run_id}")


@main.command()
@click.argument("run_id")
@click.option("--limit", type=int, default=20, show_default=True, help="Tasks to list.")
def impact(run_id: str, limit: int) -> None:
    """Which grader tasks a run's world changes touched (target / related / context), from its recorded events."""
    import json

    from .impact import from_events
    from .registry import client_for, entry
    from .runs import load_meta, run_dir

    meta = load_meta(run_id)
    e = entry(meta["clone"])
    report = from_events(e, client_for(meta["clone"]), run_dir(run_id) / "events.jsonl")
    (run_dir(run_id) / "impact.json").write_text(json.dumps(report, indent=1, default=str) + "\n")
    c = report["counts"]
    click.echo(f"{run_id}: {report['world_changes']} world changes; {report['tasks_known']} tasks: "
               f"{c['target']} target, {c['related']} related, {c['context']} context, {c['untouched']} untouched")
    for task_id, t in list(report["tasks"].items())[:limit]:
        first = t["hits"][0]
        click.echo(f"  {t['level']:8} {task_id}  {t['count']:3} changes, e.g. {first['op']} {first['table']} "
                   f"{first['key']} by {first['actor']} {first.get('via', '')}")
    click.echo(f"written to runs/{run_id}/impact.json")


@main.command()
@click.argument("run_id")
def replay(run_id: str) -> None:
    """Revert to a recorded run's start (including agent and human changes since then) and re-apply its recorded
    operations."""
    import json

    from .runs import replay as do_replay

    click.echo(json.dumps(do_replay(run_id), indent=2))


@main.command()
@click.argument("clone")
@click.argument("process")
@click.option("--where", "pin", default=None, help="Extra SQL condition on the target, e.g. \"provider_id = 2752\".")
@click.option("--seed", type=int, default=None)
@click.option("--unprotected", is_flag=True, help="Fully dynamic: may change rows grader tasks use.")
@click.option("--llm-text/--no-llm-text", default=True, show_default=True,
              help="The LLM writes people's text (when a key is set).")
def fire(clone: str, process: str, pin: str | None, seed: int | None, unprotected: bool, llm_text: bool) -> None:
    """Fire one event of a process now (for demos and tests)."""
    import copy
    import json
    import time

    from .clock import clone_now
    from .engine import Engine
    from .registry import RUNS_DIR, client_for, entry
    from .world import load_world

    e = entry(clone)
    world = load_world(e)
    proc = copy.deepcopy(world.process(process))
    if pin:
        tgt = proc.setdefault("target", {})
        tgt["where"] = f"({tgt['where']}) AND ({pin})" if tgt.get("where") else pin
        tgt["pinned"] = True  # aimed by hand: not redirected to rows near the person
    eng = Engine(e, world, client_for(clone), mode="fire", seed=seed if seed is not None else int(time.time()),
                 record=False, llm=_llm_writer(world), log=lambda _m: None, protect=not unprotected, llm_text=llm_text)
    rec = eng.fire(proc, clone_now(world.clock, e), f"{process}#fire")
    log_dir = RUNS_DIR / f"{clone}-fire"
    log_dir.mkdir(parents=True, exist_ok=True)
    with (log_dir / "events.jsonl").open("a") as fh:
        fh.write(json.dumps(rec, default=str) + "\n")
    click.echo(_event_line(rec))
    if rec["status"] == "failed":
        raise SystemExit(1)


@main.command()
@click.argument("target")
@click.option("--all", "everything", is_flag=True,
              help="Also undo every agent and human change: a run back to its exact start, or a clone back to its "
                   "sandbox's start (every change in its change log).")
def reset(target: str, everything: bool) -> None:
    """Undo a run's world changes (TARGET = run id; --all: back to its exact start), or every driver change
    (TARGET = clone; --all: every change in its change log). People's own changes are kept unless --all."""
    from .registry import RUNS_DIR, load_registry
    from .runs import reset_clone, reset_run

    if (RUNS_DIR / target / "meta.json").exists():
        result = reset_run(target, everything=everything)
        what = (f"back to the exact start of run {target} ({result.people} agent/human changes undone too)"
                if everything else f"world changes of run {target} undone (people's changes kept)")
    elif target in load_registry() and everything:
        from .registry import client_for
        from .undo import revert

        client = client_for(target)
        result = revert(client, client.since(0), purge=True)
        what = f"every change in {target}'s change log undone (world, agent and people)"
    elif target in load_registry():
        result, what = reset_clone(target), f"every world:* change undone in {target}"
    else:
        raise click.ClickException(f"{target} is neither a run id in runs/ nor a clone in clones.yaml")
    click.echo(f"{what}: {result.reverted} reverted, {result.skipped} unchanged, {result.purged} change-log rows "
               f"removed, {len(result.errors)} errors")
    for err in result.errors[:10]:
        click.echo(f"  error: {err}")


@main.command()
@click.option("--port", type=int, default=8700, show_default=True)
def dashboard(port: int) -> None:
    """The local web dashboard: clones, sandboxes, worlds, tasks, FEATURES.md, runs and metrics (127.0.0.1 only)."""
    from .dashboard.server import serve

    serve(port)


@main.command()
@click.argument("clone")
@click.option("--port", type=int, default=9080, show_default=True)
def proxy(clone: str, port: int) -> None:
    """Serve the clone through a live-update proxy (pages refresh when the world changes)."""
    from .proxy import serve
    from .registry import entry
    from .world import load_world

    e = entry(clone)
    try:
        refresh = load_world(e).refresh
    except FileNotFoundError:
        refresh = "focus"
    click.echo(f"live-update proxy for {clone}: http://localhost:{port}/ -> {e.url} (refresh: {refresh}); Ctrl-C stops")
    serve(e, refresh, port)


@main.command()
def status() -> None:
    """Registered clones, whether they are up, and their world files."""
    import httpx

    for name, e in load_registry().items():
        try:
            up = httpx.get(e.url + "/api/health", timeout=3).status_code == 200
        except httpx.HTTPError:
            up = False
        files = sorted(p.name for p in e.dir.glob("*")) if e.dir.exists() else []
        click.echo(f"{name:20} {'up  ' if up else 'down'} {e.url:28} {', '.join(files) or '(no world files yet)'}")


@main.group()
def llm() -> None:
    """The optional LLM layer."""


@llm.command("test")
def llm_test() -> None:
    """Check the configured LLM answers (never prints the key)."""
    from .llm import LLMClient, load_config, parse_action
    from .registry import RUNS_DIR

    cfg = load_config()
    if cfg is None:
        click.echo("no LLM configured: llm.yaml provider is none, or its key_env is not set (put it in .env). "
                   "Everything still works: text uses seed_reuse/template and talk is off.")
        return
    client = LLMClient(cfg, RUNS_DIR / "llm-test.jsonl")
    system = 'Answer with exactly one JSON object: {"action": "none", "args": {}, "reason": "<three words>"}'
    t0 = __import__("time").monotonic()
    text = client.complete(system, "Say nothing.", purpose="wd llm test")
    ok = parse_action(text, ["none"]) is not None
    click.echo(f"{cfg.provider} {cfg.model}: {'answered with valid JSON' if ok else 'NO valid answer'} in "
               f"{__import__('time').monotonic() - t0:.1f}s (key from ${cfg.key_env}, not shown); "
               f"logged to runs/llm-test.jsonl")
    if not ok:
        raise SystemExit(1)


@main.group()
def oracle() -> None:
    """Reference solutions (oracles): reactive programs that do a task through the app's API (phase 3)."""


def _oracle_tasks(clone: str, task: str | None, all_tasks: bool) -> tuple[Any, list[dict[str, Any]]]:
    from . import oracles
    from .registry import entry

    e = entry(clone)
    ts = oracles.solvable_tasks(e)
    if all_tasks:
        return e, [t for t in ts if t["source"].startswith("branch:")] or ts
    if not task:
        raise click.UsageError("give a task id (or its first 8 characters), or --all")
    pick = [t for t in ts if t["id"].startswith(task)]
    if len(pick) != 1:
        raise click.UsageError(f"{task!r} matches {len(pick)} tasks")
    return e, pick


@oracle.command("list")
@click.argument("clone")
def oracle_list(clone: str) -> None:
    """Each task's oracle: none, draft, failed, validated (and its gate)."""
    from . import oracles
    from .registry import entry

    e = entry(clone)
    for row in oracles.summary(e, oracles.solvable_tasks(e)):
        g = row["gate"] or {}
        gate = (f"static {g.get('static')} nop {g.get('nop')} world-only {g.get('world_only')} dynamic "
                f"{g.get('dynamic_pass')}/{g.get('dynamic_runs')} voids {g.get('voids')}") if g.get("passed") is not None else ""
        click.echo(f"{row['task_id'][:8]}  {row['status']:9}  {(row['feature'] or '')[:46]:46}  {gate}")


@oracle.command("write")
@click.argument("clone")
@click.argument("task", required=False)
@click.option("--all", "all_tasks", is_flag=True, help="Every branch task of the clone.")
@click.option("--rounds", default=3, show_default=True, help="Drafts the LLM may make (first draft + repairs).")
@click.option("--repair", is_flag=True, help="Start from the saved oracle instead of a fresh draft.")
@click.option("--skip-validated", is_flag=True, help="With --all: leave validated oracles alone.")
def oracle_write(clone: str, task: str | None, all_tasks: bool, rounds: int, repair: bool, skip_validated: bool) -> None:
    """Draft an oracle with the LLM, then validate it (repairing it from the evidence when the gate fails)."""
    from . import oracles

    e, picked = _oracle_tasks(clone, task, all_tasks)
    for t in picked:
        if skip_validated and (oracles.load(e, t["id"]) or {}).get("status") == "validated":
            continue
        job = oracles.OracleJob(e, t, mode="repair" if repair else "write", rounds=rounds, log=click.echo)
        st = job.run()
        res = st.get("result") or {}
        click.echo(f"== {t['id'][:8]}: {'VALIDATED' if res.get('passed') else 'not validated'} ({res.get('why')}); "
                   f"{len(st['rounds'])} draft(s); job {job.id}")


@oracle.command("validate")
@click.argument("clone")
@click.argument("task", required=False)
@click.option("--all", "all_tasks", is_flag=True)
@click.option("--aims", default="light,heavy", show_default=True)
@click.option("--seeds", default=2, show_default=True)
@click.option("--policy", type=click.Choice(["step", "paused", "wall"]), default="step", show_default=True)
def oracle_validate(clone: str, task: str | None, all_tasks: bool, aims: str, seeds: int, policy: str) -> None:
    """Run the validation gate on saved oracles (no LLM needed)."""
    from . import oracles

    e, picked = _oracle_tasks(clone, task, all_tasks)
    for t in picked:
        if not oracles.load(e, t["id"]):
            click.echo(f"== {t['id'][:8]}: no oracle")
            continue
        job = oracles.OracleJob(e, t, mode="validate", log=click.echo,
                                gate_cfg={"aims": [a for a in aims.split(",") if a], "seeds": seeds, "policy": policy})
        st = job.run()
        res = st.get("result") or {}
        click.echo(f"== {t['id'][:8]}: {'PASSED' if res.get('passed') else 'FAILED'} ({res.get('why')})")


@main.group()
def variant() -> None:
    """Task variants (phase 4): event-reactive and noise versions of validated tasks."""


def _base_tasks(e: Any, task: str | None, all_tasks: bool, validated_only: bool = True) -> list[dict[str, Any]]:
    from . import oracles, tasks

    ts = [t for t in tasks.list_tasks(e) if t.get("has_grader") and not t.get("variant")]
    if validated_only:
        ts = [t for t in ts if (oracles.load(e, t["id"]) or {}).get("status") == "validated"]
    if all_tasks:
        return ts
    if not task:
        raise click.UsageError("give a base task id (or its first 8 characters), or --all")
    pick = [t for t in ts if t["id"].startswith(task)]
    if len(pick) != 1:
        raise click.UsageError(f"{task!r} matches {len(pick)} base tasks with a validated oracle")
    return pick


@variant.command("list")
@click.argument("clone")
def variant_list(clone: str) -> None:
    """The clone's variants: kind, base task, event, oracle status."""
    from . import variants
    from .registry import entry

    for v in variants.summary(entry(clone)):
        ev = "; ".join(e.get("describe") or e.get("name") for e in v.get("events") or []) or json_short(v.get("noise"))
        click.echo(f"{v['id'][:8]}  {v['kind']:8}  base {str(v['base'])[:8]}  oracle {v['oracle']:9}  {ev[:90]}")


def json_short(x: Any) -> str:
    import json

    return json.dumps(x)[:90] if x else ""


@variant.command("make")
@click.argument("clone")
@click.argument("task", required=False)
@click.option("--all", "all_tasks", is_flag=True, help="Every base task with a validated oracle.")
@click.option("--kind", type=click.Choice(["reactive", "noise"]), required=True)
@click.option("--tool-failures", default=0.1, show_default=True, help="noise: share of the doer's calls that fail.")
@click.option("--busy", default=20.0, show_default=True, help="noise: the world's background rate multiplier.")
def variant_make(clone: str, task: str | None, all_tasks: bool, kind: str, tool_failures: float, busy: float) -> None:
    """Author variants (reactive: the LLM picks an event from the world's menu; noise: no LLM). Then write or
    validate their oracles: `wd oracle write <clone> <variant id>` (noise variants start from the base's oracle:
    `wd oracle validate`)."""
    from . import variants
    from .registry import client_for, entry

    e = entry(clone)
    client = client_for(e.name)
    llm = None
    if kind == "reactive":
        llm = variants.drafting_llm()
        if llm is None:
            raise click.ClickException("reactive variants are drafted by the LLM: put a key in .env")
        click.echo(f"drafting with {llm.cfg.model}")
    existing = variants.specs(e)
    for t in _base_tasks(e, task, all_tasks):
        mine = [v for v in existing if v.get("base") == t["id"] and v.get("kind") == kind]
        if kind == "noise":
            spec = variants.make_noise(e, t, {"tool_failures": tool_failures, "busy": busy}, by="cli")
            click.echo(f"noise    {spec['id'][:8]} <- {t['id'][:8]} {spec['title'][:80]}")
        else:
            avoid = [ev.get("describe") for v in mine for ev in v.get("events") or []]
            r = variants.draft_reactive(e, client, t, llm, avoid=avoid or None, log=click.echo)
            click.echo(f"reactive {r.get('id', '-')[:8]} <- {t['id'][:8]} {r['status']}: "
                       f"{(r.get('why') or (r.get('event') or {}).get('describe') or '')[:100]}")


@main.group()
def review() -> None:
    """The review workflow (phase 4): author, gate, independent solver, LLM audit, human auditor."""


@review.command("board")
@click.argument("clone")
def review_board(clone: str) -> None:
    """Every task's review stage and difficulty band."""
    from . import review as review_mod
    from .registry import entry

    for r in review_mod.board(entry(clone)):
        click.echo(f"{r['task_id'][:8]}  {r['kind']:8}  {r['status']:22}  band {str(r.get('band')):18}  "
                   f"solver {r['solver']['passes']}/{r['solver']['runs']}  {(r.get('title') or '')[:60]}")


@review.command("audit-llm")
@click.argument("clone")
@click.argument("task", required=False)
@click.option("--all", "all_tasks", is_flag=True, help="Every task with a validated oracle.")
def review_audit_llm(clone: str, task: str | None, all_tasks: bool) -> None:
    """The automatic spec and cheat review (advice for the human auditor)."""
    from . import oracles, review as review_mod, tasks
    from .llm import LLMClient, load_config
    from .registry import entry

    cfg = load_config()
    if cfg is None:
        raise click.ClickException("the LLM audit needs a key in .env")
    e = entry(clone)
    ts = [t for t in tasks.list_tasks(e) if t.get("has_grader")]
    ts = [t for t in ts if (all_tasks and (oracles.load(e, t["id"]) or {}).get("status") == "validated")
          or (task and t["id"].startswith(task))]
    from . import variants

    llm = variants.drafting_llm() or LLMClient(cfg)  # judgement: the drafting model (gpt-4.1)
    for t in ts:
        res = review_mod.llm_audit(e, t, llm)
        click.echo(f"{t['id'][:8]}  {res.get('verdict')}: {res.get('summary', '')[:110]}")


@review.command("decide")
@click.argument("clone")
@click.argument("task")
@click.argument("decision", type=click.Choice(["approve", "changes", "reject"]))
@click.option("--by", required=True, help="Who decides (a person; only people approve).")
@click.option("--notes", default="")
def review_decide(clone: str, task: str, decision: str, by: str, notes: str) -> None:
    """Record a human auditor's decision on one task."""
    from . import review as review_mod, tasks
    from .registry import entry

    e = entry(clone)
    pick = [t for t in tasks.list_tasks(e) if t["id"].startswith(task)]
    if len(pick) != 1:
        raise click.UsageError(f"{task!r} matches {len(pick)} tasks")
    review_mod.decide(e, pick[0], decision, by, notes)
    click.echo(f"{pick[0]['id'][:8]}: {decision} by {by}")


@main.group()
def dataset() -> None:
    """Versioned dynamic datasets (phase 4): reviewed items, a canary, dev and held-out seeds, Harbor export."""


@dataset.command("create")
@click.argument("name")
@click.option("--title", default="")
@click.option("--description", default="")
@click.option("--min-status", type=click.Choice(["gated", "awaiting-audit", "approved"]), default="awaiting-audit",
              show_default=True, help="How far through review an item must be to go into a version.")
def dataset_create(name: str, title: str, description: str, min_status: str) -> None:
    from . import datasets

    ds = datasets.create(name, title, description, min_status=min_status)
    click.echo(f"dataset {ds['name']}: canary {ds['canary']}; {ds['seeds']['heldout']} held-out seeds drawn (secret)")


@dataset.command("add")
@click.argument("name")
@click.argument("clone")
@click.argument("tasks_", nargs=-1)
@click.option("--all-validated", is_flag=True, help="Every task of the clone with a validated oracle.")
def dataset_add(name: str, clone: str, tasks_: tuple[str, ...], all_validated: bool) -> None:
    from . import datasets, oracles, tasks
    from .registry import entry

    e = entry(clone)
    ts = [t for t in tasks.list_tasks(e) if t.get("has_grader")]
    if all_validated:
        pick = [t for t in ts if (oracles.load(e, t["id"]) or {}).get("status") == "validated"]
    else:
        pick = [t for t in ts if any(t["id"].startswith(x) for x in tasks_)]
    ds = datasets.update_items(name, add=[{"clone": e.name, "task_id": t["id"]} for t in pick])
    click.echo(f"{name}: {len(ds['items'])} items")


@dataset.command("build")
@click.argument("name")
@click.option("--version", default=None, help="MAJOR.MINOR.PATCH (default: chosen from the change).")
@click.option("--notes", default="")
def dataset_build(name: str, version: str | None, notes: str) -> None:
    """Freeze a version: manifest with hashes, review status, bands, seeds commitment."""
    from . import datasets

    man = datasets.build(name, version, notes, log=click.echo)
    click.echo(f"{name}@{man['version']}: {man['counts']}")


@dataset.command("export")
@click.argument("ref")
@click.option("--split", type=click.Choice(["dev", "heldout"]), default="dev", show_default=True)
@click.option("--lint", is_flag=True, help="harbor lint each task.")
def dataset_export(ref: str, split: str, lint: bool) -> None:
    """Harbor tasks for a version (NAME or NAME@VERSION)."""
    from . import datasets

    name, _, version = ref.partition("@")
    rec = datasets.export(name, version or None, split, log=click.echo, lint=lint)
    click.echo(f"{len(rec['tasks'])} tasks in {rec['dir']}; problems: {rec['problems'] or 'none'}")


@dataset.command("check")
@click.argument("ref")
def dataset_check(ref: str) -> None:
    """Is a version still what its manifest says (hashes, world, canary in every exported file)?"""
    import json

    from . import datasets

    name, _, version = ref.partition("@")
    click.echo(json.dumps(datasets.check(name, version or None), indent=1))


@main.command("world-serve")
def world_serve() -> None:
    """The world sidecar of an exported Harbor task (settings from WD_* environment variables)."""
    from . import world_serve as ws

    ws.serve(**ws.from_env())


@main.command("world-collect")
@click.argument("out", default="/evidence")
def world_collect(out: str) -> None:
    """Inside an exported task's world container: write the separate verifier's evidence to OUT."""
    import json as _json

    from . import world_serve as ws

    click.echo(_json.dumps(ws.collect_cli(out)))


@main.group()
def harbor() -> None:
    """Package tasks as Harbor tasks with the world as a sidecar, and run them with Harbor (phase 3)."""


@harbor.command("build")
@click.argument("clone")
@click.option("--only", type=click.Choice(["app", "world"]), default=None)
def harbor_build(clone: str, only: str | None) -> None:
    """Build the clone's app image and the world sidecar image (docker; reused while nothing changed)."""
    from . import harbor as hb
    from .registry import entry

    hb.build(entry(clone), log=click.echo, only=only)


@harbor.command("export")
@click.argument("clone")
@click.argument("task", required=False)
@click.option("--all", "all_tasks", is_flag=True, help="Every task with a validated oracle.")
@click.option("--seed", default=1000, show_default=True)
@click.option("--aim", type=click.Choice(["none", "light", "heavy", "all"]), default="light", show_default=True)
@click.option("--busy", default=6.0, show_default=True)
@click.option("--policy", type=click.Choice(["step", "paused", "wall"]), default="step", show_default=True)
@click.option("--lint/--no-lint", default=True, show_default=True, help="Run `harbor lint` on each exported task.")
def harbor_export(clone: str, task: str | None, all_tasks: bool, seed: int, aim: str, busy: float, policy: str,
                  lint: bool) -> None:
    """Write exports/harbor/<clone>/<task>/ (instruction, task.toml, compose, solution, verifier)."""
    from . import harbor as hb
    from . import oracles

    e, picked = _oracle_tasks(clone, task, all_tasks)
    if all_tasks:
        picked = [t for t in picked if (oracles.load(e, t["id"]) or {}).get("status") == "validated"]
    for t in picked:
        d = hb.export_task(e, t, seed=seed, aim=aim, busy=busy, policy=policy)
        line = f"exported {t['id'][:8]} -> {d}"
        if lint:
            res = hb.lint(d)
            line += f"  (harbor lint: {'ok' if res['ok'] else 'problems'})"
            if not res["ok"]:
                line += "\n" + res["output"]
        click.echo(line)


@harbor.command("run")
@click.argument("clone")
@click.option("--agent", "-a", default="oracle", show_default=True, help="oracle, nop, or any Harbor agent.")
@click.option("--model", "-m", default=None)
@click.option("--include", "-i", multiple=True, help="Task name glob (repeatable).")
@click.option("-k", default=1, show_default=True)
@click.option("--concurrency", "-n", default=3, show_default=True)
def harbor_run(clone: str, agent: str, model: str | None, include: tuple[str, ...], k: int, concurrency: int) -> None:
    """`harbor run` the exported tasks on local docker and print each trial's rewards."""
    from . import harbor as hb
    from .registry import entry

    res = hb.run(entry(clone), agent, include=list(include), k=k, concurrency=concurrency, model=model,
                 log=click.echo)
    for t in res["trials"]:
        r = t["rewards"]
        click.echo(f"{t['task']:60} reward {r.get('reward')} raw {r.get('raw')} neutral {r.get('neutral')} "
                   f"void {r.get('void')} {t['verdict'] or ''} {t['error'] or ''}")
    click.echo(f"job {res['job']}: {res['n']} trials, mean reward {res['mean_reward']}, errors {res['errors']}")


@main.command()
@click.argument("action", type=click.Choice(["take", "verify"]), default="verify")
def baseline(action: str) -> None:
    """Record or verify read-only baselines of every repo under ../dynamic-rl."""
    sys.exit(baseline_mod.main(["baseline", action]))


if __name__ == "__main__":
    main()
