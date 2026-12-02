"""Versioned dynamic datasets (phase 4): a reviewed set of tasks, frozen as a version, with a canary and
held-out seeds (research §3 step 8: pinned images, a canary string, fresh or held-out data).

A dataset is defined in datasets/<name>/dataset.json (committed):
  {name, title, description, canary, created_at, items: [{clone, task_id}], seeds: {dev: [...], heldout: n},
   min_status, policy, aims, busy}
`wd dataset build <name>` freezes a version in datasets/<name>/versions/<version>/manifest.json (committed):
  - every item with its kind (base / reactive / noise), base task, feature, review status and difficulty band,
    the sha256 of its instruction, grader, criteria, variant spec and oracle, its task events and noise, the
    world's sha256 and the app/world image ids it was validated against;
  - the items left out, and why (not reviewed far enough, no validated oracle, not runnable);
  - the canary GUID (one per dataset, never changes);
  - seeds: dev seeds are public (each item gets one, round-robin); held-out seeds are secret: they are drawn once
    and kept in state/datasets/<name>/heldout.json (gitignored), and the manifest holds only their count and a
    commitment (sha256 of a salt + the seeds), so a published dataset cannot be tuned to the held-out worlds and the
    holder can later prove which seeds were used;
  - the version: semantic, chosen from the change against the previous version unless given (major: an item was
    removed or changed; minor: items added; patch: only metadata).
`wd dataset export <name>@<version> --split dev|heldout` writes Harbor tasks under exports/datasets/ (gitignored),
one per item, seeded from its split, with the canary in every file but instruction.md, plus a README (dataset card).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import secrets
import shutil
import uuid
from pathlib import Path
from typing import Any, Callable

from . import oracles
from . import review as review_mod
from . import tasks as tasks_mod
from .registry import ROOT, client_for, entry as registry_entry
from .world import load_world

DATASETS = ROOT / "datasets"
STATE = ROOT / "state" / "datasets"
EXPORT_ROOT = ROOT / "exports" / "datasets"
NAME = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")
SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
# how far through review an item must be to go into a version; a person decides "approved". Rejected items and
# items a person sent back for changes never go in.
ALLOWED = {"gated": ("awaiting-solver", "awaiting-audit", "approved", "changes-since-approval"),
           "awaiting-audit": ("awaiting-audit", "approved", "changes-since-approval"),
           "approved": ("approved",)}
MIN_STATUS = tuple(ALLOWED)
DEFAULTS = {"seeds": {"dev": [1000, 1001, 1002, 1003, 1004], "heldout": 5}, "min_status": "awaiting-audit",
            "policy": "step", "aims": ["light"], "busy": 6.0}


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def path_of(name: str) -> Path:
    return DATASETS / name / "dataset.json"


def load(name: str) -> dict[str, Any]:
    p = path_of(name)
    if not p.exists():
        raise KeyError(f"no dataset {name!r}")
    return json.loads(p.read_text())


def save(ds: dict[str, Any]) -> None:
    p = path_of(ds["name"])
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(ds, indent=1, ensure_ascii=False) + "\n")


def names() -> list[str]:
    return sorted(p.parent.name for p in DATASETS.glob("*/dataset.json"))


def create(name: str, title: str = "", description: str = "", items: list[dict[str, str]] | None = None,
           **settings: Any) -> dict[str, Any]:
    if not NAME.match(name):
        raise ValueError("a dataset name is 2-41 lowercase letters, digits or dashes")
    if path_of(name).exists():
        raise ValueError(f"dataset {name!r} already exists")
    ds = {"name": name, "title": title or name, "description": description, "canary": str(uuid.uuid4()),
          "created_at": _now(), "items": [], **json.loads(json.dumps(DEFAULTS))}
    ds.update({k: v for k, v in settings.items() if k in DEFAULTS and v is not None})
    for it in items or []:
        _add(ds, it)
    save(ds)
    _heldout(ds)  # draw the secret seeds once, now
    return ds


def _add(ds: dict[str, Any], item: dict[str, str]) -> bool:
    key = (item["clone"], item["task_id"])
    if any((x["clone"], x["task_id"]) == key for x in ds["items"]):
        return False
    ds["items"].append({"clone": item["clone"], "task_id": item["task_id"]})
    return True


def update_items(name: str, add: list[dict[str, str]] | None = None, remove: list[dict[str, str]] | None = None
                 ) -> dict[str, Any]:
    ds = load(name)
    for it in add or []:
        _add(ds, it)
    drop = {(x["clone"], x["task_id"]) for x in remove or []}
    ds["items"] = [x for x in ds["items"] if (x["clone"], x["task_id"]) not in drop]
    save(ds)
    return ds


def _heldout(ds: dict[str, Any]) -> dict[str, Any]:
    """The secret held-out seeds (drawn once per dataset; never committed, never exported in a dev split)."""
    p = STATE / ds["name"] / "heldout.json"
    if p.exists():
        return json.loads(p.read_text())
    n = int((ds.get("seeds") or {}).get("heldout") or 0)
    dev = set((ds.get("seeds") or {}).get("dev") or [])
    rng = secrets.SystemRandom()
    seeds: list[int] = []
    while len(seeds) < n:
        s = rng.randrange(100_000, 1_000_000)
        if s not in dev and s not in seeds:
            seeds.append(s)
    rec = {"salt": secrets.token_hex(16), "seeds": seeds, "created_at": _now()}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rec, indent=1) + "\n")
    p.chmod(0o600)
    return rec


def commitment(held: dict[str, Any]) -> str:
    return _sha((held["salt"] + json.dumps(held["seeds"])).encode())


# ── freezing a version ─────────────────────────────────────────────────────

def _task_index(clones: set[str]) -> dict[tuple[str, str], tuple[Any, dict[str, Any]]]:
    out = {}
    for c in clones:
        e = registry_entry(c)
        for t in tasks_mod.list_tasks(e):
            out[(c, t["id"])] = (e, t)
    return out


def item_record(entry: Any, task: dict[str, Any], diffs: dict[str, Any], images: dict[str, Any],
                world_sha: str) -> dict[str, Any]:
    d = Path(task["dir"])
    files = {}
    for f in ("task.json", "grader.py", "auxiliary_data.json"):
        if (d / f).exists():
            files[f] = _sha((d / f).read_bytes())
    meta = oracles.load(entry, task["id"]) or {}
    variant = task.get("variant") or {}
    st = review_mod.status(entry, task, diff=diffs.get(task["id"]))
    rec = {
        "clone": entry.name, "task_id": task["id"], "kind": variant.get("kind") or "base",
        "base": variant.get("base"), "feature": task.get("feature"), "title": variant.get("title") or task.get("feature"),
        "source": task.get("source"), "instruction": task.get("instructions"),
        "sha256": {**files, "oracle.py": meta.get("validated_sha256") or meta.get("sha256"),
                   "variant": _sha(json.dumps({k: variant.get(k) for k in ("kind", "base", "events", "noise")},
                                              sort_keys=True).encode()) if variant else None},
        "events": variant.get("events") or [], "noise": variant.get("noise") or {},
        "pattern": variant.get("pattern"),
        "review": {"status": st["status"], "gate": st["gate"]["passed"], "solver_passes": st["solver"]["passes"],
                   "llm_audit": (st.get("llm_audit") or {}).get("verdict"),
                   "approved_by": next((a["by"] for a in reversed(st["audits"]) if a["decision"] == "approve"), None)},
        "difficulty": {"band": st.get("band"), **({k: (st.get("difficulty") or {}).get(k) for k in
                                                   ("pass1", "n", "by", "eval_id")} if st.get("difficulty") else {})},
        "world_sha256": world_sha, "images": {k: (v or {}).get("id") for k, v in images.items()},
        "oracle_gate": {k: (meta.get("gate") or {}).get(k) for k in ("passed", "dynamic_pass", "dynamic_runs",
                                                                     "static_oracle", "voids")},
    }
    return rec


def _bump(prev: dict[str, Any] | None, items: list[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
    if not prev:
        return "1.0.0", {"added": [i["task_id"] for i in items], "removed": [], "changed": []}
    old = {(i["clone"], i["task_id"]): i for i in prev["items"]}
    new = {(i["clone"], i["task_id"]): i for i in items}
    added = [k[1] for k in new if k not in old]
    removed = [k[1] for k in old if k not in new]
    changed = [k[1] for k in new if k in old and new[k]["sha256"] != old[k]["sha256"]]
    major, minor, patch = (int(x) for x in SEMVER.match(prev["version"]).groups())  # type: ignore[union-attr]
    if removed or changed:
        v = f"{major + 1}.0.0"
    elif added:
        v = f"{major}.{minor + 1}.0"
    else:
        v = f"{major}.{minor}.{patch + 1}"
    return v, {"added": added, "removed": removed, "changed": changed}


def versions(name: str) -> list[str]:
    vs = [p.parent.name for p in (DATASETS / name / "versions").glob("*/manifest.json")]
    return sorted(vs, key=lambda v: tuple(int(x) for x in SEMVER.match(v).groups()) if SEMVER.match(v) else (0, 0, 0))


def manifest(name: str, version: str | None = None) -> dict[str, Any]:
    vs = versions(name)
    if not vs:
        raise KeyError(f"dataset {name!r} has no version yet")
    v = version or vs[-1]
    return json.loads((DATASETS / name / "versions" / v / "manifest.json").read_text())


def build(name: str, version: str | None = None, notes: str = "", log: Callable[[str], None] = print
          ) -> dict[str, Any]:
    """Freeze a version: every item that is far enough through review, with hashes and seeds."""
    from . import harbor

    ds = load(name)
    held = _heldout(ds)
    clones = {it["clone"] for it in ds["items"]}
    index = _task_index(clones)
    min_status = ds.get("min_status") or DEFAULTS["min_status"]
    allowed = list(ALLOWED.get(min_status) or ALLOWED["awaiting-audit"])
    diffs = {c: review_mod.difficulty_index(c) for c in clones}
    worlds = {c: load_world(registry_entry(c)).sha256 for c in clones}
    images = {c: harbor.image_tags(registry_entry(c)) for c in clones}
    items, excluded = [], []
    dev = list((ds.get("seeds") or {}).get("dev") or [1000])
    for it in ds["items"]:
        got = index.get((it["clone"], it["task_id"]))
        if got is None:
            excluded.append({**it, "why": "not found in the clone's task list"})
            continue
        e, t = got
        rec = item_record(e, t, diffs[e.name], images[e.name], worlds[e.name])
        if rec["review"]["status"] not in allowed:
            excluded.append({**it, "kind": rec["kind"], "title": rec["title"],
                             "why": f"review status {rec['review']['status']} (needs {' or '.join(allowed)})"})
            continue
        if (t.get("runnable") or {}).get("status") == "data-mismatch":
            excluded.append({**it, "why": "data-mismatch: the grader's target ids are not in the data"})
            continue
        rec["seeds"] = {"dev": dev[len(items) % len(dev)]}
        items.append(rec)
        log(f"  {rec['kind']:9} {t['id'][:8]} {rec['review']['status']:15} {rec['title'][:70]}")
    vs = versions(name)
    prev = manifest(name, vs[-1]) if vs else None
    auto, changes = _bump(prev, items)
    version = version or auto
    if not SEMVER.match(version):
        raise ValueError("a version is MAJOR.MINOR.PATCH")
    if version in vs:
        raise ValueError(f"version {version} exists; versions are immutable")
    counts: dict[str, Any] = {"items": len(items), "excluded": len(excluded), "by_kind": {}, "by_clone": {},
                              "by_band": {}, "by_review": {}}
    for r in items:
        for key, val in (("by_kind", r["kind"]), ("by_clone", r["clone"]),
                         ("by_band", r["difficulty"]["band"] or "no evaluation"),
                         ("by_review", r["review"]["status"])):
            counts[key][str(val)] = counts[key].get(str(val), 0) + 1
    man = {"name": name, "title": ds.get("title"), "description": ds.get("description"), "version": version,
           "previous": prev["version"] if prev else None, "changes": changes, "created_at": _now(),
           "notes": notes, "canary": ds["canary"],
           "canary_string": harbor.CANARY_LINE.format(guid=ds["canary"]),
           "settings": {k: ds.get(k) for k in ("policy", "aims", "busy", "min_status")},
           "seeds": {"dev": dev, "heldout": {"n": len(held["seeds"]), "commitment": commitment(held),
                                             "how": "sha256(salt + json(seeds)); seeds and salt are kept by the "
                                                    "dataset's owner in state/datasets/<name>/heldout.json"}},
           "worlds": worlds, "images": {c: {k: (v or {}).get("tag") for k, v in im.items()} for c, im in images.items()},
           "counts": counts, "items": items, "excluded": excluded}
    d = DATASETS / name / "versions" / version
    d.mkdir(parents=True, exist_ok=True)
    (d / "manifest.json").write_text(json.dumps(man, indent=1, ensure_ascii=False, default=str) + "\n")
    log(f"{name}@{version}: {len(items)} items, {len(excluded)} left out")
    return man


# ── export to Harbor ───────────────────────────────────────────────────────

def export_dir(name: str, version: str, split: str) -> Path:
    return EXPORT_ROOT / f"{name}@{version}" / split


def export(name: str, version: str | None = None, split: str = "dev", log: Callable[[str], None] = print,
           lint: bool = False) -> dict[str, Any]:
    """Harbor tasks for every item of a version. dev: the public seeds; heldout: the secret seeds (local only)."""
    from . import harbor

    man = manifest(name, version)
    if split not in ("dev", "heldout"):
        raise ValueError("split is dev or heldout")
    ds = load(name)
    held = _heldout(ds)
    if split == "heldout" and commitment(held) != man["seeds"]["heldout"]["commitment"]:
        raise RuntimeError("the held-out seeds on this machine do not match the version's commitment")
    out = export_dir(name, man["version"], split)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    index = _task_index({i["clone"] for i in man["items"]})
    rows, problems = [], []
    for n, item in enumerate(man["items"]):
        e, t = index.get((item["clone"], item["task_id"])) or (None, None)
        if t is None:
            problems.append(f"{item['task_id'][:8]}: no longer in the task list")
            continue
        now = item_record(e, t, {}, {}, item["world_sha256"])["sha256"]
        if now != item["sha256"]:
            problems.append(f"{item['task_id'][:8]}: its files changed since {man['version']} (build a new version)")
            continue
        seed = item["seeds"]["dev"] if split == "dev" else held["seeds"][n % len(held["seeds"])]
        aim = (man["settings"].get("aims") or ["light"])[0]
        folder = f"{item['clone'].replace('@', '-')}-{item['kind']}-{item['task_id'][:8]}"
        d = harbor.export_task(e, t, seed=seed, aim=aim, busy=float(man["settings"].get("busy") or 6.0),
                               policy=man["settings"].get("policy") or "step", out_dir=out / folder,
                               canary=man["canary"], task_name=f"scaler-worlds/{name}-{folder}",
                               version=man["version"], extra_meta={
                                   "dataset": name, "dataset_version": man["version"], "split": split,
                                   "item_kind": item["kind"], "difficulty_band": str(item["difficulty"]["band"])})
        if split == "heldout":  # the seed must not be readable from the task's metadata
            toml = (d / "task.toml").read_text()
            (d / "task.toml").write_text(re.sub(r"^world_seed = \d+$", "world_seed = \"held-out\"", toml, flags=re.M))
            meta = json.loads((d / "tests" / "meta.json").read_text())
            meta["seed"] = "held-out"
            (d / "tests" / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
        missing = harbor.canary_missing(d, man["canary"])
        if missing:
            problems.append(f"{folder}: canary missing in {', '.join(missing[:4])}")
        row = {"folder": folder, "task_id": item["task_id"], "kind": item["kind"], "clone": item["clone"],
               "seed": seed if split == "dev" else "held-out"}
        if lint:
            row["lint"] = harbor.lint(d)["ok"]
        rows.append(row)
        log(f"  {folder} (seed {row['seed']})")
    card = dataset_card(man, split)
    (out / "README.md").write_text(card)
    if split == "dev":
        (out / "manifest.json").write_text(json.dumps({k: v for k, v in man.items()}, indent=1, default=str) + "\n")
    rec = {"name": name, "version": man["version"], "split": split, "dir": str(out), "tasks": rows,
           "problems": problems, "at": _now()}
    (out.parent / f"export-{split}.json").write_text(json.dumps(rec, indent=1) + "\n")
    return rec


def dataset_card(man: dict[str, Any], split: str) -> str:
    c = man["counts"]
    lines = [f"<!-- {man['canary_string']} -->", f"# {man['title']} ({man['name']}@{man['version']}, {split} split)",
             "", man.get("description") or "", "",
             "Dynamic-world tasks: while the agent works, simulated people and time change the app (a World Driver "
             "sidecar), some tasks carry their own event the agent must react to, and noise tasks fail a share of "
             "the agent's calls on purpose. Grading is fair: the world's own changes are undone before the task's "
             "grader judges the agent's work (tests/grade.py).", "",
             f"- items: {c['items']} (" + ", ".join(f"{k} {v}" for k, v in sorted(c['by_kind'].items())) + ")",
             "- clones: " + ", ".join(f"{k} {v}" for k, v in sorted(c["by_clone"].items())),
             "- difficulty: " + ", ".join(f"{k} {v}" for k, v in sorted(c["by_band"].items())),
             "- review: " + ", ".join(f"{k} {v}" for k, v in sorted(c["by_review"].items())),
             f"- time policy: {man['settings'].get('policy')}; world aim: {', '.join(man['settings'].get('aims') or [])}",
             f"- seeds: {'public dev seeds ' + ', '.join(map(str, man['seeds']['dev'])) if split == 'dev' else 'held-out (secret)'}"
             f"; held-out seeds committed as sha256 {man['seeds']['heldout']['commitment'][:16]}...",
             "", "Run it with Harbor: `harbor run -p <this folder> -a <agent> -k 5`. Every file but instruction.md "
             "carries the canary string above; this dataset must never appear in training corpora.", ""]
    return "\n".join(lines)


def summary(name: str) -> dict[str, Any]:
    ds = load(name)
    out = {k: ds.get(k) for k in ("name", "title", "description", "canary", "created_at", "seeds", "min_status",
                                  "policy", "aims", "busy")}
    out["items"] = ds["items"]
    out["versions"] = []
    for v in reversed(versions(name)):
        m = manifest(name, v)
        exp = {}
        for split in ("dev", "heldout"):
            p = EXPORT_ROOT / f"{name}@{v}" / f"export-{split}.json"
            if p.exists():
                e = json.loads(p.read_text())
                exp[split] = {"tasks": len(e["tasks"]), "problems": len(e["problems"]), "at": e["at"],
                              "dir": e["dir"]}
        out["versions"].append({"version": v, "created_at": m["created_at"], "counts": m["counts"],
                                "changes": {k: len(x) for k, x in (m.get("changes") or {}).items()},
                                "notes": m.get("notes"), "exports": exp})
    return out


def check(name: str, version: str | None = None) -> dict[str, Any]:
    """Is a version still what it says? Item hashes vs the files now; the canary in every exported file."""
    from . import harbor

    man = manifest(name, version)
    index = _task_index({i["clone"] for i in man["items"]})
    drift = []
    for item in man["items"]:
        e, t = index.get((item["clone"], item["task_id"])) or (None, None)
        if t is None:
            drift.append({"task_id": item["task_id"], "why": "missing"})
            continue
        now = item_record(e, t, {}, {}, item["world_sha256"])["sha256"]
        if now != item["sha256"]:
            drift.append({"task_id": item["task_id"], "why": "changed",
                          "files": [k for k in now if now.get(k) != item["sha256"].get(k)]})
    canary = {}
    for split in ("dev", "heldout"):
        root = export_dir(name, man["version"], split)
        if root.exists():
            canary[split] = {d.name: harbor.canary_missing(d, man["canary"]) for d in sorted(root.iterdir())
                             if d.is_dir()}
            canary[split] = {k: v for k, v in canary[split].items() if v}
    world_now = {c: load_world(registry_entry(c)).sha256 for c in man["worlds"]}
    images_changed = []
    for c, tags in (man.get("images") or {}).items():
        now = {k: (v or {}).get("tag") for k, v in harbor.image_tags(registry_entry(c)).items()}
        images_changed += [f"{c} {k}: {tags.get(k)} -> {now.get(k)}" for k in tags if tags.get(k) != now.get(k)]
    return {"version": man["version"], "items": len(man["items"]), "drift": drift,
            "world_changed": [c for c, s in world_now.items() if s != man["worlds"].get(c)],
            "images_changed": images_changed,
            "canary_missing": canary, "ok": not drift and not any(canary.values())}


def client_check(clone: str) -> bool:
    try:
        return client_for(clone).t.request("GET", "/api/openapi.json", timeout=5).status_code == 200
    except Exception:
        return False
