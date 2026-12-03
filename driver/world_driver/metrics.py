"""Metrics for the dashboard, read from the local run records (nothing leaves the machine).

- world events: runs/<run>/events.jsonl (status, process, kind, actor), runs/<run>/meta.json
- LLM usage: every llm.jsonl under runs/ (world talk and text, the task agent, explanations, task generation):
  calls, errors, latency, tokens (from the provider's usage; estimated from text length when missing) and an
  estimated cost from per-model prices (llm.yaml `prices`, else the defaults below; an estimate, not a bill)
- live engines: runs/<run>/status.json written every second by a running engine (talk queue, upcoming events)
"""

from __future__ import annotations

import datetime as dt
import json
import os
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import yaml

from .registry import ROOT, RUNS_DIR

# USD per 1M tokens (input, output). Estimates for the dashboard only.
PRICES = {"gpt-4.1-mini": (0.40, 1.60), "gpt-4.1": (2.00, 8.00), "gpt-4.1-nano": (0.10, 0.40),
          "gpt-4o-mini": (0.15, 0.60), "gpt-4o": (2.50, 10.00)}
_cache: dict[str, tuple[float, int, Any]] = {}


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    st = path.stat()
    hit = _cache.get(str(path))
    if hit and hit[0] == st.st_mtime and hit[1] == st.st_size:
        return hit[2]
    rows = []
    for line in path.read_text(errors="replace").splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    _cache[str(path)] = (st.st_mtime, st.st_size, rows)
    return rows


def _prices() -> dict[str, tuple[float, float]]:
    out = dict(PRICES)
    path = ROOT / "llm.yaml"
    if path.exists():
        for model, p in ((yaml.safe_load(path.read_text()) or {}).get("prices") or {}).items():
            out[model] = (float(p.get("input", 0)), float(p.get("output", 0)))
    return out


def _purpose(p: str) -> str:
    p = (p or "").lower()
    for key in ("agent", "explain", "taskgen", "talk"):
        if p.startswith(key):
            return key
    return "text" if p.startswith("text") else (p.split()[0] if p else "other")


def _run_of(path: Path) -> tuple[str, str]:
    """(run id, kind) for an llm.jsonl path."""
    if path.parent.parent.name == "tasks":
        return path.parent.name, "task"
    return path.parent.name, "world"


def _clone_of(run_id: str, kind: str) -> str:
    base = RUNS_DIR / ("tasks" if kind == "task" else "") / run_id
    for name in ("run.json", "meta.json"):
        p = base / name
        if p.exists():
            try:
                return json.loads(p.read_text()).get("clone") or "?"
            except json.JSONDecodeError:
                pass
    return "?"


