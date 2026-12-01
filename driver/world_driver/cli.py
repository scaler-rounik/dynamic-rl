"""`wd`: the World Driver command line."""

from __future__ import annotations

import sys

import click

from . import baseline as baseline_mod
from .registry import load_env, load_registry


def _todo(what: str) -> None:
    raise click.ClickException(f"{what} is not built yet")


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
def main() -> None:
    """Make RL clone apps dynamic from the outside: other people and time keep changing their state."""
    load_env()


@main.command()
@click.argument("clone")
def init(clone: str) -> None:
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


@main.command()
@click.argument("clone")
@click.option("--ui", is_flag=True, help="Also check on screen through the proxy (needs Playwright).")
def check(clone: str, ui: bool) -> None:
    """Readiness check: apply one event per process, read it back through the API, undo."""
    _todo("check")


@main.command()
@click.argument("clone")
@click.option("--mode", type=click.Choice(["live", "episode"]), default="live", show_default=True)
@click.option("--seed", type=int, default=None, help="Episode seed (default 42 in episode mode).")
@click.option("--duration", default=None, help="How long to run, e.g. 10m, 90s, 2h (virtual time).")
@click.option("--speed", type=float, default=1.0, show_default=True, help="Virtual seconds per real second.")
@click.option("--port", type=int, default=None, help="Also serve the live-update proxy on this port.")
def run(clone: str, mode: str, seed: int | None, duration: str | None, speed: float, port: int | None) -> None:
    """Run the world: live (always on) or episode (seeded, recorded, replayable)."""
    _todo("run")


@main.command()
@click.argument("run_id")
def replay(run_id: str) -> None:
    """Revert to a recorded run's start and re-apply its recorded operations."""
    _todo("replay")


@main.command()
@click.argument("clone")
@click.argument("process")
def fire(clone: str, process: str) -> None:
    """Fire one event of a process now (for demos and tests)."""
    _todo("fire")


@main.command()
@click.argument("target")
def reset(target: str) -> None:
    """Undo everything since a run started (TARGET = run id), or every driver change (TARGET = clone)."""
    _todo("reset")


@main.command()
@click.argument("clone")
@click.option("--port", type=int, default=9080, show_default=True)
def proxy(clone: str, port: int) -> None:
    """Serve the clone through a live-update proxy (pages refresh when the world changes)."""
    _todo("proxy")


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
