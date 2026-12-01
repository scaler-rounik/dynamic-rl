"""Read-only facts from a clone's repo (never writes; git only with --no-optional-locks)."""

from __future__ import annotations

import re
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

SKIP_DIRS = {"node_modules", ".next", ".nuxt", ".output", ".venv", "dist", "build", ".git", "__pycache__"}


def git(repo: Path, *args: str) -> str:
    out = subprocess.run(["git", "--no-optional-locks", "-C", str(repo), *args],
                         capture_output=True, text=True, check=False)
    if out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {out.stderr.strip()}")
    return out.stdout


def files(root: Path, suffixes: tuple[str, ...]) -> list[Path]:
    out = []
    if not root.is_dir():
        return out
    stack = [root]
    while stack:
        d = stack.pop()
        for p in d.iterdir():
            if p.is_dir():
                if p.name not in SKIP_DIRS:
                    stack.append(p)
            elif p.suffix in suffixes:
                out.append(p)
    return sorted(out)


@lru_cache
def config(repo: Path) -> dict[str, Any]:
    path = repo / "config.yaml"
    return (yaml.safe_load(path.read_text()) or {}) if path.exists() else {}


def app_config(repo: Path) -> dict[str, Any]:
    apps = config(repo).get("apps")
    if isinstance(apps, dict) and apps:
        first = next(iter(apps.values()))
        return first if isinstance(first, dict) else {}
    return config(repo)


def login_user_id(repo: Path) -> Any:
    return (app_config(repo).get("login") or {}).get("user_id")


def reference_timestamp(repo: Path) -> str:
    return str(app_config(repo).get("reference_current_timestamp") or "")


def clock(repo: Path) -> dict[str, Any]:
    """real | frozen | running, from config + the clone's datetime_override.py (read-only)."""
    anchor = reference_timestamp(repo) or None
    src = repo / "backend" / "app" / "datetime_override.py"
    code = src.read_text() if src.exists() else ""
    running = "clock_started_at" in code or "_timestamp()" in code or "anchor + (real now" in code
    if not anchor:
        mode = "real"
        why = "config reference_current_timestamp is empty: real system time"
    elif running:
        mode = "running"
        why = "datetime_override.py runs from the anchor at real speed (anchor + elapsed)"
    else:
        mode = "frozen"
        why = "datetime_override.py returns the anchor for utcnow/now/today"
    return {"mode": mode, "anchor": anchor, "source": f"config.yaml + backend/app/datetime_override.py: {why}"}


_GLOBAL_FOCUS_OFF = re.compile(r"(defaultOptions|SWRConfig|new QueryClient)[\s\S]{0,400}?"
                               r"(refetchOnWindowFocus|revalidateOnFocus)\s*:\s*false")
_ANY_FOCUS_OFF = re.compile(r"(refetchOnWindowFocus|revalidateOnFocus)\s*:\s*false")


def refresh_mode(repo: Path) -> dict[str, Any]:
    """`reload` when the frontend turns focus re-fetch off globally; otherwise `focus` (noting per-hook opt-outs)."""
    global_hits, local_hits = [], []
    for f in files(repo / "frontend", (".ts", ".tsx", ".js", ".jsx")):
        text = f.read_text(errors="ignore")
        if _GLOBAL_FOCUS_OFF.search(text):
            global_hits.append(str(f.relative_to(repo)))
        elif _ANY_FOCUS_OFF.search(text):
            local_hits.append(str(f.relative_to(repo)))
    if global_hits:
        return {"mode": "reload", "reason": f"focus re-fetch is off globally in {', '.join(global_hits[:3])}"}
    if local_hits:
        return {"mode": "focus", "reason": f"focus re-fetch on by default; off for some hooks in "
                                           f"{len(local_hits)} files (e.g. {', '.join(local_hits[:3])})"}
    return {"mode": "focus", "reason": "no focus re-fetch opt-out found in frontend/"}


@lru_cache
def _backend_sources(repo: Path) -> tuple[str, ...]:
    return tuple(f.read_text(errors="ignore") for f in files(repo / "backend" / "app", (".py",)))


@lru_cache
def model_names(repo: Path, table: str) -> tuple[str, ...]:
    """Class names whose `__tablename__` is `table` (SQLAlchemy models), plus the table name itself."""
    names = {table}
    pat = re.compile(rf"class\s+(\w+)\([^)]*\):[\s\S]{{0,400}}?__tablename__\s*=\s*[\"']{re.escape(table)}[\"']")
    for text in _backend_sources(repo):
        names.update(pat.findall(text))
    return tuple(sorted(names))


def assigned_values(repo: Path, column: str, table: str | None = None, window: int = 5) -> set[str]:
    """String literals the backend assigns to / compares with a column (e.g. status = "canceled").

    With `table`, only literals within `window` lines of a mention of that table's model count, so a
    `status` column of one table does not borrow another table's status values."""
    pat = re.compile(rf"\b{re.escape(column)}\s*(?:==|!=|=)\s*[\"']([A-Za-z][A-Za-z0-9_ -]{{0,30}})[\"']")
    names = model_names(repo, table) if table else ()
    near = re.compile(r"\b(" + "|".join(re.escape(n) for n in names) + r")\b") if names else None
    found: set[str] = set()
    for text in _backend_sources(repo):
        lines = text.splitlines()
        hits = {i for i, line in enumerate(lines) if near.search(line)} if near else None
        for i, line in enumerate(lines):
            for value in pat.findall(line):
                if hits is None or any(abs(i - h) <= window for h in hits):
                    found.add(value)
    return found


def features_md(repo: Path) -> str | None:
    """FEATURES.md, optional: on the checked-out branch, else on an atomic-feature-tasks branch."""
    for rel in ("grader/FEATURES.md", "grader/features/FEATURES.md"):
        if (repo / rel).exists():
            return (repo / rel).read_text(errors="ignore")
    for ref in task_branches(repo):
        try:
            return git(repo, "show", f"{ref}:grader/features/FEATURES.md")
        except RuntimeError:
            continue
    return None


def task_branches(repo: Path) -> list[str]:
    refs = git(repo, "for-each-ref", "--format=%(refname)", "refs/remotes/origin/atomic-feature-tasks",
               "refs/heads/atomic-feature-tasks").split()
    return sorted(set(refs))