def llm_usage(recent: int = 60) -> dict[str, Any]:
    prices = _prices()
    calls: list[dict[str, Any]] = []
    for path in list(RUNS_DIR.glob("*/llm.jsonl")) + list((RUNS_DIR / "tasks").glob("*/llm.jsonl")):
        run_id, kind = _run_of(path)
        clone = _clone_of(run_id, kind)
        for r in _read_jsonl(path):
            u = r.get("usage")
            estimated = u is None
            if u is None:
                u = {"input": (len(r.get("system") or "") + len(r.get("user") or "")) // 4,
                     "output": len(r.get("response") or "") // 4}
            pin, pout = prices.get(r.get("model") or "", (0.0, 0.0))
            cost = u["input"] / 1e6 * pin + u["output"] / 1e6 * pout
            calls.append({"at": r.get("at"), "purpose": _purpose(r.get("purpose") or ""), "model": r.get("model"),
                          "clone": clone, "run": run_id, "run_kind": kind, "latency_s": r.get("latency_s"),
                          "input": u["input"], "output": u["output"], "estimated": estimated, "cost": cost,
                          "error": r.get("error")})
    calls.sort(key=lambda c: c["at"] or "")

    def agg(key: str) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = defaultdict(lambda: {"calls": 0, "errors": 0, "input": 0, "output": 0,
                                                              "cost": 0.0})
        for c in calls:
            a = out[c[key] or "?"]
            a["calls"] += 1
            a["errors"] += bool(c["error"])
            a["input"] += c["input"]
            a["output"] += c["output"]
            a["cost"] += c["cost"]
        return {k: {**v, "cost": round(v["cost"], 4)} for k, v in sorted(out.items())}

    lat = sorted(c["latency_s"] for c in calls if c["latency_s"] is not None)
    by_day: Counter[str] = Counter((c["at"] or "")[:10] for c in calls)
    return {"total": {"calls": len(calls), "errors": sum(bool(c["error"]) for c in calls),
                      "input": sum(c["input"] for c in calls), "output": sum(c["output"] for c in calls),
                      "cost_usd_estimate": round(sum(c["cost"] for c in calls), 4),
                      "estimated_tokens": sum(c["estimated"] for c in calls),
                      "latency_p50": lat[len(lat) // 2] if lat else None,
                      "latency_p95": lat[int(len(lat) * 0.95)] if lat else None},
            "by_purpose": agg("purpose"), "by_model": agg("model"), "by_clone": agg("clone"),
            "by_day": dict(sorted(by_day.items())), "recent": calls[-recent:][::-1],
            "prices_per_mtok": {k: list(v) for k, v in prices.items()}}


def world_events(recent: int = 80) -> dict[str, Any]:
    runs = []
    status: Counter[str] = Counter()
    by_process: dict[str, Counter[str]] = defaultdict(Counter)
    by_kind: Counter[str] = Counter()
    by_clone: dict[str, Counter[str]] = defaultdict(Counter)
    per_hour: Counter[str] = Counter()
    latest: list[dict[str, Any]] = []
    for meta_path in sorted(RUNS_DIR.glob("*/meta.json")):
        try:
            meta = json.loads(meta_path.read_text())
        except json.JSONDecodeError:
            continue
        ev_path = meta_path.parent / "events.jsonl"
        events = _read_jsonl(ev_path) if ev_path.exists() else []
        c = Counter(e.get("status") for e in events)
        runs.append({"run_id": meta.get("run_id"), "clone": meta.get("clone"), "mode": meta.get("mode"),
                     "protect": meta.get("protect", True), "seed": meta.get("seed"), "busy": meta.get("busy"),
                     "started": meta.get("started_wall"), "events": dict(c),
                     "world_changes": (meta.get("summary") or {}).get("world_changes"),
                     "impact": (meta.get("summary") or {}).get("impact"),
                     "ended": bool(meta.get("summary")) or not _is_live(meta_path.parent),
                     "stopped_without_summary": not meta.get("summary") and not _is_live(meta_path.parent),
                     "task_run": "-task-" in (meta.get("run_id") or "")})
        for e in events:
            st = e.get("status") or "?"
            status[st] += 1
            by_process[e.get("process") or "?"][st] += 1
            by_kind[e.get("kind") or "?"] += 1
            by_clone[meta.get("clone") or "?"][st] += 1
        started = meta.get("started_wall") or ""
        for e in events[-recent:]:
            latest.append({**{k: e.get(k) for k in ("id", "process", "kind", "status", "actor", "at", "note")},
                           "target": e.get("target"), "clone": meta.get("clone"), "run_id": meta.get("run_id"),
                           "started": started})
        for e in events:
            if started:
                per_hour[started[:13]] += 1
    latest.sort(key=lambda e: (e["started"], e["at"] or ""))
    return {"runs": runs[::-1], "status": dict(status), "by_kind": dict(by_kind),
            "by_process": {k: dict(v) for k, v in sorted(by_process.items())},
            "by_clone": {k: dict(v) for k, v in by_clone.items()}, "recent": latest[-recent:][::-1]}


def _is_live(run_dir: Path, max_age_s: float = 15.0) -> bool:
    p = run_dir / "status.json"
    if not p.exists():
        return False
    try:
        s = json.loads(p.read_text())
        age = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(s["updated_wall"])).total_seconds()
    except (json.JSONDecodeError, KeyError, ValueError):
        return False
    return not s.get("done") and age <= max_age_s and (bool(s.get("container")) or _alive(s.get("pid")))


def _alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError):
        return False


def live_engines(max_age_s: float = 15.0) -> list[dict[str, Any]]:
    out = []
    now = dt.datetime.now(dt.timezone.utc)
    for p in RUNS_DIR.glob("*/status.json"):
        try:
            s = json.loads(p.read_text())
            age = (now - dt.datetime.fromisoformat(s["updated_wall"])).total_seconds()
        except (json.JSONDecodeError, KeyError, ValueError):
            continue
        if s.get("done") or age > max_age_s:
            continue
        if not s.get("container") and not _alive(s.get("pid")):  # a container's pid is not this host's: freshness is
            continue  # the test (its status.json is rewritten every tick; a stopped container goes stale in 15 s)
        s["age_s"] = round(age, 1)
        out.append(s)
    return sorted(out, key=lambda s: s.get("clone") or "")
