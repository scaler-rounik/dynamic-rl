"""Print the M8 per-clone summary (markdown) from runs/generality/summary.json."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    summary = json.loads((ROOT / "runs" / "generality" / "summary.json").read_text())
    print("| clone | category | agent | clock / refresh | processes (on) | templates learned / skipped | "
          "protected (tasks → rows) | readiness: pass / no target / fail |")
    print("|---|---|---|---|---|---|---|---|")
    for name, r in summary.items():
        if r.get("error"):
            print(f"| {name} | – | – | – | – | – | – | not run: {r['error']} |")
            continue
        procs = r.get("processes") or []
        on = sum(p["enabled"] for p in procs)
        res = Counter(x["status"] for x in r.get("readiness") or [])
        agent = r.get("agent") or {}
        t = r.get("templates") or {}
        pr = r.get("protected") or {}
        print(f"| {name} | {r.get('category')} | {agent.get('table', 'none')} | {r.get('clock')} / {r.get('refresh')} | "
              f"{len(procs)} ({on}) | {t.get('learned', '–')} / {t.get('skipped', '–')} | "
              f"{pr.get('tasks', '–')} → {pr.get('rows', '–')} | {res.get('pass', 0)} / {res.get('no target', 0)} / "
              f"{res.get('fail', 0)} |")
    print()
    for name, r in summary.items():
        rows = [x for x in r.get("readiness") or [] if x["status"] != "pass"]
        passed = [x for x in r.get("readiness") or [] if x["status"] == "pass"]
        if passed:
            print(f"- **{name}** passes: " + "; ".join(f"`{x['process']}` ({x['evidence'][:90]})" for x in passed[:4]))
        reasons = Counter((x["status"], (x["evidence"] or "")[:70]) for x in rows)
        if reasons:
            print(f"- **{name}** other results: " + "; ".join(f"{n}× {s}: {e}" for (s, e), n in reasons.most_common(4)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
