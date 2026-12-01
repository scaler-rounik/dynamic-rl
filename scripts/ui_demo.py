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
  let el = spec.css ? document.querySelector(spec.css)
    : [...document.querySelectorAll('body *')]
        .filter(e => e.innerText && e.innerText.replace(/\\s+/g, ' ').includes(spec.text))
        .sort((a, b) => a.innerText.length - b.innerText.length)[0];
  for (let i = 0; el && i < (spec.up || 0); i++) el = el.parentElement;
  if (!el) return null;
  if (spec.html) return el.outerHTML.replace(/src="[^"]*"/g, '').replace(/\\s+/g, ' ');
  if (spec.last) return el.innerText.replace(/\\s+/g, ' ').trim().slice(-spec.last);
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
            reload_mode = world.refresh == "reload"  # the live script reloads by itself once the page is idle
            t0, after = time.time(), before
            while time.time() - t0 < (20 if reload_mode else 10) and (after == before or not after):
                page.wait_for_timeout(250)
                try:
                    after = page.evaluate(READ, watch)
                except Exception:  # mid-reload
                    after = None
            seconds = round(time.time() - t0, 1)
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(1500)
            try:
                after = page.evaluate(READ, watch) or after  # the settled value, not a mid-reload blank
            except Exception:
                pass
            same_doc = page.evaluate("window.__wdDemoMark === 'same-document'")
            if reload_mode and not same_doc:
                same_doc = "reloaded by the live script (refresh: reload)"
            page.wait_for_timeout(600)
            page.screenshot(path=str(out / f"{step['name']}-after.png"))
            ok = bool(after) and after != before and bool(same_doc)
            if step.get("expect") == "event_text":  # the fired row's own text must be on the page now
                texts = [str(v["value"]) for f in fired for k, v in (f.get("text") or {}).items()
                         if not k.startswith("_") and v.get("value")]
                body = page.evaluate("document.body.innerText")
                def shown(t: str) -> str:  # rich-text JSON (e.g. {"ops": [{"insert": ...}]}) shows its strings
                    try:
                        leaves: list[str] = []

                        def walk(x: Any) -> None:
                            if isinstance(x, str):
                                leaves.append(x)
                            elif isinstance(x, dict):
                                [walk(v) for v in x.values()]
                            elif isinstance(x, list):
                                [walk(v) for v in x]

                        walk(json.loads(t))
                        t = max(leaves, key=len) if leaves else t
                    except (ValueError, TypeError):
                        pass
                    return t.strip().split("\n")[0][:60]

                ok = ok and bool(texts) and all(shown(t) in body for t in texts)
            results.append({"step": step["name"], "page": step["page"], "before": before, "after": after,
                            "changed_in_s": seconds if after != before else None, "no_reload": same_doc,
                            "pass": ok, "events": [{k: f[k] for k in ("process", "status", "actor", "target", "note")}
                                                   for f in fired]})
            show = (lambda v: (v[:70] + "...") if isinstance(v, str) and len(v) > 70 else v)
            print(f"{'PASS' if ok else 'FAIL'} {step['name']}: {show(before)!r} -> {show(after)!r} in {seconds}s, "
                  f"no manual reload: {same_doc}")
        browser.close()
    if not args.keep:
        undone = revert(client, client.since(start))
        print(f"undone: {undone.reverted} changes, change log back to {client.marker()} (was {start})")
    (out / "result.json").write_text(json.dumps({"clone": args.clone, "results": results}, indent=2, default=str))
    print(f"screenshots and result.json in {out.relative_to(ROOT)}")
    return 0 if all(r["pass"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
