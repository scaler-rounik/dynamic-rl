"""`wd check`: prove each process changes something the clone itself shows, then undo it.

For every enabled process: fire one real event, read the clone's GET endpoints (those whose path parameters can be
filled from the target row and its foreign-key parents, plus parameter-free ones), check invariants, undo, read the
same endpoints again and diff. An endpoint whose answer differs (and does not differ on its own between two reads)
is the evidence that the change is visible through the clone's own API. `--ui` then opens the page that uses that
endpoint, through the live-update proxy, and checks the change appears on screen within 10 s without a reload.
"""

from __future__ import annotations

import copy
import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

from . import repo as repo_mod
from .client import CloneClient
from .clock import clone_now
from .discovery import Discovery
from .engine import Engine
from .registry import RUNS_DIR, CloneEntry
from .sqlutil import ident, lit
from .templates import PLATFORM
from .undo import revert
from .world import World

RETRY_KINDS = ("take", "cancel", "advance", "drift", "expire")  # processes that change an existing row

from .proxy import POST_READ  # noqa: E402  (a POST endpoint named like a read; shared with the live proxy)

FIX = {
    "no_target": "No row qualifies right now (e.g. nothing upcoming). Not a failure of the process; re-check once "
                 "rows exist, or widen its target in overrides.",
    "not_read": "No API read returns this change: the value is likely computed in code or never read back. "
                "Template request: read it from the stored column, or expose an endpoint that does.",
    "failed": "The write itself failed; see evidence. Fix the process in overrides or disable it.",
    "invariant": "The change breaks an invariant; disable the process or correct its params in overrides.",
}


def _mask_now(value: Any, around: list[dt.datetime], window_s: float = 900) -> Any:
    """Replace values that are timestamps within `window_s` of now (wall or clone) with a marker: endpoints that
    stamp the current time would otherwise look like evidence."""
    from .values import parse_time

    if isinstance(value, dict):
        return {k: _mask_now(v, around, window_s) for k, v in value.items()}
    if isinstance(value, list):
        return [_mask_now(v, around, window_s) for v in value]
    if isinstance(value, str) and len(value) >= 16:
        when = parse_time(value)
        if when and any(abs((when - t).total_seconds()) < window_s for t in around):
            return "<now>"
    return value


def _json_diff(a: Any, b: Any, path: str = "") -> str | None:
    """First differing path between two JSON values, as a short human string."""
    if type(a) is not type(b):
        return f"{path or '/'}: {str(a)[:40]!r} -> {str(b)[:40]!r}"
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b), key=str):
            if a.get(k) != b.get(k):
                return _json_diff(a.get(k), b.get(k), f"{path}.{k}")
        return None
    if isinstance(a, list):
        if len(a) != len(b):
            return f"{path or '/'}: {len(a)} items -> {len(b)} items"
        for i, (x, y) in enumerate(zip(a, b)):
            if x != y:
                return _json_diff(x, y, f"{path}[{i}]")
        return None
    return None if a == b else f"{path or '/'}: {str(a)[:40]!r} -> {str(b)[:40]!r}"


