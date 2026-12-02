"""Grader tasks: from a clone's atomic-feature-tasks branches (read-only git) and from uploaded FEATURES.md files.

Everything is copied under scaler-worlds/tasks/<clone>/ and stays local:
  branches/<branch>/grader/...    mirror of the branch's grader/ folder (git ls-tree + cat-file, read-only)
  generated/<set>/grader/...      tasks generated from an uploaded FEATURES.md (see features.py)
Grading runs the source's own grader/core.py (generated sets use the compatible shim) in a subprocess, on the
clone's /api/v2/state, exactly like the clone's grader/runner.py.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from . import repo as repo_mod
from .client import CloneClient
from .protected import _cat_batch
from .registry import ROOT, CloneEntry

TASKS_DIR = ROOT / "tasks"
SHIM = Path(__file__).parent / "grader_shim"
RUNNER = Path(__file__).parent / "grade_runner.py"
KINDS = ("tasks", "staging", "correct_tasks", "mcp")
KEEP = re.compile(r"^grader/(?:[^/]+\.py|src/.+\.py|features/FEATURES\.md|"
                  r"(?:tasks|staging|correct_tasks|mcp)/[^/]+/(?:task\.json|grader\.py|auxiliary_data\.json|"
                  r"verification\.json|__init__\.py))$")
DEFAULT_RESPONSE = "Task completed successfully."


def branch_slug(ref: str) -> str:
    return re.sub(r"^refs/(remotes/origin|heads)/", "", ref).replace("/", "__")


def branch_info(entry: CloneEntry) -> dict[str, Any]:
    """Is there an atomic-feature-tasks branch? (read-only: for-each-ref, log)"""
    out = []
    for ref in repo_mod.task_branches(entry.repo_path):
        sha, date, subject = repo_mod.git(entry.repo_path, "log", "-1", "--format=%H%x09%cI%x09%s", ref) \
            .strip().split("\t", 2)
        mirror = TASKS_DIR / entry.repo / "branches" / branch_slug(ref)
        stamp = mirror / ".commit"
        out.append({"ref": ref, "commit": sha, "date": date, "subject": subject,
                    "synced": stamp.exists() and stamp.read_text().strip() == sha})
    return {"present": bool(out), "branches": out}


def sync(entry: CloneEntry) -> dict[str, Any]:
    """Mirror each task branch's grader/ folder (only when the branch moved)."""
    info = branch_info(entry)
    for b in info["branches"]:
        if b["synced"]:
            continue
        files = [p for p in repo_mod.git(entry.repo_path, "ls-tree", "-r", "--name-only", b["ref"], "grader")
                 .splitlines() if KEEP.match(p)]
        blobs = _cat_batch(entry.repo_path, [f"{b['ref']}:{p}" for p in files])
        dest = TASKS_DIR / entry.repo / "branches" / branch_slug(b["ref"])
        tmp = dest.with_name(dest.name + ".tmp")
        shutil.rmtree(tmp, ignore_errors=True)
        for p in files:
            text = blobs.get(f"{b['ref']}:{p}")
            if text is None:
                continue
            target = tmp / p
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)
        (tmp / "grader").mkdir(parents=True, exist_ok=True)
        (tmp / ".commit").write_text(b["commit"] + "\n")
        shutil.rmtree(dest, ignore_errors=True)
        tmp.rename(dest)
        b["synced"] = True
        b["files"] = len(files)
    return info


def _sources(entry: CloneEntry) -> list[tuple[str, Path]]:
    base = TASKS_DIR / entry.repo
    out = [(f"branch:{p.name}", p) for p in sorted((base / "branches").glob("*")) if p.is_dir()
           and not p.name.endswith(".tmp")]
    out += [(f"generated:{p.name}", p) for p in sorted((base / "generated").glob("*"), reverse=True) if p.is_dir()]
    return out


def _protected(entry: CloneEntry) -> dict[str, Any]:
    path = entry.dir / "protected.json"
    return (json.loads(path.read_text()).get("tasks") or {}) if path.exists() else {}


