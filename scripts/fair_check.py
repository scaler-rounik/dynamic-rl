"""Live check of fair grading with no LLM: queue a "by hand" run of the Zocdoc booking task, book a still-free slot
through the API as a person would (or find none), press grade, and print the fair grade.
Usage: .venv/bin/python scripts/fair_check.py <clone> <aim> [--seed N]
"""

from __future__ import annotations

import argparse
import json
import sys
import time

import httpx

DASH = "http://localhost:8700"
SLUG = "arash-nassim-yazd-md-684606"
TASK = "05e9ded4-f5e7-42a3-9f40-16e3b56b087b"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("clone")
    ap.add_argument("aim")
    ap.add_argument("--seed", type=int, default=1000)
    a = ap.parse_args()
    clones = httpx.get(f"{DASH}/api/clones", timeout=60).json()["clones"]
    api = f"http://localhost:{next(c for c in clones if c['name'] == a.clone)['api_port']}"
    r = httpx.post(f"{DASH}/api/runs", json={"clone": a.clone, "task_ids": [TASK], "doer": "human", "world": True,
                                             "aim": a.aim, "busy": 6, "seed": a.seed, "static_baseline": False,
                                             "explain": False, "controls": True, "fair": True}, timeout=60)
    r.raise_for_status()
    rid = r.json()["queued"][0]
    print("run", rid, flush=True)
    while True:
        st = httpx.get(f"{DASH}/api/runs/{rid}", timeout=60).json()
        if st["status"] == "waiting-for-person":
            break
        if st["status"] in ("done", "failed", "stopped"):
            sys.exit(f"run ended early: {st['status']} {st.get('error')}")
        time.sleep(1)
    # the person: look for a free slot of the doctor, book the first one
    booked = None
    days = httpx.get(f"{api}/api/directory/providers/{SLUG}/availability", timeout=30).json()
    for d in days:
        if not d.get("slot_count"):
            continue
        slots = httpx.get(f"{api}/api/directory/providers/{SLUG}/slots", params={"slot_date": d["date"]}, timeout=30).json()
        for s in slots:
            p = httpx.post(f"{api}/api/booking/drafts", json={"provider_slug": SLUG, "slot_id": s["id"],
                                                               "scheduled_at": f"{d['date']}T{s['time']}:00-04:00"},
                           timeout=30)
            if p.status_code < 400:
                booked = {"slot_id": s["id"], "date": d["date"], "time": s["time"]}
                break
        if booked:
            break
    print("free days left:", sum(1 for d in days if d.get("slot_count")), "booked:", booked, flush=True)
    httpx.post(f"{DASH}/api/runs/{rid}/grade", json={}, timeout=60)
    while True:
        st = httpx.get(f"{DASH}/api/runs/{rid}", timeout=60).json()
        if st["status"] in ("done", "failed", "stopped"):
            break
        time.sleep(1)
    f = st.get("fair") or {}
    print(json.dumps({"status": st["status"], "verdict": st.get("verdict"), "raw": (st.get("after") or {}).get("reward"),
                      "impact": (st.get("impact") or {}).get("level"), "aimed_events": st.get("aimed_events"),
                      "fair": {k: f.get(k) for k in ("verdict", "reward", "void", "neutral", "exhausted", "why")},
                      "met_world": f.get("met_world"), "collateral": f.get("collateral"),
                      "neutral": {k: (st.get("neutral") or {}).get(k) for k in ("undone", "kept", "errors")},
                      "world_only": ((st.get("controls") or {}).get("world_only") or {}).get("grade", {}).get("reward"),
                      "reward": st.get("reward"), "undo": st.get("undo"), "error": st.get("error")}, indent=1))


if __name__ == "__main__":
    main()
