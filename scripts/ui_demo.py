"""Human-visible demo through the live-update proxy, with before/after screenshots (Playwright, dev-only).

    .venv/bin/python scripts/ui_demo.py rl_zocdoc [--port 9080] [--keep]

Reads clones/<clone>/demo.yaml (data only). For each step it opens the page through the proxy, reads the watched
element, fires the world event(s) in-process, waits up to 10 s for the element to change *without a reload*,
and saves <step>-before.png / <step>-after.png in runs/demo-<clone>-<stamp>/. At the end everything since the
demo started (world events and the agent's setup calls) is undone, unless --keep.
"""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

import yaml
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "driver"))

from world_driver.clock import clone_now  # noqa: E402
from world_driver.engine import Engine  # noqa: E402
from world_driver.registry import RUNS_DIR, client_for, entry, load_env  # noqa: E402
from world_driver.undo import revert  # noqa: E402
from world_driver.world import load_world  # noqa: E402

READ = """(spec) => {
  const el = spec.css ? document.querySelector(spec.css)
    : [...document.querySelectorAll('body *')]
        .filter(e => e.innerText && e.innerText.replace(/\\s+/g, ' ').includes(spec.text))
        .sort((a, b) => a.innerText.length - b.innerText.length)[0];
  if (!el) return null;
  return spec.attr ? el.getAttribute(spec.attr) : el.innerText.replace(/\\s+/g, ' ').trim();
}"""


def resolve(value: Any, saved: dict[str, Any], client: Any) -> Any:
    if isinstance(value, str):
        m = re.fullmatch(r"\{sql: (.+)\}", value)
        if m:
            return client.scalar(m.group(1))
        return re.sub(r"\{(\w+)\.(\w+)\}", lambda k: str(saved[k.group(1)][k.group(2)]), value)
    if isinstance(value, dict):
        return {k: resolve(v, saved, client) for k, v in value.items()}
    return value


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("clone")
    ap.add_argument("--port", type=int, default=9080)
    ap.add_argument("--keep", action="store_true", help="leave the changes in place")
    args = ap.parse_args()
    load_env()
    e = entry(args.clone)
    spec = yaml.safe_load((e.dir / "demo.yaml").read_text())
    world = load_world(e)
    client = client_for(args.clone)
    start = client.marker()
    out = RUNS_DIR / f"demo-{args.clone}-{dt.datetime.now().strftime('%Y%m%d-%H%M%S')}"
    out.mkdir(parents=True)
    eng = Engine(e, world, client, mode="demo", seed=int(spec.get("seed", 7)), log=lambda _m: None)
    base = f"http://localhost:{args.port}"
    results = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
        for step in spec["steps"]:
            saved: dict[str, Any] = {}
            for call in step.get("before_api", []):
                r = client.t.request(call["method"], resolve(call["path"], saved, client),
                                     json=resolve(call.get("json"), saved, client))
                if call.get("save"):
                    saved[call["save"]] = r.json()
            page.goto(base + step["page"], wait_until="networkidle")
            page.wait_for_timeout(int(step.get("settle_ms", 1500)))
            page.evaluate("window.__wdDemoMark = 'same-document'")
            watch = step["watch"]
            before = page.evaluate(READ, watch)
            if watch.get("scroll"):
                page.evaluate(READ.replace("return spec.attr", "el.scrollIntoView({block:'center'}); return spec.attr"),
                              watch)
            page.screenshot(path=str(out / f"{step['name']}-before.png"))
            fired = []
            for _ in range(int(step["fire"].get("times", 1))):
                proc = copy.deepcopy(world.process(step["fire"]["process"]))
                if step["fire"].get("where"):
                    tgt = proc.setdefault("target", {})
                    tgt["where"] = f"({tgt['where']}) AND ({step['fire']['where']})" if tgt.get("where") \
                        else step["fire"]["where"]
                fired.append(eng.fire(proc, clone_now(world.clock, e), f"{proc['name']}#demo"))
            t0, after = time.time(), before
            while time.time() - t0 < 10 and after == before:
                page.wait_for_timeout(250)
                after = page.evaluate(READ, watch)
            seconds = round(time.time() - t0, 1)
            same_doc = page.evaluate("window.__wdDemoMark === 'same-document'")
            page.wait_for_timeout(600)
            page.screenshot(path=str(out / f"{step['name']}-after.png"))
            ok = after != before and same_doc
            results.append({"step": step["name"], "page": step["page"], "before": before, "after": after,
                            "changed_in_s": seconds if after != before else None, "no_reload": same_doc,
                            "pass": ok, "events": [{k: f[k] for k in ("process", "status", "actor", "target", "note")}
                                                   for f in fired]})
            print(f"{'PASS' if ok else 'FAIL'} {step['name']}: {before!r} -> {after!r} in {seconds}s, "
                  f"no reload: {same_doc}")
        browser.close()
    if not args.keep:
        undone = revert(client, client.since(start))
        print(f"undone: {undone.reverted} changes, change log back to {client.marker()} (was {start})")
    (out / "result.json").write_text(json.dumps({"clone": args.clone, "results": results}, indent=2, default=str))
    print(f"screenshots and result.json in {out.relative_to(ROOT)}")
    return 0 if all(r["pass"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
