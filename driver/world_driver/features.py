"""FEATURES.md: parse it into features, find a task's feature, keep uploads, and propose section edits.

A FEATURES.md (grader/features/FEATURES.md on a clone's atomic-feature-tasks branch, or uploaded in the dashboard)
lists features as `### Title` sections, optionally preceded by `<!-- feature-uuid: ... -->` and grouped under
`## Group`. Tasks name their feature in task.json `task_core_feature`. Uploads are saved under
scaler-worlds/uploads/<repo>/ and never written anywhere else.
"""

from __future__ import annotations

import datetime as dt
import difflib
import re
from pathlib import Path
from typing import Any

from .registry import ROOT, CloneEntry

UPLOADS = ROOT / "uploads"
UUID = re.compile(r"<!--\s*feature-uuid:\s*([0-9a-fA-F-]+)\s*-->")


def norm(text: str | None) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).split())


def parse(md: str) -> dict[str, Any]:
    """{"features": [{uuid, group, title, start, end, text, tables, apis}]} with line ranges (end exclusive)."""
    lines = md.splitlines()
    feats: list[dict[str, Any]] = []
    group, pending_uuid, pending_at = None, None, None
    for i, line in enumerate(lines):
        m = UUID.search(line)
        if m:
            pending_uuid, pending_at = m.group(1), i
            continue
        if line.startswith("## ") and not line.startswith("### "):
            group = line[3:].strip()
            if feats and feats[-1]["end"] is None:
                feats[-1]["end"] = i
            pending_uuid = None
            continue
        if line.startswith("### "):
            if feats and feats[-1]["end"] is None:
                feats[-1]["end"] = pending_at if pending_uuid and pending_at is not None else i
            start = pending_at if pending_uuid and pending_at is not None and pending_at >= i - 2 else i
            feats.append({"uuid": pending_uuid, "group": group, "title": line[4:].strip(), "start": start, "end": None})
            pending_uuid = None
    if feats and feats[-1]["end"] is None:
        feats[-1]["end"] = len(lines)
    for f in feats:
        f["text"] = "\n".join(lines[f["start"]:f["end"]]).rstrip() + "\n"
        f["tables"] = sorted(set(re.findall(r"`([a-z_][a-z0-9_]*)`", _block(f["text"], "DB Tables Impacted"))
                                 + re.findall(r"^- Table:\s*`?([a-z_][a-z0-9_]*)`?", f["text"], re.M)))
        f["apis"] = re.findall(r"`((?:GET|POST|PUT|PATCH|DELETE) /[^`]+)`", f["text"])
    return {"features": feats, "lines": len(lines)}


def _block(text: str, heading: str) -> str:
    m = re.search(r"\*\*" + re.escape(heading) + r":?\*\*:?(.*?)(?:\n\*\*|\Z)", text, re.S)
    return m.group(1) if m else ""


def find(md: str, title: str | None) -> dict[str, Any] | None:
    """The feature a task names (exact after normalising, else the closest title above 0.75 similarity)."""
    if not title:
        return None
    feats = parse(md)["features"]
    want = norm(title)
    for f in feats:
        if norm(f["title"]) == want:
            return f
    scored = sorted(((difflib.SequenceMatcher(None, norm(f["title"]), want).ratio(), f) for f in feats),
                    key=lambda x: -x[0])
    return scored[0][1] if scored and scored[0][0] >= 0.75 else None


def replace_section(md: str, feature: dict[str, Any], new_text: str) -> str:
    """Swap one feature's lines, keeping the blank lines that separated it from the next and the file's ending."""
    lines = md.splitlines()
    old = lines[feature["start"]:feature["end"]]
    trailing = len(old) - len("\n".join(old).rstrip().splitlines()) if old else 0
    body = new_text.rstrip().splitlines() + [""] * trailing
    out = "\n".join(lines[:feature["start"]] + body + lines[feature["end"]:])
    return out + ("\n" if md.endswith("\n") else "")


def diff(old: str, new: str, name: str = "FEATURES.md") -> str:
    return "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), f"a/{name}", f"b/{name}", n=2))


# ── where a clone's FEATURES.md comes from ────────────────────────────────────

def save_upload(entry: CloneEntry, text: str, filename: str = "FEATURES.md") -> Path:
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", filename)[:60] or "FEATURES.md"
    path = UPLOADS / entry.repo / f"{stamp}-{safe}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def uploads(entry: CloneEntry) -> list[Path]:
    return sorted((UPLOADS / entry.repo).glob("*.md"), reverse=True)


def current(entry: CloneEntry, task_root: str | None = None) -> tuple[str, str] | None:
    """(label, text): the newest upload, else the task source's grader/features/FEATURES.md."""
    ups = uploads(entry)
    if ups:
        return f"upload {ups[0].name}", ups[0].read_text()
    roots = [Path(task_root)] if task_root else []
    roots += sorted((ROOT / "tasks" / entry.repo / "branches").glob("*"))
    for r in roots:
        p = r / "grader" / "features" / "FEATURES.md"
        if p.exists():
            return f"branch {r.name}", p.read_text()
    return None