def runnable(prot: dict[str, Any] | None, generated_check: dict[str, Any] | None = None) -> dict[str, Any]:
    """ok | partial | data-mismatch | unknown, from the grader's target constants found (or not) in the clone's DB."""
    if generated_check is not None:
        return generated_check
    if prot is None:
        return {"status": "unknown", "missing": [], "why": "not in protected.json (run wd init to refresh)"}
    missing = prot.get("missing") or []
    found = any(prot.get("rows", {}).values())
    if not missing:
        return {"status": "ok", "missing": []}
    if not found:
        return {"status": "data-mismatch", "missing": missing,
                "why": "the grader's target ids are not in this clone's database (the task was written for other data)"}
    return {"status": "partial", "missing": missing, "why": "some of the grader's target ids are not in the database"}


def list_tasks(entry: CloneEntry) -> list[dict[str, Any]]:
    prot = _protected(entry)
    seen: dict[str, dict[str, Any]] = {}
    for source, root in _sources(entry):
        for kind in KINDS:
            for tj in sorted((root / "grader" / kind).glob("*/task.json")):
                d = tj.parent
                if d.name in seen:
                    seen[d.name]["also_in"].append(source)
                    continue
                try:
                    task = json.loads(tj.read_text())
                    aux_path = d / "auxiliary_data.json"
                    aux = json.loads(aux_path.read_text()) if aux_path.exists() else {}
                except json.JSONDecodeError:
                    continue
                check_path = d / "check.json"  # written for generated tasks
                gen_check = json.loads(check_path.read_text()) if check_path.exists() else None
                seen[d.name] = {
                    "id": d.name, "source": source, "root": str(root), "dir": str(d), "kind": kind,
                    "instructions": task.get("instructions"), "simplified": task.get("simplified_instructions"),
                    "starting_url": task.get("starting_url"), "feature": task.get("task_core_feature"),
                    "extra_features": task.get("task_additional_features"), "category": task.get("task_category"),
                    "criteria": [c.get("name") for c in aux.get("evaluation_criterias") or []],
                    "has_grader": (d / "grader.py").exists(), "also_in": [],
                    "runnable": runnable(prot.get(d.name), gen_check),
                    "tables": (prot.get(d.name) or {}).get("tables") or [],
                    "rows": (prot.get(d.name) or {}).get("rows") or (gen_check or {}).get("rows") or {},
                }
    from . import variants  # phase 4: variants of these tasks (variants/<clone>/), graded with their base's grader

    for v in variants.as_tasks(entry, seen):
        seen.setdefault(v["id"], v)
    return list(seen.values())


def get_task(entry: CloneEntry, task_id: str) -> dict[str, Any]:
    for t in list_tasks(entry):
        if t["id"] == task_id:
            return t
    raise KeyError(f"no task {task_id} for {entry.name} (sync branches or generate tasks first)")


def fetch_state(client: CloneClient) -> bytes:
    """The state the graders read: GET /api/v2/state?scope=user (else /api/state)."""
    r = client.t.request("GET", "/api/v2/state", params={"scope": "user"}, timeout=180)
    if r.status_code == 404:
        r = client.t.request("GET", "/api/state", timeout=180)
    r.raise_for_status()
    return r.content


def grade(task: dict[str, Any], state: bytes, model_response: str = DEFAULT_RESPONSE) -> dict[str, Any]:
    """Run the task's grader on a state; {reward, criteria: [{name, passed, error?}], error, seconds}."""
    root = Path(task["root"])
    if task["source"].startswith("generated:") or not (root / "grader" / "core.py").exists():
        root = SHIM
    t0 = time.monotonic()
    try:
        proc = subprocess.run([sys.executable, "-I", str(RUNNER), str(root), task["dir"], model_response],
                              input=state, capture_output=True, timeout=300, cwd=str(root))
        lines = [x for x in proc.stdout.decode(errors="replace").splitlines() if x.startswith("{")]
        out = json.loads(lines[-1]) if lines else {
            "reward": 0.0, "criteria": [], "error": "grader printed no result: " + proc.stderr.decode()[-800:]}
    except subprocess.TimeoutExpired:
        out = {"reward": 0.0, "criteria": [], "error": "grader timed out after 300 s"}
    out["seconds"] = round(time.monotonic() - t0, 2)
    return out
