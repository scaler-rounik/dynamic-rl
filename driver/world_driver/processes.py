"""The eight generic processes, written once and driven only by world.yaml data.

Each executor picks a target from a deterministically ordered candidate list, picks an actor, and writes
through `undo.Writer` (so every row it touches is labelled `world:<actor>` and can be undone). Values it
writes come from the event's virtual time and per-(seed, name) RNG streams, never from wall time.
"""

from __future__ import annotations

import datetime as dt
import random
import re
from dataclasses import dataclass, field
from typing import Any, Callable

from .client import CHANGELOG, CloneClient, SqlError
from .sqlutil import ident, in_list, lit
from .text import TextSource
from .undo import Writer
from .values import format_time, label_pattern, new_id_like, parse_time, render_label, time_format

CREATED = re.compile(r"(created|posted|sent|submitted|published|added|updated|modified|review_date|^ts$|_ts$)", re.I)
READ_FLAG = re.compile(r"^(is_)?(read|seen|viewed|opened)$", re.I)
DISPLAY = ("display_name", "full_name", "real_name", "name", "title", "first_name", "username", "label")
PERSON_DISPLAY = ("display_name", "displayName", "full_name", "fullName", "real_name", "realName", "name", "first_name",
                  "firstName", "username")
PEOPLE_HINT = re.compile(r"^(e_?mail|user_?name|first_?name|last_?name|phone|password(_?hash)?)$", re.I)
SYSTEM_ACTORS = {"clock", "market"}
CANDIDATES = 200


class NoOp(Exception):
    """A valid "do nothing": no target, nobody awake, nothing due."""


@dataclass
class Outcome:
    status: str = "ok"            # ok | noop | failed
    actor: str | None = None
    target: dict[str, Any] | None = None
    statements: list[str] = field(default_factory=list)
    changes: list[dict[str, Any]] = field(default_factory=list)
    text: dict[str, Any] = field(default_factory=dict)
    note: str = ""


def singular(table: str) -> str:
    parts = table.split("_")
    base = parts[-2] if len(parts) > 1 and parts[-1] in ("users", "members", "profiles", "accounts") else parts[-1]
    return base[:-3] + "y" if base.endswith("ies") else base[:-1] if base.endswith("s") else base


class Protected:
    """Rows grader tasks depend on. Never updated, deleted, or taken (nor resources whose parent is protected)."""

    def __init__(self, data: dict[str, Any] | None, dynamic_tasks: list[str] | None = None):
        self.rows: dict[str, set[Any]] = {}
        dynamic = set(dynamic_tasks or [])
        for task_id, t in ((data or {}).get("tasks") or {}).items():
            if task_id in dynamic:
                continue
            for table, keys in t.get("rows", {}).items():
                self.rows.setdefault(table, set()).update(keys)

    def exclusion(self, client: CloneClient, table: str, parents: bool = False,
                  skip_parents: tuple[str, ...] = ()) -> str | None:
        """SQL keeping protected rows out of a candidate list. With `parents` (take), also rows whose foreign-key
        parent is protected (a protected provider's slots), except through `skip_parents` (the agent's own row:
        tasks naming the agent must not freeze everything the agent owns)."""
        conds = []
        pk = client.primary_key(table)
        if len(pk) == 1 and self.rows.get(table):
            conds.append(f"{ident(pk[0])} NOT IN {in_list(sorted(self.rows[table], key=str))}")
        for fk in client.foreign_keys(table) if parents else []:
            keys = self.rows.get(fk.ref_table)
            if keys and fk.ref_table not in skip_parents:
                conds.append(f"({ident(fk.column)} IS NULL OR {ident(fk.column)} NOT IN {in_list(sorted(keys, key=str))})")
        return " AND ".join(conds) or None


