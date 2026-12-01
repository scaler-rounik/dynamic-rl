"""`wd`: the World Driver command line."""

from __future__ import annotations

import sys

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
        assert client.marker() == before, "learning left change-log rows behind"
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
    _todo("check")


def _event_line(rec: dict) -> str:
    tgt = rec.get("target") or {}
    key = ",".join(f"{k}={v}" for k, v in (tgt.get("key") or {}).items())
    where = f"{tgt.get('table')}[{key}]" if tgt else ""
    text = "; ".join(f"{c}: {str(v['value'])[:50]!r}" for c, v in (rec.get("text") or {}).items())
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
def run(clone: str, mode: str, seed: int | None, duration: str | None, speed: float, port: int | None,
        start: str | None, instant: bool, quiet: bool) -> None:
    """Run the world: live (always on) or episode (seeded, recorded, replayable)."""
    import json
    import threading

    from .clock import parse_anchor
    from .engine import Engine, parse_duration
    from .registry import client_for, entry
    from .world import load_world

    if instant and mode != "episode":
        raise click.ClickException("--instant is for episodes")
    e = entry(clone)
    world = load_world(e)
    eng = Engine(e, world, client_for(clone), mode=mode, seed=seed, speed=speed,
                 duration=parse_duration(duration), start=parse_anchor(start), instant=instant,
                 llm=_llm_writer(world), log=click.echo)
    stop = threading.Event()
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


@main.command()
@click.argument("run_id")
def replay(run_id: str) -> None:
    """Revert to a recorded run's start and re-apply its recorded operations."""
    import json

    from .runs import replay as do_replay

    click.echo(json.dumps(do_replay(run_id), indent=2))


@main.command()
@click.argument("clone")
@click.argument("process")
@click.option("--where", "pin", default=None, help="Extra SQL condition on the target, e.g. \"provider_id = 2752\".")
@click.option("--seed", type=int, default=None)
def fire(clone: str, process: str, pin: str | None, seed: int | None) -> None:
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
    eng = Engine(e, world, client_for(clone), mode="fire", seed=seed if seed is not None else int(time.time()),
                 record=False, llm=_llm_writer(world), log=lambda _m: None)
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
def reset(target: str) -> None:
    """Undo everything since a run started (TARGET = run id), or every driver change (TARGET = clone)."""
    from .registry import RUNS_DIR, load_registry
    from .runs import reset_clone, reset_run

    if (RUNS_DIR / target / "meta.json").exists():
        result, what = reset_run(target), f"back to the start of run {target}"
    elif target in load_registry():
        result, what = reset_clone(target), f"every world:* change undone in {target}"
    else:
        raise click.ClickException(f"{target} is neither a run id in runs/ nor a clone in clones.yaml")
    click.echo(f"{what}: {result.reverted} reverted, {result.skipped} unchanged, {result.purged} change-log rows "
               f"removed, {len(result.errors)} errors")
    for err in result.errors[:10]:
        click.echo(f"  error: {err}")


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
    _todo("llm test")


@main.command()
@click.argument("action", type=click.Choice(["take", "verify"]), default="verify")
def baseline(action: str) -> None:
    """Record or verify read-only baselines of every repo under ../dynamic-rl."""
    sys.exit(baseline_mod.main(["baseline", action]))


if __name__ == "__main__":
    main()
