"""Live check of the step time policy: the same seed and the same agent actions give the same world log.

Runs a driven world on a clone twice with one seed (N steps of S virtual seconds, a fixed agent action at one
step), undoing everything after each pass, then once with another seed, and compares the world logs (every event's
virtual time, process, status, target and note) and the checksums of the world's writes.
Usage: .venv/bin/python scripts/replay_check.py <clone> [--seed 7] [--steps 30] [--step 10] [--action "POST /path {json}"]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "driver"))

from world_driver.clock import clone_now  # noqa: E402
from world_driver.engine import Engine  # noqa: E402
from world_driver.registry import client_for, load_env, load_registry  # noqa: E402
from world_driver.undo import revert  # noqa: E402
from world_driver.world import load_world  # noqa: E402


def one_pass(entry, client, world, seed, steps, step, action, start):
    marker = client.marker()
    events = []
    eng = Engine(entry, world, client, mode="live", seed=seed, start=start, busy=6, protect=False, driven=True,
                 record=True, label="replay-check", log=lambda _m: None)
    eng.begin(lambda r: events.append({k: r.get(k) for k in ("at", "process", "status", "target", "note", "actor")}))
    acted = None
    for i in range(steps):
        if action and i == steps // 3:  # the "agent" acts once, at the same step every pass
            method, path, body = action
            r = client.t.request(method, path, json=body)
            acted = r.status_code
        eng.advance(step)
    summary = eng.end()
    undo = revert(client, client.since(marker))
    return events, summary, acted, undo, eng.run_id


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("clone")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--steps", type=int, default=30)
    ap.add_argument("--step", type=float, default=10.0)
    ap.add_argument("--action", default="")
    a = ap.parse_args()
    load_env()
    entry = load_registry()[a.clone]
    client = client_for(a.clone)
    world = load_world(entry)
    action = None
    if a.action:
        method, path, *rest = a.action.split(" ", 2)
        action = (method, path, json.loads(rest[0]) if rest else None)
    start = clone_now(world.clock, entry)
    base = client.marker()
    p1 = one_pass(entry, client, world, a.seed, a.steps, a.step, action, start)
    p2 = one_pass(entry, client, world, a.seed, a.steps, a.step, action, start)
    p3 = one_pass(entry, client, world, a.seed + 1, a.steps, a.step, action, start)
    left = len(client.since(base))
    same = p1[0] == p2[0] and p1[1]["checksums"] == p2[1]["checksums"]
    out = {"clone": a.clone, "seed": a.seed, "steps": a.steps, "step_s": a.step, "action": a.action or None,
           "events": [len(p[0]) for p in (p1, p2, p3)], "fired": [p[1]["events"] for p in (p1, p2, p3)],
           "world_changes": [p[1]["world_changes"] for p in (p1, p2, p3)],
           "action_status": [p[2] for p in (p1, p2, p3)],
           "same_seed_identical": same, "other_seed_differs": p1[0] != p3[0],
           "undo_errors": [len(p[3].errors) for p in (p1, p2, p3)], "changes_left_after": left,
           "world_runs": [p[4] for p in (p1, p2, p3)]}
    print(json.dumps(out, indent=1, default=str))
    sys.exit(0 if same and left == 0 else 1)


if __name__ == "__main__":
    main()