class Context:
    """Shared, per-run state: the clone, the world, RNG streams, text sources, cached formats."""

    def __init__(self, client: CloneClient, world: Any, seed: int, protected: Protected,
                 clone_now: Callable[[], dt.datetime], llm: Callable[..., str | None] | None = None):
        self.c = client
        self.world = world
        self.seed = seed
        self.protected = protected
        self.clone_now = clone_now
        self.text = TextSource(client, world.pack, llm)
        self._rngs: dict[str, random.Random] = {}
        self._fmts: dict[tuple[str, str], str] = {}
        self._pools: dict[str, list[Any]] = {}
        self._ranges: dict[tuple[str, str], tuple[Any, Any]] = {}

    def agent_ids(self, table: str | None) -> list[Any]:
        """The agent's row ids in a people table: its own row, or alias rows (members of the agent's users row)."""
        agent = self.world.agent or {}
        if not agent:
            return []
        if table == agent.get("table"):
            return [agent.get("id")]
        for a in agent.get("aliases") or []:
            if a["table"] == table:
                return list(a["ids"])
        return []

    def rng(self, name: str) -> random.Random:
        if name not in self._rngs:
            self._rngs[name] = random.Random(f"{self.seed}:{name}")
        return self._rngs[name]

    def activity(self, when: dt.datetime) -> float:
        curve = self.world.pack.get("activity") or [0.5] * 24
        hour = (when.hour + int(self.world.pack.get("timezone_offset_hours", 0))) % 24
        return float(curve[hour])

    def time_fmt(self, table: str, column: str) -> str:
        key = (table, column)
        if key not in self._fmts:
            sample = self.c.scalar(f"SELECT {ident(column)} FROM {ident(table)} WHERE {ident(column)} IS NOT NULL "
                                   f"ORDER BY rowid DESC LIMIT 1")
            fmt = time_format(sample)
            if fmt is None:
                ctype = next((c.type for c in self.c.columns(table) if c.name == column), "")
                fmt = "%Y-%m-%d" if ctype == "DATE" else "%H:%M:%S" if ctype == "TIME" else "%Y-%m-%d %H:%M:%S.%f"
            self._fmts[key] = fmt
        return self._fmts[key]

    def fmt(self, table: str, column: str, when: dt.datetime) -> Any:
        return format_time(when, self.time_fmt(table, column))

    def original_rows(self, table: str, author: str | None = None, author_table: str | None = None) -> str | None:
        """SQL condition for rows that were neither added by the world nor written by the agent: what real people
        wrote. New rows are modelled on these, so the world never copies itself (which snowballs into the busiest
        conversation) or the agent's own words."""
        conds = []
        if CHANGELOG in self.c.tables:
            conds.append(f"rowid NOT IN (SELECT json_extract(details, '$.rowid') FROM {CHANGELOG} WHERE author LIKE "
                         f"'world%' AND json_extract(details, '$.table') = {lit(table)} AND "
                         f"json_extract(details, '$.operation') = 'INSERT')")
        mine = self.agent_ids(author_table) if author and author_table else []
        if mine:
            conds.append(f"({ident(author)} IS NULL OR {ident(author)} NOT IN ({', '.join(lit(i) for i in mine)}))")
        return " AND ".join(conds) or None

    def pool(self, table: str, key: str, where: str | None) -> list[Any]:
        if table not in self._pools:
            w = f" WHERE {where}" if where else ""
            self._pools[table] = [r["k"] for r in self.c.query(
                f"SELECT {ident(key)} AS k FROM {ident(table)}{w} ORDER BY {ident(key)} LIMIT 500")]
        return self._pools[table]

    def value_range(self, table: str, column: str) -> tuple[Any, Any]:
        key = (table, column)
        if key not in self._ranges:
            row = self.c.query(f"SELECT min({ident(column)}) AS lo, max({ident(column)}) AS hi FROM {ident(table)}")[0]
            self._ranges[key] = (row["lo"], row["hi"])
        return self._ranges[key]

    def new_key(self, table: str, column: str, rng: random.Random) -> Any:
        ctype = next((c.type for c in self.c.columns(table) if c.name == column), "")
        if "INT" in ctype:
            return int(self.c.scalar(f"SELECT COALESCE(MAX({ident(column)}), 0) + 1 FROM {ident(table)}"))
        examples = [r["v"] for r in self.c.query(f"SELECT {ident(column)} AS v FROM {ident(table)} "
                                                 f"ORDER BY rowid DESC LIMIT 5")]
        for attempt in range(25):
            candidate = new_id_like(examples, rng, extra=attempt // 5)  # widen when the id space is crowded
            if not self.c.query(f"SELECT 1 AS x FROM {ident(table)} WHERE {ident(column)} = {lit(candidate)} LIMIT 1"):
                return candidate
        raise SqlError(f"could not find a free {table}.{column}")

    def new_unique(self, table: str, column: str, example: Any, rng: random.Random) -> Any:
        if isinstance(example, int):
            return self.new_key(table, column, rng)
        if isinstance(example, str) and re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
                                                  example, re.I):
            return new_id_like([example], rng)  # a (prefixed) UUID gets a new UUID
        if isinstance(example, str) and re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)+", example):
            return f"{example}-{rng.randrange(1000, 9999)}"
        return new_id_like([example], rng)

    def display_names_for(self, table: str, key: Any) -> Any:
        """A person's display name: from their own row, or through a linked people row (members -> users)."""
        cols = {c.name for c in self.c.columns(table)}
        pk = self.c.primary_key(table)
        if len(pk) != 1:
            return None
        for col in (c for c in PERSON_DISPLAY if c in cols):  # a name, never a job title
            value = self.c.scalar(f"SELECT {ident(col)} FROM {ident(table)} WHERE {ident(pk[0])} = {lit(key)}")
            if value:
                return value
        # Follow links to a people table first: a member row links to its workspace (which has a "name" too) and to
        # its user, and the person's name is the user's. The stable sort keeps the schema's order among equals.
        links = []
        for fk in self.c.foreign_keys(table):
            ref_cols = [c.name for c in self.c.columns(fk.ref_table)]
            names = [c for c in PERSON_DISPLAY if c in ref_cols]
            if names:
                links.append((-sum(1 for c in ref_cols if PEOPLE_HINT.match(c)), fk, names))
        for _, fk, names in sorted(links, key=lambda x: x[0]):
            for rc in names:  # an empty display name falls back to the next name column
                value = self.c.scalar(f"SELECT r.{ident(rc)} FROM {ident(table)} t JOIN {ident(fk.ref_table)} r ON "
                                      f"r.{ident(fk.ref_column or 'id')} = t.{ident(fk.column)} WHERE "
                                      f"t.{ident(pk[0])} = {lit(key)}")
                if value:
                    return value
        return None

    def display_names(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        """{provider: "Dr. Ada Lane", ...} for the row's foreign-key parents (for text templates)."""
        out: dict[str, Any] = {}
        for fk in self.c.foreign_keys(table):
            if row.get(fk.column) is None:
                continue
            cols = {c.name for c in self.c.columns(fk.ref_table)}
            col = next((c for c in DISPLAY if c in cols), None)
            if col:
                ref_col = fk.ref_column or "id"
                out[singular(fk.ref_table)] = self.c.scalar(
                    f"SELECT {ident(col)} FROM {ident(fk.ref_table)} WHERE {ident(ref_col)} = {lit(row[fk.column])}")
        return out


# ── shared helpers ─────────────────────────────────────────────────────────

def _when_label(value: Any) -> str | None:
    when = parse_time(value)
    if when is None:
        return None
    hour = when.strftime("%I:%M%p").lstrip("0").lower()
    return f"{when.strftime('%a, %b')} {when.day} at {hour}"


def candidates(proc: dict[str, Any], ctx: Context, now: dt.datetime, extra: str | None = None) -> list[dict[str, Any]]:
    table = proc["table"]
    target = proc.get("target") or {}
    agent_table = (ctx.world.agent or {}).get("table")
    conds = [target.get("where"), extra,
             ctx.protected.exclusion(ctx.c, table, parents=proc["kind"] == "take",
                                     skip_parents=(agent_table,) if agent_table else ())]
    if target.get("upcoming"):
        conds.append(f"{ident(target['upcoming'])} >= {lit(ctx.fmt(table, target['upcoming'], now))}")
    if target.get("due"):
        conds.append(f"{ident(target['due'])} <= {lit(ctx.fmt(table, target['due'], now))}")
    where = " AND ".join(f"({c})" for c in conds if c) or "1"
    order = ", ".join(ident(c) for c in (target.get("order") or [])) or "rowid"
    return ctx.c.query(f"SELECT rowid AS __rowid, * FROM {ident(table)} WHERE {where} ORDER BY {order}, rowid "
                       f"LIMIT {CANDIDATES}")


def pick_actor(proc: dict[str, Any], target: dict[str, Any] | None, ctx: Context, now: dt.datetime) -> tuple[str, Any]:
    """(label, key) of who acts. Actors wake by the pack's hourly activity; nobody awake -> NoOp."""
    a = proc.get("actor") or {}
    rng = ctx.rng(f"actor:{proc['name']}")
    awake = ctx.activity(now)
    if a.get("self") and target:
        pk = ctx.c.primary_key(proc["table"])
        return f"{singular(proc['table'])}-{target[pk[0]]}", target[pk[0]]
    if a.get("column") and a.get("table") and not a.get("others") and target and target.get(a["column"]) is not None:
        return f"{singular(a['table'])}-{target[a['column']]}", target[a["column"]]
    if a.get("others"):
        key = (ctx.c.primary_key(a["table"]) or ["id"])[0]
        mine = ctx.agent_ids(a["table"])
        pool = ctx.pool(a["table"], key, f"{ident(key)} NOT IN ({', '.join(lit(i) for i in mine)})" if mine else None)
        if not pool:
            raise NoOp(f"no other {a['table']} rows to act")
        key = rng.choice(pool)
        for _ in range(5):  # prefer someone awake; the schedule already thinned events by the activity curve
            if rng.random() < awake:
                break
            key = rng.choice(pool)
        return f"{singular(a['table'])}-{key}", key
    name = a.get("synthetic") or "person"
    if name in SYSTEM_ACTORS:
        return name, None
    k = rng.randrange(1, 51)
    for _ in range(5):
        if rng.random() < awake:
            break
        k = rng.randrange(1, 51)
    return f"{name}-{k}", None


def choose(rows: list[dict[str, Any]], ctx: Context, name: str) -> dict[str, Any]:
    if not rows:
        raise NoOp("no candidate rows")
    return ctx.rng(f"target:{name}").choice(rows)


def target_ref(ctx: Context, table: str, row: dict[str, Any]) -> dict[str, Any]:
    pk = ctx.c.primary_key(table) or ["rowid"]
    return {"table": table, "key": {c: row.get(c, row.get("__rowid")) for c in pk}, "rowid": row.get("__rowid")}


# ── the processes ──────────────────────────────────────────────────────────

def take(proc, ctx: Context, w: Writer, now: dt.datetime, out: Outcome, pick: Callable) -> dict[str, Any]:
    row = choose(candidates(proc, ctx, now), ctx, proc["name"])
    pick(row)
    params = proc.get("params") or {}
    if "decrement" in params:
        col = ident(params["decrement"])
        w.run(f"UPDATE {ident(proc['table'])} SET {col} = {col} - 1 WHERE rowid = {int(row['__rowid'])} AND {col} > 0",
              proc["table"], [row["__rowid"]])
    else:
        w.update(proc["table"], [row["__rowid"]], params.get("set") or {})
    return row


def set_values(proc, ctx: Context, w: Writer, now: dt.datetime, out: Outcome, pick: Callable) -> dict[str, Any]:
    """cancel, and advance with fixed `set`, `cycle` (presence-like) or learned `transitions`."""
    row = choose(candidates(proc, ctx, now), ctx, proc["name"])
    pick(row)
    params = proc.get("params") or {}
    col = proc.get("column")
    rng = ctx.rng(f"value:{proc['name']}")
    if "set" in params:
        values = params["set"]
    elif "cycle" in params:
        values = {col: rng.choice([v for v in params["cycle"] if v != row.get(col)])}
    else:
        options = [b for a, b in params.get("transitions", []) if a == row.get(col)]
        if not options:
            raise NoOp(f"no learned transition from {row.get(col)!r}")
        values = {col: rng.choice(options)}
    w.update(proc["table"], [row["__rowid"]], values)
    return row


def drift(proc, ctx: Context, w: Writer, now: dt.datetime, out: Outcome, pick: Callable) -> dict[str, Any]:
    row = choose(candidates(proc, ctx, now), ctx, proc["name"])
    pick(row)
    col = proc["column"]
    cur = row.get(col)
    if not isinstance(cur, (int, float)) or isinstance(cur, bool):
        raise NoOp(f"{col} is not a number on this row")
    pct = float((ctx.world.pack.get("noise") or {}).get("drift_pct", 0.05))
    rng = ctx.rng(f"value:{proc['name']}")
    lo, hi = ctx.value_range(proc["table"], col)
    new: Any = cur * (1 + rng.uniform(-pct, pct))
    if isinstance(cur, int) or (proc.get("params") or {}).get("integer"):
        new = int(round(new)) if int(round(new)) != cur else cur + rng.choice([-1, 1])
    else:
        decimals = len(str(cur).split(".")[1]) if "." in str(cur) else 2
        new = round(new, max(1, min(decimals, 4)))
    if lo is not None and hi is not None:
        new = min(max(new, lo), hi)
    if new == cur:
        raise NoOp("drift produced no change")
    w.update(proc["table"], [row["__rowid"]], {col: new})
    return row


def expire(proc, ctx: Context, w: Writer, now: dt.datetime, out: Outcome, pick: Callable) -> dict[str, Any]:
    """Time by data: a stored end the world's clock has passed but the clone's clock has not is moved to the
    clone's now minus one second, so the clone itself shows it as expired."""
    col = proc["column"]
    clone_now = ctx.clone_now()
    if now <= clone_now:
        raise NoOp("the clone's own clock already covers this time")
    not_yet = f"{ident(col)} > {lit(ctx.fmt(proc['table'], col, clone_now))}"
    row = choose(candidates(proc, ctx, now, extra=not_yet), ctx, proc["name"])
    pick(row)
    w.update(proc["table"], [row["__rowid"]], {col: ctx.fmt(proc["table"], col, clone_now - dt.timedelta(seconds=1))})
    return row


def arrival(proc, ctx: Context, w: Writer, now: dt.datetime, out: Outcome, pick: Callable) -> dict[str, Any]:
    """A new row from someone else: a sibling copy of a recent row with new keys, times, text and author."""
    actor_key = pick(None)
    table = proc["table"]
    params = proc.get("params") or {}
    created = params.get("created")
    rng = ctx.rng(f"row:{proc['name']}")
    order = f"{ident(created)} DESC, rowid DESC" if created else "rowid DESC"
    where = (proc.get("target") or {}).get("where") or "1"  # pins (wd fire --where) aim where the row lands
    share = float(ctx.world.pack.get("visible_share", 0))
    conts = params.get("containers") or []
    if conts and ctx.rng(f"visible:{proc['name']}").random() < share:  # mostly where the agent can see it
        seen = []
        for cont in conts:
            mem = cont["membership"]
            mine = ctx.agent_ids(mem.get("person_table"))
            if mine:
                seen.append(f"{ident(cont['column'])} IN (SELECT {ident(mem['container'])} FROM {ident(mem['table'])} "
                            f"WHERE {ident(mem['person'])} IN ({', '.join(lit(i) for i in mine)}))")
        if seen:
            where = f"({where}) AND ({' OR '.join(seen)})"
    plain = (proc.get("target") or {}).get("where") or "1"
    actor = proc.get("actor") or {}
    original = ctx.original_rows(table, actor.get("column"), actor.get("table"))
    if original:
        where, plain = f"({where}) AND {original}", f"({plain}) AND {original}"
    recent = ctx.c.query(f"SELECT rowid AS __rowid, * FROM {ident(table)} WHERE {where} ORDER BY {order} LIMIT 100")
    if not recent and where != plain:  # nothing visible to model on: anywhere will do
        recent = ctx.c.query(f"SELECT rowid AS __rowid, * FROM {ident(table)} WHERE {plain} ORDER BY {order} LIMIT 100")
    if not recent:
        raise NoOp("no row to model a new one on")
    sib = rng.choice(recent)
    row = {k: v for k, v in sib.items() if k != "__rowid"}
    sib_created = parse_time(sib.get(created)) if created else None
    pk = ctx.c.primary_key(table)
    for c in pk:
        row[c] = ctx.new_key(table, c, ctx.rng(f"id:{table}"))
    for c in ctx.c.unique_columns(table) - set(pk):
        row[c] = ctx.new_unique(table, c, sib.get(c), ctx.rng(f"id:{table}"))
    fk_cols = {f.column for f in ctx.c.foreign_keys(table)}
    for group in ctx.c.unique_groups(table):  # e.g. (organization_id, number): renumber the non-key part
        free = [c for c in group if c not in fk_cols and c not in pk and sib.get(c) is not None]
        if free:
            row[free[-1]] = ctx.new_unique(table, free[-1], sib.get(free[-1]), ctx.rng(f"id:{table}"))
    for c in ctx.c.columns(table):
        v = sib.get(c.name)
        if c.name in pk or v is None:
            continue
        if CREATED.search(c.name) and parse_time(v) is not None:
            row[c.name] = ctx.fmt(table, c.name, now)
        elif isinstance(v, str) and sib_created is not None:
            pattern = label_pattern(v, sib_created)
            if pattern:
                row[c.name] = render_label(pattern, now)
    if actor.get("others") and actor.get("column"):
        actor_key = _member_author(proc, ctx, sib, actor, actor_key, out, w)
        row[actor["column"]] = actor_key
    if actor.get("name_column"):
        row[actor["name_column"]] = ctx.text.seed_reuse(table, actor["name_column"], ctx.rng(f"name:{proc['name']}"),
                                                        avoid=sib.get(actor["name_column"]))
    vars_ = {**ctx.display_names(table, row), "when": _when_label(now.isoformat()), "actor": out.actor, "now": now}
    children = _side_effects(params.get("children") or [], sib, pk, created, ctx)
    # Text comes from the same kind of place as where the row lands: a DM gets DM text, a channel channel text
    # (no "@channel" announcements in a DM), and only from what real people wrote.
    kind = next((f"{ident(cont['column'])} IS NOT NULL" for cont in conts if sib.get(cont["column"]) is not None), None)
    text_where = " AND ".join(x for x in (kind, original) if x) or None
    for c in (proc.get("text") or {}).get("columns", []):
        if children:  # keep the sibling's own text: its mentions and notifications refer to it
            out.text[c] = {"source": "seed_reuse", "value": row.get(c)}
            continue
        row[c], how = ctx.text.write(proc.get("text") or {}, table, c, vars_, ctx.rng(f"text:{proc['name']}"),
                                     avoid=sib.get(c), where=text_where)
        out.text[c] = {"source": how, "value": row[c]}
    w.insert(table, row)
    _bump_counters(table, row, ctx, w)
    old_author = sib.get(actor.get("column")) if actor.get("column") else None
    for spec, child in children:
        copy = {k: v for k, v in child.items() if not k.startswith("__")}
        for c in ctx.c.primary_key(spec["table"]):
            copy[c] = ctx.new_key(spec["table"], c, ctx.rng(f"id:{spec['table']}"))
        copy[spec["fk"]] = row[pk[0]]
        for c in ctx.c.columns(spec["table"]):
            v = child.get(c.name)
            if CREATED.search(c.name) and parse_time(v) is not None:
                copy[c.name] = ctx.fmt(spec["table"], c.name, now)
            elif READ_FLAG.match(c.name) or c.name.lower() in ("isread", "is_read"):
                copy[c.name] = 0
            elif old_author is not None and v == old_author and c.name != spec["fk"]:
                copy[c.name] = actor_key  # the new author also authored the side effects (mentionedBy, actor)
            elif c.name.lower().startswith("read") and c.name.lower().endswith("at"):
                copy[c.name] = None
        w.insert(spec["table"], copy)
        out.text.setdefault("_children", {"source": "copied", "value": []})["value"].append(spec["table"])
    return row


def _side_effects(specs: list[dict[str, Any]], sib: dict[str, Any], pk: list[str], created: str | None,
                  ctx: Context) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """The sibling's child rows written within 5 s of it (its mentions, its activity notifications)."""
    out = []
    when = parse_time(sib.get(created)) if created else None
    for spec in specs:
        rows = ctx.c.query(f"SELECT * FROM {ident(spec['table'])} WHERE {ident(spec['fk'])} = {lit(sib.get(pk[0]))} "
                           f"ORDER BY rowid LIMIT 20")
        for r in rows:
            t = parse_time(r.get(spec["created"]))
            if when is None or t is None or abs((t - when).total_seconds()) <= 5:
                out.append((spec, r))
    return out


def _member_author(proc: dict[str, Any], ctx: Context, sib: dict[str, Any], actor: dict[str, Any], key: Any,
                   out: Outcome, w: Writer) -> Any:
    """A person can only post where they are a member: when the new row lands in a conversation or channel with a
    membership table, its author is one of that container's members (never the agent)."""
    for cont in (proc.get("params") or {}).get("containers") or []:
        value = sib.get(cont["column"])
        mem = cont["membership"]
        if value is None or mem.get("person_table") != actor.get("table"):
            continue
        mine = {str(i) for i in ctx.agent_ids(actor.get("table"))}
        members = sorted((k for k in participants(ctx, proc["table"], cont, value) if str(k) not in mine), key=str)
        if not members:
            raise NoOp("nobody but the agent can post there")
        if key not in members:
            key = ctx.rng(f"member:{proc['name']}").choice(members)
            out.actor = f"{singular(actor['table'])}-{key}"
            w.author = f"world:{out.actor}"
        return key
    return key


def _bump_counters(table: str, row: dict[str, Any], ctx: Context, w: Writer) -> None:
    """A new child row bumps its parent's matching counter (provider_reviews -> providers.review_count)."""
    word = singular(table)
    for fk in ctx.c.foreign_keys(table):
        parent_cols = {c.name for c in ctx.c.columns(fk.ref_table)}
        counter = next((c for c in (f"{word}_count", f"{word}s_count", f"{word}Count") if c in parent_cols), None)
        if counter and row.get(fk.column) is not None:
            ref = fk.ref_column or "id"
            rowids = ctx.c.rowids(fk.ref_table, f"{ident(ref)} = {lit(row[fk.column])}")
            if rowids and fk.ref_table in ctx.c.changelog_tables:
                w.run(f"UPDATE {ident(fk.ref_table)} SET {ident(counter)} = COALESCE({ident(counter)}, 0) + 1 "
                      f"WHERE rowid IN {in_list(rowids)}", fk.ref_table, rowids)


def cascade(proc, ctx: Context, w: Writer, now: dt.datetime, out: Outcome, parent: dict[str, Any],
            parent_proc: dict[str, Any]) -> None:
    """Follow-up of another process on the same event. `notify`: drop a row in the owner's inbox table."""
    params = proc.get("params") or {}
    if params.get("action") != "notify":
        raise NoOp(f"cascade action {params.get('action')!r} not supported")
    table = proc["table"]
    template = ctx.c.query(f"SELECT * FROM {ident(table)} ORDER BY rowid DESC LIMIT 1")
    row: dict[str, Any] = dict(template[0]) if template else {}
    for col, expr in (params.get("owner") or {}).items():
        m = re.fullmatch(r"\{target\.(\w+)\}", str(expr))
        row[col] = parent.get(m.group(1)) if m else expr
    pk = ctx.c.primary_key(table)
    for c in pk:
        row[c] = ctx.new_key(table, c, ctx.rng(f"id:{table}"))
    for c in ctx.c.columns(table):
        if CREATED.search(c.name):
            row[c.name] = ctx.fmt(table, c.name, now)
        elif READ_FLAG.match(c.name):
            row[c.name] = 0
    when_col = (parent_proc.get("target") or {}).get("upcoming") or (parent_proc.get("target") or {}).get("due")
    vars_ = {**ctx.display_names(parent_proc["table"], parent), "entity": singular(parent_proc["table"]),
             "when": _when_label(parent.get(when_col)) if when_col else None}
    spec = dict(proc.get("text") or {})
    event = params.get("event")
    names = ((ctx.world.pack.get("text") or {}).get("templates") or {})
    if event and f"{spec.get('template', 'notification')}_{event}" in names:
        spec["template"] = f"{spec.get('template', 'notification')}_{event}"
    for c in spec.get("columns", []):
        row[c], how = ctx.text.write(spec, table, c, vars_, ctx.rng(f"text:{proc['name']}"))
        out.text[c] = {"source": how, "value": row[c]}
    w.insert(table, row)


EXECUTORS = {"take": take, "cancel": set_values, "advance": set_values, "drift": drift, "expire": expire,
             "arrival": arrival}


def participants(ctx: Context, table: str, cont: dict[str, Any], value: Any, limit: int = 500) -> list[Any]:
    """The people in one conversation/channel: its membership rows, plus anyone the container row itself points at
    (a direct chat that stores its other person as `conversations.contact_id -> users` and has no member rows)."""
    mem = cont.get("membership") or {}
    people: list[Any] = []
    if mem:
        people = [r["k"] for r in ctx.c.query(
            f"SELECT {ident(mem['person'])} AS k FROM {ident(mem['table'])} WHERE {ident(mem['container'])} = "
            f"{lit(value)} LIMIT {int(limit)}")]
    fk = next((f for f in ctx.c.foreign_keys(table) if f.column == cont.get("column")), None)
    if fk is not None and mem.get("person_table"):
        cols = [f.column for f in ctx.c.foreign_keys(fk.ref_table) if f.ref_table == mem["person_table"]]
        if cols:
            row = ctx.c.query(f"SELECT {', '.join(ident(c) for c in cols)} FROM {ident(fk.ref_table)} WHERE "
                              f"{ident(fk.ref_column or 'id')} = {lit(value)} LIMIT 1")
            for c in cols:
                if row and row[0].get(c) is not None and row[0][c] not in people:
                    people.append(row[0][c])
    return people


def addressed(proc: dict[str, Any], ctx: Context, message: dict[str, Any]) -> list[Any]:
    """Who a new message from the agent is addressed to: the other member of a two-person conversation,
    and anyone it mentions. Only people other than the agent. (More than two mentioned = a broadcast, e.g. @channel:
    the engine lets only a couple of them respond.)"""
    p = proc.get("params") or {}
    mine = {str(i) for i in ctx.agent_ids(p.get("author_table"))}
    out: list[Any] = []
    containers = p.get("containers") or ([{"column": p.get("container"), "membership": p.get("membership")}]
                                         if p.get("membership") else [])
    for cont in containers:
        value = message.get(cont.get("column"))
        if not cont.get("membership") or value is None:
            continue
        others = [m for m in participants(ctx, proc["table"], cont, value, limit=3) if str(m) not in mine]
        if len(others) == 1:  # the agent and one other person: a direct message to them
            out += others
    men = p.get("mentions") or {}
    pk = ctx.c.primary_key(proc["table"])
    if men and pk:
        out += [r["k"] for r in ctx.c.query(
            f"SELECT {ident(men['person'])} AS k FROM {ident(men['table'])} WHERE {ident(men['message'])} = "
            f"{lit(message.get(pk[0]))}") if str(r["k"]) not in mine]
    return sorted(set(out), key=str)


def talk(proc: dict[str, Any], ctx: Context, w: Writer, now: dt.datetime, out: Outcome, message: dict[str, Any],
         person: Any, llm: Any, broadcast: bool = False) -> dict[str, Any]:
    """`person` responds to the agent's `message` (reply, react, or nothing), seeing only the conversation they
    belong to (PARE)."""
    p = proc.get("params") or {}
    table, text_col, author = proc["table"], p["text"], p["author"]
    created = p.get("created")
    containers = p.get("containers") or [{"column": p.get("container")}]
    container = next((c["column"] for c in containers if message.get(c["column"]) is not None), None)
    if container is None:
        raise NoOp("the message is in no known conversation")
    order = ident(created) if created else "rowid"
    convo = ctx.c.query(f"SELECT {ident(author)} AS a, {ident(text_col)} AS t FROM {ident(table)} WHERE "
                        f"{ident(container)} = {lit(message.get(container))} ORDER BY {order} DESC, rowid DESC LIMIT 12")
    people = p.get("author_table") or (ctx.world.agent or {}).get("table")
    names = {r["a"]: ctx.display_names_for(people, r["a"]) for r in convo if people}
    names.setdefault(person, ctx.display_names_for(people, person) if people else None)
    label = f"{singular(people or 'person')}-{person}"
    out.actor = label
    w.author = f"world:{label}"
    from .llm import actor_prompt, parse_action

    reacts = p.get("reactions") or {}
    actions = {"reply": 'args {"text": "<your message>"}'}
    if reacts:
        actions["react"] = 'args {"emoji": "<one of: ' + ", ".join(reacts["values"]) + '>"}'
    actions["none"] = "args {} (do nothing)"
    system = actor_prompt(ctx.world, f"{names.get(person) or label}", now, actions,
                          persona="You are a member of this conversation at work.")
    transcript = "\n".join(f"{names.get(r['a']) or r['a']}: {_plain(r['t'])}" for r in reversed(convo))
    who = ("The last message was sent to everyone in this conversation, you included." if broadcast
           else "The last message is addressed to you.")
    user = f"The conversation you are in (oldest first):\n{transcript}\n\n{who}"
    answer = parse_action(llm.client.complete(system, user, purpose=f"talk {proc['name']}"), list(actions))
    out.text["llm"] = {"action": (answer or {}).get("action"), "reason": (answer or {}).get("reason")}
    if not answer or answer["action"] == "none":
        raise NoOp("chose not to respond" if answer else "no valid answer from the LLM: do nothing")
    if answer["action"] == "react":
        return _react(proc, ctx, w, now, out, message, person, str(answer["args"].get("emoji") or ""))
    if not str(answer["args"].get("text") or "").strip():
        raise NoOp("empty reply")
    mine = {str(i) for i in ctx.agent_ids(people)}
    # The reply is shaped like a message *someone else* wrote (an app may mark the agent's own as "outgoing").
    row, same_convo = _reply_template(ctx, table, author, container, message, person, mine)
    for c in ctx.c.primary_key(table):
        row[c] = ctx.new_key(table, c, ctx.rng(f"id:{table}"))
    for c in ctx.c.unique_columns(table) - set(ctx.c.primary_key(table)):
        row[c] = ctx.new_unique(table, c, row.get(c), ctx.rng(f"id:{table}"))
    stamp = row.get(created) if created else None
    for c in ctx.c.columns(table):  # creation times, and columns holding the same instant (timestamp, received_at)
        if (CREATED.search(c.name) or (stamp is not None and c.name != created and row.get(c.name) == stamp)) \
                and parse_time(row.get(c.name)) is not None:
            row[c.name] = ctx.fmt(table, c.name, now)
        elif READ_FLAG.match(c.name):
            row[c.name] = 0
    # Where the reply goes comes from the agent's message: its conversation/channel, thread, workspace. Other links
    # (a quoted message, a file) are not carried over from a template found elsewhere.
    where_cols = {c["column"] for c in containers if c.get("column")}
    required = {c.name for c in ctx.c.columns(table) if c.notnull}
    for fk in ctx.c.foreign_keys(table):
        if fk.column in where_cols or re.search(r"workspace|team|org|tenant|guild|server|space", fk.column, re.I) \
                or (fk.ref_table == table and re.search(r"parent|thread|root", fk.column, re.I)):
            row[fk.column] = message.get(fk.column)
        elif fk.column in required or fk.column == author:
            continue  # a required link keeps the template's value
        elif fk.ref_table == table or not same_convo:
            row[fk.column] = None
    row[author] = person
    row[text_col] = str(answer["args"]["text"]).strip()
    out.text[text_col] = {"source": "llm", "value": row[text_col]}
    w.insert(table, row)
    _bump_container(ctx, w, table, row, container, author, text_col, created, mine)
    return row


def _reply_template(ctx: Context, table: str, author: str, container: str, message: dict[str, Any], person: Any,
                    mine: set[str]) -> tuple[dict[str, Any], bool]:
    """(row, from this conversation?): a plain message by someone other than the agent: the replier's own here,
    else anyone's here, else anyone's in a conversation of the same kind. Of recent ones, the plainest (fewest
    filled columns). Falls back to the agent's message itself."""
    not_mine = f"{ident(author)} NOT IN {in_list(sorted(mine))}" if mine else "1"
    here = f"{ident(container)} = {lit(message.get(container))}"
    for cond, same in ((f"{ident(author)} = {lit(person)} AND {here}", True), (f"{not_mine} AND {here}", True),
                       (f"{not_mine} AND {ident(container)} IS NOT NULL", False)):
        rows = ctx.c.query(f"SELECT {ctx.c.readable(table)} FROM {ident(table)} WHERE {cond} "
                           f"ORDER BY rowid DESC LIMIT 20")
        if rows:
            return dict(min(rows, key=lambda r: sum(v not in (None, "", 0, "[]", "{}") for v in r.values()))), same
    return {k: v for k, v in message.items() if not k.startswith("__")}, True


def _bump_container(ctx: Context, w: Writer, table: str, row: dict[str, Any], container: str, author: str,
                    text_col: str, created: str | None, mine: set[str]) -> None:
    """What an app does when a message arrives: the conversation's `last_message_*` preview columns follow it,
    and its `unread_count` goes up for a message from someone else."""
    fk = next((f for f in ctx.c.foreign_keys(table) if f.column == container), None)
    if fk is None or fk.ref_table not in ctx.c.changelog_tables:
        return
    words = "|".join(sorted({re.escape(singular(table)), re.escape(singular(table).split("_")[-1])}))
    sets: list[str] = []
    for c in ctx.c.columns(fk.ref_table):
        m = re.fullmatch(rf"last_?(?:{words})_?(\w+)", c.name, re.I)
        if not m:
            continue
        suffix = m.group(1).lstrip("_")
        if suffix in row:
            sets.append(f"{ident(c.name)} = {lit(row[suffix])}")
        elif suffix.lower() in ("text", "body", "preview", "content", "snippet"):
            sets.append(f"{ident(c.name)} = {lit(row[text_col])}")
        elif suffix.lower() in ("timestamp", "at", "time", "date") and created:
            sets.append(f"{ident(c.name)} = {lit(row[created])}")
    if any(c.name == "unread_count" for c in ctx.c.columns(fk.ref_table)) and str(row.get(author)) not in mine:
        sets.append('"unread_count" = COALESCE("unread_count", 0) + 1')
    rowids = ctx.c.rowids(fk.ref_table, f"{ident(fk.ref_column or 'id')} = {lit(row.get(container))}")
    if sets and rowids:
        w.run(f"UPDATE {ident(fk.ref_table)} SET {', '.join(sets)} WHERE rowid IN {in_list(rowids)}",
              fk.ref_table, rowids)


def _plain(text: Any) -> str:
    """Readable text from a stored body (rich-text JSON like {"ops": [{"insert": ...}]} included)."""
    import json as _json

    try:
        parts: list[str] = []

        def walk(x: Any) -> None:
            if isinstance(x, str):
                parts.append(x)
            elif isinstance(x, dict):
                if isinstance(x.get("mention"), dict):
                    parts.append("@" + str(x["mention"].get("value", "")))
                else:
                    for v in x.values():
                        walk(v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)

        walk(_json.loads(text))
        return "".join(parts).strip() or str(text)
    except (ValueError, TypeError):
        return str(text)


def _react(proc: dict[str, Any], ctx: Context, w: Writer, now: dt.datetime, out: Outcome, message: dict[str, Any],
           person: Any, emoji: str) -> dict[str, Any]:
    """Put a reaction on the agent's message: a copy of an existing reaction row, re-pointed at this message."""
    spec = (proc.get("params") or {})["reactions"]
    table = spec["table"]
    if emoji not in spec["values"]:
        emoji = spec["values"][0]
    mpk = ctx.c.primary_key(proc["table"])[0]
    if ctx.c.query(f"SELECT 1 AS x FROM {ident(table)} WHERE {ident(spec['message'])} = {lit(message[mpk])} AND "
                   f"{ident(spec['person'])} = {lit(person)} AND {ident(spec['value'])} = {lit(emoji)} LIMIT 1"):
        raise NoOp("already reacted that way")
    sib = ctx.c.query(f"SELECT * FROM {ident(table)} ORDER BY rowid DESC LIMIT 1")
    row: dict[str, Any] = dict(sib[0]) if sib else {}
    fks = {f.column: f.ref_table for f in ctx.c.foreign_keys(table)}
    for c in ctx.c.primary_key(table):
        row[c] = ctx.new_key(table, c, ctx.rng(f"id:{table}"))
    for c in ctx.c.columns(table):
        if CREATED.search(c.name):
            row[c.name] = ctx.fmt(table, c.name, now)
        elif c.name in fks and c.name not in (spec["message"], spec["person"]):
            # other links follow the message (same workspace), or are cleared (no stray file link)
            row[c.name] = message.get(c.name) if c.name in message else None
    row[spec["message"]] = message[mpk]
    row[spec["person"]] = person
    row[spec["value"]] = emoji
    out.text["reaction"] = {"source": "llm", "value": emoji}
    w.insert(table, row)
    return message