class Checker:
    def __init__(self, entry: CloneEntry, world: World, client: CloneClient):
        self.e, self.w, self.c = entry, world, client
        self.spec = client.get("/api/openapi.json").json()
        self.gets = [p for p, ops in sorted(self.spec.get("paths", {}).items())
                     if "get" in ops and not PLATFORM.match(p)]
        # Reads served through POST (Uber, like the real Uber, reads with POST /api/getStoreV1, /getFeedV1, ...):
        # named like a read. Each call is checked against the change log: one that writes is undone and never used.
        self.post_reads = [p for p, ops in sorted(self.spec.get("paths", {}).items())
                           if "post" in ops and not PLATFORM.match(p) and POST_READ.search(p)]
        self.bodies: dict[str, tuple[str, Any]] = {}  # "POST <url> <body>" -> (url, body)
        self.writers: set[str] = set()  # POST reads seen writing: not reads, never evidence
        # Reads the website itself made through the live proxy (GraphQL queries, POST reads), replayed as they were
        # sent: Uber lists ride options only through POST /api/go/graphql {"operationName": "Products", ...}
        self.web_reads: list[tuple[str, str, Any]] = []
        wr = entry.dir / "web_reads.json"
        if wr.exists():
            try:
                for x in json.loads(wr.read_text()):
                    key = f"POST {x['path']} {json.dumps(x['body'], sort_keys=True, default=str)}"
                    self.web_reads.append((key, x["path"], x["body"]))
            except (ValueError, KeyError, TypeError):
                pass
        self.templates: dict[str, str] = {}
        self.last_setup_changes: list[Any] = []

    # ── which endpoints to read for a target ───────────────────────────────
    def bag(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        """Values that can fill path params: the target's columns and its foreign-key parents' columns.
        Keys are also stored normalised (workspace_id == workspaceId), and `<thing>_id` names the row's own key."""
        out = {k: v for k, v in row.items() if not k.startswith("__")}
        pk = self.c.primary_key(table)
        if len(pk) == 1 and row.get(pk[0]) is not None:
            word = table.rstrip("s").split("_")[-1]
            out.setdefault(f"{word}_id", row[pk[0]])
        for fk in self.c.foreign_keys(table):
            if row.get(fk.column) is None:
                continue
            parent = self.c.query(f"SELECT {self.c.readable(fk.ref_table)} FROM {ident(fk.ref_table)} WHERE "
                                  f"{ident(fk.ref_column or 'id')} = {lit(row[fk.column])} LIMIT 1")
            if parent:
                word = fk.ref_table.rstrip("s")
                for k, v in parent[0].items():
                    out.setdefault(k, v)
                    out[f"{word}_{k}"] = v
        for k, v in list(out.items()):
            out.setdefault(k.lower().replace("_", ""), v)
        return out

    def endpoints(self, table: str, row: dict[str, Any] | None) -> list[str]:
        """Filled GET URLs, plus POST reads as "POST <url> <body>" keys (self.templates maps each back to its OpenAPI
        path; self.bodies holds a POST read's url and body)."""
        bag = self.bag(table, row) if row else {}
        out = []

        def val(name: str) -> Any:
            if bag.get(name) is not None:
                return bag.get(name)
            n = name.lower().replace("_", "")
            if bag.get(n) is not None:
                return bag.get(n)
            # `storeUuid` in an API body is the same id as the `store_id` column (Uber names ids "uuid"), and back
            for a, b in (("uuid", "id"), ("id", "uuid")):
                if n.endswith(a) and len(n) > len(a) and bag.get(n[: -len(a)] + b) is not None:
                    return bag.get(n[: -len(a)] + b)
            return None

        for path in self.gets:
            params = re.findall(r"\{(\w+)\}", path)
            required_query = [p for p in (self.spec["paths"][path]["get"].get("parameters") or [])
                              if p.get("in") == "query" and p.get("required")]
            if required_query:
                continue
            if all(val(p) is not None for p in params):
                url = re.sub(r"\{(\w+)\}", lambda m: str(val(m.group(1))), path)
                self.templates[url] = path
                out.append(url)
        for path in self.post_reads:
            params = re.findall(r"\{(\w+)\}", path)
            if not all(val(p) is not None for p in params):
                continue
            body = self.post_body(path, val)
            if body is None:
                continue
            url = re.sub(r"\{(\w+)\}", lambda m: str(val(m.group(1))), path)
            key = f"POST {url} {json.dumps(body, sort_keys=True, default=str)}"
            if key in self.writers:
                continue
            self.templates[key] = path
            self.bodies[key] = (url, body)
            out.append(key)
        for key, path, body in getattr(self, "web_reads", []):
            if key not in self.writers and key not in self.bodies:
                self.templates[key] = path
                self.bodies[key] = (path, body)
                out.append(key)
            elif key not in self.writers:
                out.append(key)
        return out

    def _schema(self, node: Any) -> Any:
        """Resolve a local $ref (#/components/schemas/X); allOf with one member is unwrapped."""
        for _ in range(8):
            if isinstance(node, dict) and "$ref" in node:
                ref = node["$ref"].lstrip("#/").split("/")
                cur: Any = self.spec
                for part in ref:
                    cur = cur.get(part, {}) if isinstance(cur, dict) else {}
                node = cur
            elif isinstance(node, dict) and len(node.get("allOf") or []) == 1:
                node = node["allOf"][0]
            else:
                return node
        return node

    def post_body(self, path: str, val: Any) -> dict[str, Any] | None:
        """A JSON body for a POST read: the OpenAPI example (if any), with every property the target row (or its
        parents) can fill set from it. None when a required property cannot be filled."""
        content = ((self.spec["paths"][path]["post"].get("requestBody") or {}).get("content") or {})
        media = content.get("application/json")
        if media is None:
            return {} if not content else None
        schema = self._schema(media.get("schema") or {})
        example = media.get("example")
        if example is None and media.get("examples"):
            first = next(iter(media["examples"].values()), {})
            example = first.get("value") if isinstance(first, dict) else None
        return self._fill(schema, example, val)

    def _fill(self, schema: Any, example: Any, val: Any, depth: int = 0) -> dict[str, Any] | None:
        """Fill an object schema from the bag, starting from its example; nested objects too (Uber's
        getCatalogPresentationV2 takes {"storeFilters": {"storeUuid": ...}}). None if a required field stays empty."""
        schema = self._schema(schema)
        if isinstance(schema, dict) and example is None:
            example = schema.get("example")
        body = dict(example) if isinstance(example, dict) else {}
        props = (schema.get("properties") or {}) if isinstance(schema, dict) else {}
        required = (schema.get("required") or []) if isinstance(schema, dict) else []
        for name, prop in props.items():
            v = val(name)
            if v is not None:
                body[name] = v
                continue
            sub = self._schema(prop)
            if depth < 3 and isinstance(sub, dict) and sub.get("properties"):
                nested = self._fill(sub, body.get(name), val, depth + 1)
                if nested is not None and (name in required or nested != (body.get(name) or {})):
                    body[name] = nested
        if any(r not in body for r in required):
            return None
        return body

    def read(self, urls: list[str]) -> dict[str, tuple[int, Any]]:
        out = {}
        around = [dt.datetime.now(dt.timezone.utc), clone_now(self.w.clock, self.e)]
        for u in urls:
            try:
                if u in self.bodies:
                    url, body = self.bodies[u]
                    mark = self.c.marker()
                    r = self.c.t.request("POST", url, json=body)
                    wrote = self.c.since(mark)
                    if wrote:  # not a read after all: put the data back and never use it as evidence
                        revert(self.c, wrote)
                        self.writers.add(u)
                        out[u] = (0, "writes")
                        continue
                else:
                    r = self.c.get(u)
                body = r.json() if "json" in r.headers.get("content-type", "") else r.text
                out[u] = (r.status_code, _mask_now(body, around))
            except Exception as exc:  # an endpoint that cannot be read is just not evidence
                out[u] = (0, str(exc))
        return out

    # ── invariants ─────────────────────────────────────────────────────────
    def invariants(self, changes: list[dict[str, Any]], proc: dict[str, Any]) -> list[str]:
        problems = []
        for table in sorted({c["table"] for c in changes}):
            bad = self.c.query(f"SELECT * FROM pragma_foreign_key_check({lit(table)}) LIMIT 5")
            if bad:
                problems.append(f"foreign key check failed on {table}: {bad[:2]}")
        lifecycle = {(b["table"], b["column"]): set(b["values"]) | set(b["code_values"])
                     for b in (self.w.generated.get("blocks") or {}).get("lifecycle", [])}
        for ch in changes:
            for col, val in (ch.get("new") or {}).items():
                known = lifecycle.get((ch["table"], col))
                if known and val is not None and str(val) not in known:
                    problems.append(f"{ch['table']}.{col} = {val!r} is not a known status ({sorted(known)})")
        return problems

    # ── one process ────────────────────────────────────────────────────────
    def check(self, proc: dict[str, Any]) -> dict[str, Any]:
        """One event, read back. A change to an existing row that no read shows may just have hit a row no page
        lists (Uber's store page shows 120 of a store's 257 menu items): try up to four other rows before failing."""
        res = self._check_once(proc)
        tried: list[int] = []
        while (len(tried) < 4 and res["status"] == "fail" and "endpoints read differs" in res["evidence"]
               and proc.get("kind") in RETRY_KINDS):
            t = res.get("target") or {}
            if t.get("table") != proc.get("table") or t.get("rowid") is None:
                break
            tried.append(int(t["rowid"]))
            other = copy.deepcopy(proc)
            tgt = other.setdefault("target", {})
            tgt["where"] = f"({tgt.get('where') or '1'}) AND rowid NOT IN ({', '.join(map(str, tried))})"
            res = self._check_once(other, seed=11 + 7919 * len(tried))  # another seed: another part of the table
        if tried:
            res["rows_tried"] = len(tried) + 1
            res["evidence"] += f" (row {len(tried) + 1} of {len(tried) + 1} tried)" if res["pass"] else \
                f" (on each of {len(tried) + 1} rows tried)"
        return res

    def _check_once(self, proc: dict[str, Any], seed: int = 11) -> dict[str, Any]:
        eng = Engine(self.e, self.w, self.c, mode="check", seed=seed, record=False, log=lambda _m: None)
        marker = self.c.marker()
        fire_at = clone_now(self.w.clock, self.e)
        setup_changes: list[Any] = []
        pre = self.c.marker()  # just before the process's own writes (after any setup)
        rec = eng.fire(proc, fire_at, f"{proc['name']}#check")
        setup = setup_endpoint = None
        if rec["status"] == "noop" and "no candidate" in rec["note"]:
            setup = setup_endpoint = self.setup_target(proc)
            setup_changes = self.last_setup_changes
            if setup:
                pre = self.c.marker()
                rec = eng.fire(proc, fire_at, f"{proc['name']}#check")
            due = (proc.get("target") or {}).get("due")
            if rec["status"] == "noop" and due:  # time-gated: fire when the earliest candidate falls due
                when = self.next_due(proc, due)
                if when:
                    fire_at = when
                    pre = self.c.marker()
                    rec = eng.fire(proc, when, f"{proc['name']}#check")
                    setup = (setup + "; " if setup else "") + f"fired at its due time {when.isoformat()}"
        result: dict[str, Any] = {"process": proc["name"], "kind": proc["kind"], "pass": False,
                                  "actor": rec["actor"], "target": rec["target"], "evidence": "", "reason": "",
                                  "setup": setup, "setup_endpoint": setup_endpoint, "fire_at": fire_at.isoformat()}
        if rec["status"] == "noop":
            revert(self.c, setup_changes)
            note = rec["note"] + (f" (even after the agent set one up via {setup})" if setup else "")
            result.update(status="no target", evidence=note, reason=FIX["no_target"])
            return result
        if rec["status"] == "failed":
            result.update(status="fail", evidence=rec["note"][:300], reason=FIX["failed"])
            return result
        target_row = None
        if rec["target"]:
            rows = self.c.query(f"SELECT rowid AS __rowid, {self.c.readable(rec['target']['table'])} FROM "
                                f"{ident(rec['target']['table'])} WHERE rowid = {int(rec['target']['rowid'])}")
            target_row = rows[0] if rows else None
        urls = self.endpoints(proc["table"], target_row)
        after = self.read(urls)
        problems = self.invariants(rec["changes"], proc)
        broken_after = {u for u, (st, _b) in after.items() if st >= 500}
        # Undo only what this check wrote: the process's own world:* rows first (setup stays for "before"), then the
        # agent setup call's own changes. Anyone else using the clone meanwhile is left alone.
        undone = revert(self.c, [c for c in self.c.since(pre) if c.author.startswith("world:")])
        before = self.read(urls)
        again = self.read(urls)
        # A 5xx counts against the process only if that endpoint answered fine without the change.
        problems += [f"GET {u} answered {after[u][0]} after the change ({before[u][0]} without it)"
                     for u in sorted(broken_after) if before[u][0] < 500]
        undone.errors += revert(self.c, setup_changes).errors
        reflected = []
        for u in urls:
            sa, ba = after[u]
            sb, bb = before[u]
            if sa == sb == 200 and ba != bb and again[u][1] == bb:
                reflected.append((u, _json_diff(bb, ba)))
        result["rows_changed"] = len(rec["changes"])
        result["endpoints_read"] = len(urls)
        result["reflected_by"] = [u for u, _ in reflected]
        result["reflected_templates"] = [self.templates.get(u, u) for u, _ in reflected]
        result["own_columns"] = [k for k in (target_row or {}) if not k.startswith("__")]
        result["bag"] = {k: v for k, v in (self.bag(proc["table"], target_row) if target_row else {}).items()
                         if isinstance(v, (str, int, float)) and len(str(v)) < 120}
        result["undo_errors"] = undone.errors
        result["text"] = rec.get("text")
        if problems:
            result.update(status="fail", evidence="; ".join(problems)[:400], reason=FIX["invariant"])
        elif not reflected:
            kinds = "GET or POST-read" if any(u in self.bodies for u in urls) else "GET"
            result.update(status="fail", evidence=f"{len(rec['changes'])} rows written; none of {len(urls)} {kinds} "
                                                   f"endpoints read differs", reason=FIX["not_read"])
        else:
            u, diff = reflected[0]
            more = f" (+{len(reflected) - 1} more)" if len(reflected) > 1 else ""
            pre = f"target set up by the agent via {setup}; " if setup else ""
            op = (self.bodies[u][1] or {}).get("operationName") if u in self.bodies and \
                isinstance(self.bodies[u][1], dict) else None
            label = (f"POST {self.bodies[u][0]}" + (f" ({op})" if op else "")) if u in self.bodies else f"GET {u}"
            result.update(status="pass", **{"pass": True},
                          evidence=f"{pre}{len(rec['changes'])} rows; {label} shows it: {diff}{more}")
        return result

    def next_due(self, proc: dict[str, Any], column: str) -> dt.datetime | None:
        from .values import parse_time

        where = (proc.get("target") or {}).get("where") or "1"
        value = self.c.scalar(f"SELECT min({ident(column)}) FROM {ident(proc['table'])} WHERE {where}")
        when = parse_time(value)
        return when + dt.timedelta(seconds=1) if when else None

    def setup_target(self, proc: dict[str, Any]) -> str | None:
        """Create a target the way the agent would: replay a learned write endpoint that inserts into the
        process's table, through the clone's API, as the agent. Undone with the rest of the check."""
        from .templates import CannotBuild, Learner

        path = self.e.dir / "templates.json"
        if not path.exists():
            return None
        learner = Learner(self.c, self.w.agent, clone_now(self.w.clock, self.e))
        for tpl in json.loads(path.read_text()).get("templates", []):
            if not any(st["op"] == "INSERT" and st["table"] == proc["table"] for st in tpl["steps"]):
                continue
            method, api_path = tpl["endpoint"].split(" ", 1)
            op = (self.spec["paths"].get(api_path) or {}).get(method.lower())
            if not op:
                continue
            try:
                req = learner.build(method.lower(), api_path, op)
            except CannotBuild:
                continue
            m0 = self.c.marker()
            resp = self.c.t.request(req.method, req.path, json=req.body)
            self.last_setup_changes = self.c.since(m0)  # this call's own changes (its window is milliseconds)
            if 200 <= resp.status_code < 300:
                return tpl["endpoint"]
            revert(self.c, self.last_setup_changes)
            self.last_setup_changes = []
        return None

    def drift(self) -> dict[str, Any]:
        """Fingerprint now vs. at `wd init`, and which processes the change touches."""
        saved_path = self.e.dir / "fingerprint.json"
        saved = json.loads(saved_path.read_text()) if saved_path.exists() else {}
        now = Discovery(self.e, self.c).fingerprint()
        out: dict[str, Any] = {"openapi_changed": saved.get("openapi") != now["openapi"],
                               "tables_changed": saved.get("tables") != now["tables"], "affected": []}
        if out["tables_changed"]:
            known = {p["table"] for p in self.w.processes}
            current = {t: {c.name for c in self.c.columns(t)} for t in self.c.tables if t in known}
            for p in self.w.processes:
                cols = [p.get("column")] + list((p.get("target") or {}).get("order") or [])
                if p["table"] not in current or any(c and c not in current[p["table"]] for c in cols):
                    out["affected"].append(p["name"])
        return out


def write_report(entry: CloneEntry, results: list[dict[str, Any]], drift: dict[str, Any],
                 disabled: list[dict[str, Any]], ui: list[dict[str, Any]] | None = None) -> Path:
    when = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [f"# Readiness: {entry.name}", "",
             f"Checked {when} against {entry.url}. Each process fired one real event, was read back through the "
             "clone's own API reads (GET, and POST endpoints named like reads), checked for invariants (foreign keys, known statuses, 2xx), and undone. "
             "Failing processes are disabled (readiness.json); `overrides.processes.<name>.enabled: true` "
             "re-enables one.", "",
             "| process | result | evidence | reason and fix suggestion |", "|---|---|---|---|"]
    for r in results:
        mark = {"pass": "pass", "fail": "**fail**", "no target": "no target now"}[r["status"]]
        lines.append(f"| `{r['process']}` | {mark} | {r['evidence'].replace('|', '/')} | {r['reason'] or '-'} |")
    for p in disabled:
        why = p.get("disabled_by") or f"confidence {p.get('confidence', 0):.2f} below the 0.6 bar"
        lines.append(f"| `{p['name']}` | not checked (disabled) | {why} | enable in overrides to include it |")
    if ui is not None:
        lines += ["", "## On screen (`--ui`, through the proxy, no manual reload)", "",
                  "| process | page | result | change seen | screenshots |", "|---|---|---|---|---|"]
        for u in ui:
            shots = ", ".join(f"[{Path(s).name}](../../{s})" for s in u.get("screenshots", []))
            lines.append(f"| `{u['process']}` | {u.get('page') or '-'} | {'pass' if u['pass'] else '**fail**'} | "
                         f"{u.get('detail', '')} | {shots} |")
    lines += ["", "## Fingerprint drift since `wd init`", ""]
    if not drift["openapi_changed"] and not drift["tables_changed"]:
        lines.append("None: openapi.json and the table/column list match fingerprint.json.")
    else:
        lines.append(f"openapi changed: {drift['openapi_changed']}; tables changed: {drift['tables_changed']}; "
                     f"processes affected: {', '.join(drift['affected']) or 'none'}. Re-run `wd init`.")
    path = entry.dir / "readiness.md"
    path.write_text("\n".join(lines) + "\n")
    (entry.dir / "readiness.json").write_text(json.dumps(
        {"checked_at": when, "results": results, "drift": drift, "ui": ui}, indent=2, default=str) + "\n")
    return path


# ── pages that show an endpoint (for --ui) ─────────────────────────────────

_METHOD = re.compile(r"^\s*(?:public\s+|private\s+|export\s+)?(?:async\s+)?(?:function\s+)?(\w+)\s*"
                     r"(?:=\s*(?:async\s*)?\(|\(|:\s*(?:async\s*)?\()")


def _enclosing_name(text: str, pos: int) -> str | None:
    """The function or method a match sits in (nearest definition above it)."""
    for line in reversed(text[:pos].splitlines()[-40:]):
        m = _METHOD.match(line)
        if m and m.group(1) not in ("if", "for", "while", "switch", "return", "catch", "function"):
            return m.group(1)
    return None


def pages_for(entry: CloneEntry, api_path: str) -> list[str]:
    """Frontend routes whose page (directly or through what it imports or calls, up to 5 levels) reads `api_path`.

    Clients often call `/messages` on a base URL of `/api`; when the path sits in a shared API client, the chain
    follows the enclosing method's name (getMessages) to its callers instead of following the import."""
    root = entry.repo_path / "frontend"
    files = repo_mod.files(root, (".ts", ".tsx", ".js", ".jsx", ".vue"))
    texts = {f: f.read_text(errors="ignore") for f in files}
    parts = re.split(r"(\{\w+\})", api_path)

    def pattern(prefix_optional: bool) -> re.Pattern[str]:
        body = "".join(r"(?:\$\{[^}]+\}|[^/\"'`?]+)" if re.fullmatch(r"\{\w+\}", x) else re.escape(x) for x in parts)
        if prefix_optional and body.startswith(re.escape("/api")):
            body = r"(?:/api)?" + body[len(re.escape("/api")):]
        return re.compile(r"[\"'`]" + body + r"(?:[\"'`?]|\$\{)")

    exact, loose = pattern(False), pattern(True)
    seeds: dict[Path, set[str] | None] = {}
    for f, t in texts.items():
        m = exact.search(t) or loose.search(t)
        if not m:
            continue
        if len(re.findall(r"[\"'`]/(?:api/)?[a-z][\w-]*/", t)) > 15:  # a shared API client: follow the method
            names = {n for mm in loose.finditer(t) if (n := _enclosing_name(t, mm.start()))}
            for name in names:
                call = re.compile(rf"\.{re.escape(name)}\s*\(|\b{re.escape(name)}\s*\(")
                for g, u in texts.items():
                    if g != f and call.search(u):
                        seeds[g] = None
        else:
            seeds[f] = None
    routes: set[str] = set()
    seen: set[Path] = set()
    frontier = set(seeds)
    for _ in range(6):
        nxt: set[Path] = set()
        for f in frontier - seen:
            seen.add(f)
            rel = f.relative_to(root).as_posix()
            if re.match(r"(src/)?app/.*(page|layout)\.(t|j)sx?$", rel):
                segs = rel.split("/")[1 if rel.startswith("app/") else 2:-1]
                route = "/" + "/".join(x for x in segs if not x.startswith("("))
                routes.add("/" if rel.rsplit("/", 1)[-1].startswith("layout") else (route.rstrip("/") or "/"))
                continue
            stem = f.stem if f.stem != "index" else f.parent.name
            imp = re.compile(rf"from\s+[\"'][^\"']*/{re.escape(stem)}(/index)?[\"']|import\s+{re.escape(stem)}\b")
            nxt |= {g for g, t in texts.items() if g not in seen and imp.search(t)}
        frontier = nxt
    return sorted(routes, key=lambda r: (r.count("["), len(r)))


def fill_route(route: str, bag: dict[str, Any]) -> str | None:
    def val(name: str) -> Any:
        return bag.get(name) if bag.get(name) is not None else bag.get(name.lower().replace("_", ""))

    params = re.findall(r"\[\.{0,3}(\w+)\]", route)
    if any(val(p) is None for p in params):
        return None
    return re.sub(r"\[\.{0,3}(\w+)\]", lambda m: str(val(m.group(1))), route)


def ui_routes(entry: CloneEntry, r: dict[str, Any], results: list[dict[str, Any]]) -> list[str]:
    """Pages to watch for a passing process: routes whose page reads a reflecting endpoint. An endpoint about one
    entity ({slug}) only counts on a route that names an entity ([slug]), not on a list page."""
    templates, bag = r.get("reflected_templates") or [], r.get("bag") or {}
    own = set((r.get("target") or {}).get("key") or {}) | set(r.get("own_columns") or [])
    if r["kind"] == "cascade":
        parent = next((x for x in results if x["process"] == r.get("follows")), {})
        word = r["process"].split(":")[1].split("<-")[0].rstrip("s").split("_")[-1]
        templates = [t for t in parent.get("reflected_templates") or [] if word in t]
        bag = parent.get("bag") or {}
    ranked = []
    for tpl in templates:
        tpl_params = re.findall(r"\{(\w+)\}", tpl)
        for route in pages_for(entry, tpl):
            route_params = re.findall(r"\[\.{0,3}(\w+)\]", route)
            if tpl_params and not route_params:
                continue
            filled = fill_route(route, bag)
            if filled and filled not in [x[-1] for x in ranked]:
                # the row's own page first, then list pages, then pages of a parent row (a doctor's page)
                tier = 2 if route_params and set(route_params) <= own else 1 if not route_params else 0
                ranked.append((tier, len(route_params), -len(filled), filled))
    return [x[-1] for x in sorted(ranked, reverse=True)]


def ui_check(entry: CloneEntry, world: World, client: CloneClient, results: list[dict[str, Any]],
             port: int, checker: "Checker") -> list[dict[str, Any]]:
    """For each passing process, repeat its check on screen: same setup, same fire time, same seed. Open the page
    that reads the reflecting endpoint through the proxy, fire, and see it change within 10 s without a reload.
    Playwright is a dev/test dependency only."""
    import threading

    from playwright.sync_api import sync_playwright

    from .proxy import serve_in_thread

    stop = threading.Event()
    serve_in_thread(entry, world, port, stop)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    shots_dir = RUNS_DIR / f"check-ui-{entry.name}-{stamp}"
    shots_dir.mkdir(parents=True, exist_ok=True)
    read_text = "() => document.body ? document.body.innerText : ''"
    by_name = {r["process"]: r for r in results}
    out = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            for r in results:
                if not r["pass"]:
                    continue
                fire_name = r.get("follows") if r["kind"] == "cascade" else r["process"]
                fired = by_name.get(fire_name, r)
                item: dict[str, Any] = {"process": r["process"], "pass": False, "detail": ""}
                routes = ui_routes(entry, r, results)
                if not routes:
                    item["detail"] = "no frontend page found that reads the reflecting endpoint"
                    out.append(item)
                    continue
                for route in routes[:6]:
                    marker = client.marker()
                    if fired.get("setup_endpoint"):
                        checker.setup_target(world.process(fire_name))
                    page.goto(f"http://localhost:{port}{route}", wait_until="networkidle")
                    page.wait_for_timeout(1500)
                    page.evaluate("window.__wdCheckMark = 'same'")
                    before = page.evaluate(read_text)
                    page.wait_for_timeout(1500)
                    if page.evaluate(read_text) != before:
                        revert(client, client.since(marker))
                        item.update(page=route, detail="page changes on its own; cannot attribute a change")
                        continue
                    safe = re.sub(r"[^\w.-]+", "_", r["process"])
                    shot_b = shots_dir / f"{safe}-before.png"
                    page.screenshot(path=str(shot_b))
                    eng = Engine(entry, world, client, mode="check", seed=11, record=False, log=lambda _m: None)
                    eng.fire(world.process(fire_name), dt.datetime.fromisoformat(fired["fire_at"]), f"{fire_name}#ui")
                    t0 = dt.datetime.now()
                    after = before
                    reload_mode = world.refresh == "reload"  # the live script reloads by itself once idle
                    limit = 20 if reload_mode else 10
                    while (dt.datetime.now() - t0).total_seconds() < limit and (after == before or not after.strip()):
                        page.wait_for_timeout(250)
                        try:
                            after = page.evaluate(read_text)
                        except Exception:  # the page is mid-reload
                            after = ""
                    secs = round((dt.datetime.now() - t0).total_seconds(), 1)
                    page.wait_for_load_state("networkidle")
                    page.wait_for_timeout(1500)
                    try:
                        after = page.evaluate(read_text) or after
                    except Exception:
                        pass
                    same = reload_mode or page.evaluate("window.__wdCheckMark === 'same'")
                    page.wait_for_timeout(500)
                    shot_a = shots_dir / f"{safe}-after.png"
                    page.screenshot(path=str(shot_a))
                    revert(client, client.since(marker))
                    changed = after != before
                    how = "reloaded by the live script once idle (refresh: reload)" if reload_mode else "no reload"
                    item.update(page=route, screenshots=[str(shot_b), str(shot_a)], **{"pass": changed and same},
                                detail=(f"changed after {secs}s, {how}" if changed and same else
                                        "page reloaded" if changed else f"no visible change within {limit} s"))
                    if item["pass"]:
                        break
                out.append(item)
            browser.close()
    finally:
        stop.set()
    return out
