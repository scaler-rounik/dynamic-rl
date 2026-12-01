"""The protected set: rows that existing grader tasks depend on (`wd init` step 3).

Read-only: task branches come from `git for-each-ref`; task files are read in one `git cat-file --batch` pass.
From each task's grader.py and task.json we take the table names it reads and the literal ids/slugs it names
(constants like `TARGET_PROVIDER_ID = 3523`, phrases like "provider_id 3523", slugs in paths), then resolve those
literals to rows of the referenced tables. The engine never updates or deletes these rows, never takes a
resource whose parent row is protected, unless `overrides.dynamic_tasks` lists the task.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
from collections import defaultdict
from typing import Any

from . import repo as repo_mod
from .client import CloneClient
from .registry import CloneEntry
from .sqlutil import ident, in_list

TASK_FILE = re.compile(r"^grader/(staging|tasks|correct_tasks|mcp)/([^/]+)/(task\.json|grader\.py)$")
CONST = re.compile(r"^\s*([A-Z][A-Z0-9_]*(?:ID|IDS|KEY|SLUG|PUBLIC_ID|EXTERNAL_ID|CODE)S?)\s*=\s*(.+)$", re.M)
PHRASE = re.compile(r"\b([a-z_]*id)\s*[=:]?\s*['\"]?([0-9]{1,12}|[A-Za-z0-9_-]{6,64})['\"]?", re.I)
SLUG = re.compile(r"/(?:[a-z-]+)/([a-z0-9]+(?:-[a-z0-9]+){2,})")
STRING_LIT = re.compile(r"['\"]([^'\"]{1,80})['\"]")
INT_LIT = re.compile(r"(?<![\w.])(\d{1,12})(?![\w.])")
KEYISH = ("id", "slug", "public_id", "external_id", "code", "uuid", "key")


def _cat_batch(repo, specs: list[str]) -> dict[str, str]:
    """`git cat-file --batch` for many <ref>:<path> specs at once (read-only)."""
    if not specs:
        return {}
    proc = subprocess.run(["git", "--no-optional-locks", "-C", str(repo), "cat-file", "--batch"],
                          input=("\n".join(specs) + "\n").encode(), capture_output=True, check=True)
    out, data, pos = {}, proc.stdout, 0
    for spec in specs:
        nl = data.index(b"\n", pos)
        header = data[pos:nl].decode()
        pos = nl + 1
        if header.endswith("missing"):
            continue
        size = int(header.split()[-1])
        out[spec] = data[pos:pos + size].decode("utf-8", errors="replace")
        pos += size + 1
    return out


def _word(name: str) -> str | None:
    """TARGET_PROVIDER_ID -> provider; provider_id -> provider; id -> None."""
    w = re.sub(r"^(TARGET|INITIAL|EXPECTED|ORIGINAL|BEFORE|AFTER|OLD|NEW|THE)_", "", name, flags=re.I)
    w = re.sub(r"_?(PUBLIC_ID|EXTERNAL_ID|IDS|ID|KEY|SLUG|CODE)S?$", "", w, flags=re.I).lower()
    return w or None


def _literals_from(text: str) -> tuple[list[tuple[str | None, int]], set[str]]:
    """(table word or None, int) pairs and string literals named by a task file."""
    ints: list[tuple[str | None, int]] = []
    strs: set[str] = set()
    for name, rhs in CONST.findall(text):
        ints.extend((_word(name), int(x)) for x in INT_LIT.findall(rhs))
        strs.update(s for s in STRING_LIT.findall(rhs) if len(s) >= 4)
    for name, val in PHRASE.findall(text):
        if val.isdigit():
            ints.append((_word(name), int(val)))
        else:
            strs.add(val)
    strs.update(SLUG.findall(text))
    return ints, strs


def _tables_for_word(word: str | None, tables: list[str]) -> list[str]:
    if not word:
        return []
    w = word.rstrip("s")
    return [t for t in tables if t.rstrip("s") == w or t.endswith("_" + w + "s") or t.endswith("_" + w)]


def build_protected(entry: CloneEntry, client: CloneClient) -> dict[str, Any]:
    repo = entry.repo_path
    tables = [t for t in client.tables if t not in ("dbchangelog", "alembic_version")]
    table_re = re.compile(r"['\"](" + "|".join(re.escape(t) for t in sorted(tables, key=len, reverse=True)) + r")['\"]")
    branches = repo_mod.task_branches(repo)
    tasks: dict[str, dict[str, Any]] = {}
    for ref in branches:
        listing = repo_mod.git(repo, "ls-tree", "-r", "--name-only", ref, "grader").splitlines()
        files = [p for p in listing if TASK_FILE.match(p)]
        blobs = _cat_batch(repo, [f"{ref}:{p}" for p in files])
        for path in files:
            m = TASK_FILE.match(path)
            task_id = m.group(2)
            t = tasks.setdefault(task_id, {"branch": ref.split("/", 3)[-1], "dir": str(path.rsplit("/", 1)[0]),
                                           "tables": set(), "ints": set(), "strs": set(), "named": set(),
                                           "consts": set()})
            text = blobs.get(f"{ref}:{path}", "")
            if path.endswith("grader.py"):  # the grader's target constants: these must exist for the task to run
                for name, rhs in CONST.findall(text):
                    t["consts"].update((_word(name), int(x)) for x in INT_LIT.findall(rhs))
                    t["consts"].update((None, s) for s in STRING_LIT.findall(rhs) if len(s) >= 4)
            if path.endswith("task.json"):
                try:
                    text = " ".join(str(v) for v in json.loads(text).values())
                except json.JSONDecodeError:
                    pass
                t["consts"].update((None, s) for s in SLUG.findall(text))  # pages it names must exist too
            t["tables"].update(table_re.findall(text))
            ints, strs = _literals_from(text)
            for word, value in ints:
                named = _tables_for_word(word, tables)
                if named:
                    t["named"].update((tb, value) for tb in named)
                else:
                    t["ints"].add(value)
            t["strs"] |= strs

    # Resolve literals to rows: ints against the primary key of tables the task reads (or names in a
    # constant like TARGET_PROVIDER_ID -> providers); strings against key-like text columns of any table.
    all_ints = defaultdict(set)   # table -> ints
    for t in tasks.values():
        for table in t["tables"]:
            all_ints[table] |= t["ints"]
        for table, value in t["named"]:
            all_ints[table].add(value)
    key_cols = {tb: [c.name for c in client.columns(tb) if c.name in KEYISH or c.name.endswith("_slug")]
                for tb in tables}
    pk_of = {tb: client.primary_key(tb) for tb in tables}
    hits_int: dict[tuple[str, int], str] = {}
    for table, ints in all_ints.items():
        pk = pk_of.get(table) or []
        if len(pk) != 1 or not ints:
            continue
        vals = sorted(ints)
        for i in range(0, len(vals), 500):
            for r in client.query(f"SELECT {ident(pk[0])} AS k FROM {ident(table)} WHERE {ident(pk[0])} IN "
                                  f"{in_list(vals[i:i + 500])}"):
                hits_int[(table, r["k"])] = pk[0]
    all_strs = sorted(set().union(*(t["strs"] for t in tasks.values()))) if tasks else []
    hits_str: dict[tuple[str, str], Any] = {}
    for table in tables:
        pk = pk_of.get(table) or []
        if len(pk) != 1:
            continue
        for col in set(key_cols[table]) | ({pk[0]} if pk else set()):
            for i in range(0, len(all_strs), 500):
                chunk = all_strs[i:i + 500]
                for r in client.query(f"SELECT {ident(pk[0])} AS k, {ident(col)} AS v FROM {ident(table)} "
                                      f"WHERE {ident(col)} IN {in_list(chunk)} LIMIT 5000"):
                    hits_str[(table, str(r["v"]))] = r["k"]

    rows: dict[str, set] = defaultdict(set)
    out_tasks = {}
    for task_id, t in sorted(tasks.items()):
        mine: dict[str, set] = defaultdict(set)
        for table in t["tables"]:
            for v in t["ints"]:
                if (table, v) in hits_int:
                    mine[table].add(v)
        for table, v in t["named"]:
            if (table, v) in hits_int:
                mine[table].add(v)
        for (table, v), k in hits_str.items():
            if v in t["strs"]:
                mine[table].add(k)
        for table, ks in mine.items():
            rows[table] |= ks
        # Target constants of the grader that match no row: the task was written for other data.
        found_strs = {v for (_tb, v) in hits_str}
        missing = []
        for word, value in sorted(t["consts"], key=str):
            if isinstance(value, int):
                cand = _tables_for_word(word, tables) or sorted(t["tables"])
                if cand and not any((tb, value) in hits_int for tb in cand):
                    missing.append(f"{word or 'id'}={value}")
            elif value not in found_strs and re.fullmatch(r"[A-Za-z0-9_-]{6,64}", value) and not value.isalpha():
                missing.append(value)
        out_tasks[task_id] = {"branch": t["branch"], "dir": t["dir"], "tables": sorted(t["tables"]),
                              "rows": {tb: sorted(ks, key=str) for tb, ks in sorted(mine.items())},
                              "missing": missing[:20]}
    return {
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "branches": branches,
        "tasks": out_tasks,
        "rows": {tb: sorted(ks, key=str) for tb, ks in sorted(rows.items())},
        "tables": {tb: sorted(k for k, v in out_tasks.items() if tb in v["tables"])
                   for tb in sorted({x for v in out_tasks.values() for x in v["tables"]})},
    }
