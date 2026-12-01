"""Read-only baselines of the clone repos, so we can prove the driver never changed them.

Uses only read-only git (`--no-optional-locks`, so even `status` never rewrites the index).
A baseline per repo records: HEAD, branch, every ref (catches commits, fetches, new branches),
stash count, porcelain status (tracked changes + untracked files), collapsed ignored entries
(catches a new `.venv/` or `data.db`), `git hash-object` of every changed/untracked file, and
sha256 of every file under `backend/data/` (tracked or ignored).
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CLONES_DIR = ROOT.parent / "dynamic-rl"
BASELINE_DIR = ROOT / ".baselines"


def _git(repo: Path, *args: str, stdin: str | None = None) -> str:
    out = subprocess.run(
        ["git", "--no-optional-locks", "-C", str(repo), *args],
        input=stdin, capture_output=True, text=True, check=False,
    )
    if out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed in {repo}: {out.stderr.strip()}")
    return out.stdout


BIG = 64 * 1024 * 1024  # larger files are fingerprinted by size + mtime (hashing a 6.5 GB zip takes minutes)


def _fast_id(path: Path) -> str:
    st = path.stat()
    return f"size={st.st_size} mtime_ns={st.st_mtime_ns}"


def _sha256(path: Path) -> str:
    if path.stat().st_size > BIG:
        return _fast_id(path)
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def snapshot(repo: Path) -> dict[str, Any]:
    status = _git(repo, "status", "--porcelain=v1", "-uall").splitlines()
    ignored = [line[3:] for line in _git(repo, "status", "--porcelain=v1", "--ignored=traditional").splitlines()
               if line.startswith("!! ")]
    changed = sorted({line[3:].split(" -> ")[-1].strip('"') for line in status if line[:2].strip() != "D"})
    hashes: dict[str, str] = {}
    present = [p for p in changed if (repo / p).is_file()]
    small = [p for p in present if (repo / p).stat().st_size <= BIG]
    if small:
        ids = _git(repo, "hash-object", "--no-filters", "--stdin-paths", stdin="\n".join(small) + "\n").split()
        hashes = dict(zip(small, ids, strict=True))
    hashes.update({p: _fast_id(repo / p) for p in present if p not in hashes})
    data_dir = repo / "backend" / "data"
    data = {str(p.relative_to(repo)): _sha256(p) for p in sorted(data_dir.rglob("*")) if p.is_file()} \
        if data_dir.is_dir() else {}
    refs = _git(repo, "for-each-ref", "--format=%(refname) %(objectname)")
    return {
        "head": _git(repo, "rev-parse", "HEAD").strip(),
        "branch": _git(repo, "branch", "--show-current").strip(),
        "refs_sha256": hashlib.sha256(refs.encode()).hexdigest(),
        "refs_count": len(refs.splitlines()),
        "stash_count": len(_git(repo, "stash", "list").splitlines()),
        "status": status,
        "ignored": ignored,
        "hashes": hashes,
        "data_files": data,
    }


def repos(clones_dir: Path = DEFAULT_CLONES_DIR) -> list[Path]:
    return sorted(p for p in clones_dir.iterdir() if (p / ".git").exists())


def take(clones_dir: Path = DEFAULT_CLONES_DIR) -> list[str]:
    BASELINE_DIR.mkdir(parents=True, exist_ok=True)
    names = []
    for repo in repos(clones_dir):
        (BASELINE_DIR / f"{repo.name}.json").write_text(json.dumps(snapshot(repo), indent=2) + "\n")
        names.append(repo.name)
    return names


def verify(clones_dir: Path = DEFAULT_CLONES_DIR) -> dict[str, list[str]]:
    """Repo name -> list of differences (empty when identical). A repo with no baseline is reported."""
    problems: dict[str, list[str]] = {}
    seen = set()
    for repo in repos(clones_dir):
        seen.add(repo.name)
        path = BASELINE_DIR / f"{repo.name}.json"
        if not path.exists():
            problems[repo.name] = ["no baseline recorded (new repo?)"]
            continue
        before, now = json.loads(path.read_text()), snapshot(repo)
        diffs = []
        for key in before:
            if before[key] != now.get(key):
                if isinstance(before[key], list):
                    gone = sorted(set(before[key]) - set(now[key]))
                    new = sorted(set(now[key]) - set(before[key]))
                    diffs.append(f"{key}: removed {gone[:5]} added {new[:5]}")
                elif isinstance(before[key], dict):
                    keys = sorted(k for k in set(before[key]) | set(now[key]) if before[key].get(k) != now[key].get(k))
                    diffs.append(f"{key}: differs for {keys[:5]}")
                else:
                    diffs.append(f"{key}: {before[key]!r} -> {now.get(key)!r}")
        problems[repo.name] = diffs
    for path in BASELINE_DIR.glob("*.json"):
        if path.stem not in seen:
            problems[path.stem] = ["repo disappeared"]
    return problems


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "verify"
    if cmd == "take":
        print("baselines taken:", ", ".join(take()))
        return 0
    problems = verify()
    bad = {k: v for k, v in problems.items() if v}
    for name in sorted(problems):
        print(f"{'DIFF' if problems[name] else 'ok  '} {name}" + "".join(f"\n     {d}" for d in problems[name]))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
