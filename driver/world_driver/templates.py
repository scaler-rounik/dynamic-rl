"""Learn write templates from a clone's own API (`wd init` step 2).

For every write endpoint in openapi.json (minus platform routes) we build a valid request from its schema and
existing rows, call it once as the agent, capture the change-log rows it produced, and undo them. The bundle
becomes a parameterised template, so another person's version of the same action can be replayed as SQL with
all of the app's side effects (a message also writes mention and activity rows, a booking also writes a
notification).

Placeholders: {actor} (the acting person's id), {now} (virtual clock, in the column's format), {new_id}
(a fresh key shaped like the observed one), {input.<field>} (a request value), {input.<field>.<column>}
(a column of the row that request value points at), {step<k>.<column>} (a value written by an earlier step).
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from typing import Any

from .client import Change, CloneClient, SqlError
from .sqlutil import ident, lit
from .undo import revert
from .values import parse_time, time_format

FREE_TEXT = re.compile(r"(^|_)(text|body|message|content|comment|description|note|details|review|summary)$", re.I)
UUID_ANY = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)

PLATFORM = re.compile(r"^/api/(sql|state|v2/state|seed|grade|dbchangelog|schema|health|status|auth|webhook|hub|mcp|"
                      r"reset|env|live|openapi|docs|redoc)(/|$)")
WRITE_METHODS = ("post", "put", "patch", "delete")


class CannotBuild(Exception):
    """A valid request could not be built from the schema and the rows that exist."""


@dataclass
class Source:
    table: str
    column: str


@dataclass
class Request:
    method: str
    path_template: str
    path: str
    body: dict[str, Any] | None
    inputs: dict[str, Any] = field(default_factory=dict)        # field -> value used
    sources: dict[str, Source] = field(default_factory=dict)    # field -> where the value came from
    rows: dict[str, dict[str, Any]] = field(default_factory=dict)  # field -> the row it points at


def _deref(spec: dict[str, Any], schema: dict[str, Any] | None) -> dict[str, Any]:
    seen = 0
    while schema and "$ref" in schema and seen < 10:
        name = schema["$ref"].split("/")[-1]
        schema = spec.get("components", {}).get("schemas", {}).get(name, {})
        seen += 1
    return schema or {}


def _types(spec: dict[str, Any], schema: dict[str, Any]) -> list[dict[str, Any]]:
    schema = _deref(spec, schema)
    for key in ("anyOf", "oneOf"):
        if key in schema:
            return [_deref(spec, s) for s in schema[key] if _deref(spec, s).get("type") != "null"]
    return [schema]


def _norm(word: str) -> str:
    return word.lower().replace("-", "_")


class Learner:
    def __init__(self, client: CloneClient, agent: dict[str, Any] | None, now: dt.datetime):
        self.c = client
        self.agent = agent
        self.now = now
        self.spec = client.get("/api/openapi.json").json()
        self.tables = [t for t in client.tables if t not in ("dbchangelog", "alembic_version")]

    # ── finding where a request value lives ────────────────────────────────
    def _table_for_word(self, word: str) -> list[str]:
        w = _norm(word).rstrip("s")
        exact = [t for t in self.tables if _norm(t).rstrip("s") == w]
        if exact:
            return exact
        return sorted((t for t in self.tables if w and (_norm(t).endswith("_" + w + "s") or _norm(t).endswith("_" + w)
                       or _norm(t).startswith(w))), key=len)

    def source_for(self, name: str, path_template: str = "") -> Source | None:
        cols = {t: {c.name for c in self.c.columns(t)} for t in self.tables}
        segments = [s for s in path_template.split("/") if s and not s.startswith("{") and s != "api"]
        hint = segments[-1] if segments else ""
        # 1. "<thing>_<column>" -> the <thing> table's <column> (provider_slug, slot_id, appointment_public_id)
        tokens = name.split("_")
        for i in range(1, len(tokens)):
            word, col = "_".join(tokens[:i]), "_".join(tokens[i:])
            if word in ("public", "external", "item", "member", "saved"):
                continue
            for t in self._table_for_word(word):
                if col in cols[t]:
                    return Source(t, col)
        # 2. an exact column name, preferring a table named after a path segment (nearest segment first)
        holders = [t for t in self.tables if name in cols[t]]
        for seg in reversed(segments):
            near = [t for t in holders if _norm(seg).rstrip("s") in _norm(t)]
            if near:
                return Source(sorted(near, key=len)[0], name)
        if holders:
            return Source(holders[0], name)
        # 3. a generic id param -> the table named after the preceding path segment
        if name.endswith("id"):
            seg = path_template.split("/{" + name + "}")[0].split("/")[-1]
            for t in self._table_for_word(seg):
                if "id" in cols[t]:
                    return Source(t, "id")
        return None

    def pick_row(self, src: Source, related: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
        """A row for a request value: linked to rows already picked, the agent's own if the table has an owner,
        free and upcoming if it is a resource, else the newest."""
        conds, order = [], ["rowid DESC"]
        fks = {f.column: f.ref_table for f in self.c.foreign_keys(src.table)}
        for col, ref in fks.items():
            for other in related.values():
                if other.get("__table") == ref and "id" in other:
                    conds.append(f"{ident(col)} = {lit(other['id'])}")
            if self.agent and ref == self.agent["table"]:
                conds.append(f"{ident(col)} = {lit(self.agent['id'])}")
        colnames = {c.name: c for c in self.c.columns(src.table)}
        for name in colnames:
            if re.fullmatch(r"is_(booked|taken|sold|reserved|held|full)", name):
                conds.append(f"{ident(name)} = 0")
            if name in ("slot_date", "start_date", "date") or name.endswith("_date"):
                conds.append(f"{ident(name)} >= {lit(self.now.date().isoformat())}")
                order = [ident(name), "rowid"]
        where = " AND ".join(conds) or "1"
        cols = self.c.readable(src.table)
        rows = self.c.query(f"SELECT {cols} FROM {ident(src.table)} WHERE {where} ORDER BY {', '.join(order)} LIMIT 1")
        if not rows and conds:
            rows = self.c.query(f"SELECT {cols} FROM {ident(src.table)} ORDER BY rowid DESC LIMIT 1")
        return {**rows[0], "__table": src.table} if rows else None

    def _sample(self, spec_schema: dict[str, Any], name: str) -> Any:
        t = _types(self.spec, spec_schema)[0]
        if "examples" in spec_schema and spec_schema["examples"]:
            return spec_schema["examples"][0]
        if "example" in spec_schema:
            return spec_schema["example"]
        if t.get("enum"):
            return t["enum"][0]
        kind, fmt = t.get("type"), t.get("format")
        if kind == "string" and fmt == "date-time":
            return self.now.strftime("%Y-%m-%dT%H:%M:%SZ")
        if kind == "string" and fmt == "date":
            return self.now.date().isoformat()
        if kind == "string":
            return "Thanks, see you then"
        if kind == "integer":
            return 1
        if kind == "number":
            return 1.0
        if kind == "boolean":
            return True
        if kind == "array":
            return []
        if kind == "object":
            return {}
        raise CannotBuild(f"no value for field {name!r} of type {kind!r}")

    def build(self, method: str, path_template: str, op: dict[str, Any]) -> Request:
        params = [p for p in op.get("parameters", []) if p.get("in") == "path"]
        body_schema = _deref(self.spec, (((op.get("requestBody") or {}).get("content") or {})
                                         .get("application/json") or {}).get("schema"))
        req = Request(method.upper(), path_template, path_template, None)
        fields: list[tuple[str, dict[str, Any], bool, str]] = [(p["name"], p.get("schema", {}), True, "path")
                                                                for p in params]
        required = set(body_schema.get("required", []))
        for name, sch in (body_schema.get("properties") or {}).items():
            fields.append((name, sch, name in required, "body"))
        # Most specific first: ids before slugs before names, so later fields follow earlier rows' foreign keys.
        fields.sort(key=lambda f: (0 if f[0].endswith("_id") or f[0] == "id" else 1 if f[3] == "path" else 2))
        body: dict[str, Any] = {}
        for name, sch, needed, where in fields:
            src = self.source_for(name, path_template)
            value = None
            if src:
                linked = self._from_related(src, req.rows)
                row = linked or self.pick_row(src, req.rows)
                if row is not None:
                    value = row[src.column]
                    req.rows[name], req.sources[name] = row, src
            if value is None and needed:
                value = self._sample(sch, name)
            if value is None:
                continue
            req.inputs[name] = value
            if where == "path":
                req.path = req.path.replace("{" + name + "}", str(value))
            else:
                body[name] = value
        if body_schema:
            req.body = body
        return req

    def _from_related(self, src: Source, rows: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
        for row in rows.values():
            fks = {f.column: f.ref_table for f in self.c.foreign_keys(row["__table"])}
            for col, ref in fks.items():
                if ref == src.table and row.get(col) is not None:
                    got = self.c.query(f"SELECT {self.c.readable(ref)} FROM {ident(ref)} WHERE id = {lit(row[col])} LIMIT 1")
                    if got:
                        return {**got[0], "__table": ref}
        return None

    # ── turning a captured bundle into a template ──────────────────────────
    def parameterise(self, req: Request, changes: list[Change]) -> dict[str, Any]:
        steps: list[dict[str, Any]] = []
        new_ids: dict[tuple[str, str], str] = {}  # (table, str(value)) -> "{stepK.col}"
        for k, ch in enumerate(changes):
            pk = self.c.primary_key(ch.table)
            ctx = {"table": ch.table, "op": ch.op, "pk": pk,
                   "fks": {f.column: f.ref_table for f in self.c.foreign_keys(ch.table)},
                   "unique": self.c.unique_columns(ch.table),
                   "text": {c.name for c in self.c.columns(ch.table) if "CHAR" in c.type or "TEXT" in c.type}}
            values = ch.new if ch.op != "DELETE" else ch.old
            if values is None:
                continue
            formats: dict[str, str] = {}
            params = {col: self._placeholder(col, val, ctx, req, new_ids, formats) for col, val in values.items()}
            step: dict[str, Any] = {"op": ch.op, "table": ch.table, "values": params, "formats": formats}
            if ch.op == "UPDATE":
                step["values"] = {c: v for c, v in params.items() if (ch.old or {}).get(c) != (ch.new or {}).get(c)}
            if ch.op != "INSERT":
                key_ctx = dict(ctx, op="KEY")
                step["where"] = {c: self._placeholder(c, (ch.old or ch.new or {}).get(c), key_ctx, req, new_ids, {})
                                 for c in pk}
                step["values"] = step["values"] if ch.op == "UPDATE" else {}
            else:
                step["id_examples"] = {c: values[c] for c in pk}
                for c in pk:
                    new_ids[(ch.table, str(values[c]))] = f"{{step{k}.{c}}}"
            steps.append(step)
        return {"endpoint": f"{req.method} {req.path_template}", "inputs": {
            n: {"table": s.table, "column": s.column, "example": req.inputs.get(n)} for n, s in req.sources.items()},
            "literal_inputs": {n: v for n, v in req.inputs.items() if n not in req.sources},
            "steps": steps, "sql": [self.render_sql(s) for s in steps]}

    def _placeholder(self, col: str, val: Any, ctx: dict[str, Any], req: Request,
                     new_ids: dict[tuple[str, str], str], formats: dict[str, str]) -> Any:
        """Which placeholder a captured value stands for (most specific rule first)."""
        agent_id = (self.agent or {}).get("id")
        agent_table = (self.agent or {}).get("table")
        is_key = col in ctx["pk"] or col in ctx["fks"]
        if ctx["op"] == "INSERT" and col in ctx["pk"]:
            return "{new_id}"
        if val is None or isinstance(val, bool):
            return val
        owner_like = ctx["fks"].get(col) == agent_table or re.search(r"(^|_)(user|owner|author|member|sender)", col)
        if agent_id is not None and str(val) == str(agent_id) and owner_like:
            return "{actor}"
        ref = ctx["fks"].get(col)
        if ref and (ref, str(val)) in new_ids:
            return new_ids[(ref, str(val))]
        meaningful = len(str(val)) > 1 or is_key
        if meaningful:
            for name, value in req.inputs.items():
                if str(value) == str(val):
                    return f"{{input.{name}}}"
            for name, row in req.rows.items():
                for rc, rv in row.items():
                    if rc != "__table" and rv is not None and str(rv) == str(val) and (
                            len(str(val)) > 1 or rc in ("id", col)):
                        return f"{{input.{name}.{rc}}}"
        if ctx["op"] == "INSERT" and isinstance(val, str) and (col in ctx["unique"] or UUID_ANY.search(val)):
            return "{unique}"
        when = parse_time(val)
        if when and abs((when - self.now).total_seconds()) < 36 * 3600:
            fmt = time_format(val)
            if fmt:
                formats[col] = fmt
                return "{now}"
        if ctx["op"] == "INSERT" and col in ctx["text"] and isinstance(val, str) and (
                FREE_TEXT.search(col) and len(val) >= 12 or len(val) >= 60):
            return "{text}"
        return val

    @staticmethod
    def render_sql(step: dict[str, Any]) -> str:
        def show(v: Any) -> str:
            return v if isinstance(v, str) and v.startswith("{") and v.endswith("}") else lit(v)
        t = ident(step["table"])
        if step["op"] == "INSERT":
            cols = ", ".join(ident(c) for c in step["values"])
            return f"INSERT INTO {t} ({cols}) VALUES ({', '.join(show(v) for v in step['values'].values())})"
        where = " AND ".join(f"{ident(c)} = {show(v)}" for c, v in step.get("where", {}).items()) or "<row>"
        if step["op"] == "UPDATE":
            sets = ", ".join(f"{ident(c)} = {show(v)}" for c, v in step["values"].items())
            return f"UPDATE {t} SET {sets} WHERE {where}"
        return f"DELETE FROM {t} WHERE {where}"

    # ── the whole pass ─────────────────────────────────────────────────────
    def learn(self) -> dict[str, Any]:
        templates, skipped = [], []
        for path, ops in sorted(self.spec.get("paths", {}).items()):
            if PLATFORM.match(path):
                continue
            for method, op in ops.items():
                if method not in WRITE_METHODS:
                    continue
                endpoint = f"{method.upper()} {path}"
                try:
                    req = self.build(method, path, op)
                except (CannotBuild, SqlError) as exc:
                    skipped.append({"endpoint": endpoint, "reason": f"could not build a request: {exc}"[:300]})
                    continue
                marker = self.c.marker()
                try:
                    resp = self.c.t.request(req.method, req.path, json=req.body)
                finally:
                    changes = self.c.since(marker)
                    undo = revert(self.c, changes) if changes else None
                if undo and undo.errors:
                    skipped.append({"endpoint": endpoint, "reason": f"UNDO FAILED: {undo.errors[:2]}"})
                    raise RuntimeError(f"undo failed after {endpoint}: {undo.errors[:2]}")
                if not 200 <= resp.status_code < 300:
                    detail = resp.text[:160].replace("\n", " ")
                    skipped.append({"endpoint": endpoint, "reason": f"answered {resp.status_code}: {detail}",
                                    "request": {"path": req.path, "body": req.body}})
                    continue
                if not changes:
                    skipped.append({"endpoint": endpoint, "reason": "succeeded but changed nothing in the DB"})
                    continue
                tpl = self.parameterise(req, changes)
                tpl["learned_from"] = {"path": req.path, "body": req.body, "status": resp.status_code}
                tpl["tables"] = sorted({s["table"] for s in tpl["steps"]})
                templates.append(tpl)
        return {"templates": templates, "skipped": skipped}
