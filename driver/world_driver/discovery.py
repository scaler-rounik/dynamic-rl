"""`wd init`: find the six building blocks in any clone and map them to the eight generic processes.

Inputs are the clone's own surfaces only: its DB (through /api/sql), its OpenAPI, and read-only repo files
(config, clock code, frontend refresh settings, status values assigned in backend code). The output is data
(the `generated:` section of world.yaml). No rule here names a specific clone.
"""

from __future__ import annotations

import datetime as dt
import hashlib
from collections import Counter
import json
import re
from dataclasses import dataclass, field
from typing import Any

from . import repo as repo_mod
from .client import CloneClient, Column
from .registry import CloneEntry
from .sqlutil import ident, lit
from .values import label_pattern, parse_time, time_format

SYSTEM_TABLE = re.compile(r"^(alembic_version|dbchangelog|sqlite_.*|_.*)$|dummy|mock|_fts|fts_|^mcp_", re.I)
ACTOR_TABLE = re.compile(r"(^|_)(users?|members?|patients?|providers?|clients?|customers?|guests?|renters?|"
                         r"riders?|drivers?|people|persons?|contacts?|employees?|doctors?|hosts?|vendors?)$", re.I)
NOT_PEOPLE = re.compile(r"enum|type|variable|setting|role|permission|group", re.I)  # *_members of an enum is not people
PERSON_COLS = {"first_name", "last_name", "full_name", "display_name", "real_name", "email", "username"}
LIFECYCLE_COL = re.compile(r"(^|_)(status|state|stage|phase)$|Status$|^presence|Presence$|presence$", re.I)
RESOURCE_BOOL = re.compile(r"^(is_)?(booked|available|taken|sold|reserved|held|occupied|full|filled|free)$", re.I)
RESOURCE_COUNT = re.compile(r"(^|_)(remaining|capacity|seats_left|spots_left|stock|inventory|units_available|"
                            r"available_units|available_seats|available_count)$", re.I)
QUANTITY_COL = re.compile(r"(^|_)(price|fare|amount|cost|fee|total|balance|rate|rating|score|surge|multiplier|"
                          r"percent|pct)(_|$)", re.I)
COUNTER_COL = re.compile(r"(_count|Count)$")
MONEY_NAME = re.compile(r"^(\w+_)?(price|fare|amount|cost|fee|total)$", re.I)  # a whole money column, not a label
TIME_NAME = re.compile(r"(_at$|At$|_date$|Date$|_time$|Time$|_on$|until$|Until$|expires|xpiration|deadline|^date$|"
                       r"^ts$|_ts$|^postAt$)")
END_COL = re.compile(r"(expire|xpiration|until|deadline|ends?_at|end_time|end_date|valid_to)", re.I)
CREATED_COL = re.compile(r"(created|posted|sent|submitted|published|added|review_date|^ts$|_ts$|^date$)", re.I)
INBOX_TABLE = re.compile(r"notification|activit|alert|inbox|mention", re.I)
OWNER_NAMES = re.compile(r"^(user_id|userId|owner_id|ownerId|member_id|memberId|patient_id|account_id|created_by|"
                         r"author_id|authorId|sender_id|recipient_id|user|owner)$")
GEO_COLS = {"address", "city", "zip", "zipcode", "postal_code", "country", "latitude", "lat", "state_code"}

CANCEL_WORDS = {"cancelled", "canceled", "withdrawn", "void", "voided", "declined", "rejected", "revoked",
                "removed", "archived", "deleted", "closed"}
DONE_WORDS = {"completed", "complete", "done", "finished", "delivered", "resolved", "fulfilled", "paid", "settled",
              "approved", "arrived", "ended"}
START_WORDS = {"upcoming", "pending", "open", "active", "scheduled", "new", "draft", "requested", "booked",
               "confirmed", "in_progress", "processing", "queued", "submitted", "accepted", "due", "unpaid"}
PRESENCE_WORDS = {"online", "away", "offline", "active", "busy", "dnd", "idle", "available"}

CATEGORY_WORDS = {
    "health": ["patient", "provider", "appointment", "insurance", "doctor", "clinic", "specialt", "visit"],
    "chat": ["message", "channel", "conversation", "reaction", "thread", "mention", "huddle", "dm"],
    "ticketing": ["seat", "showtime", "ticket", "theater", "movie", "concert", "venue"],
    "mobility": ["ride", "trip", "driver", "rider", "vehicle", "fare", "eats"],
    "travel": ["hotel", "room", "property", "flight", "stay", "reservation", "booking"],
    "finance": ["trade", "position", "quote", "portfolio", "brokerage", "holding", "security", "order"],
    "payables": ["bill", "invoice", "vendor", "payment", "payable", "approval"],
}

NUMERIC = ("INT", "REAL", "FLOA", "DOUB", "NUME", "DECI")
TEXTUAL = ("CHAR", "TEXT", "CLOB", "STRING", "")
ENABLE_AT = 0.6


def _is_numeric(c: Column) -> bool:
    return any(c.type.startswith(t) for t in NUMERIC) and "BOOL" not in c.type


def _is_text(c: Column) -> bool:
    return any(t in c.type for t in TEXTUAL[:-1]) or c.type == ""


def _is_bool(c: Column) -> bool:
    return "BOOL" in c.type


def _singular(name: str) -> str:
    parts = name.split("_")
    # patient_users -> patient, team_members -> team: the qualifier names the person better than "user".
    base = parts[-2] if len(parts) > 1 and parts[-1] in ("users", "members", "profiles", "accounts") else parts[-1]
    return base[:-3] + "y" if base.endswith("ies") else base[:-1] if base.endswith("s") else base


@dataclass
class TableFacts:
    name: str
    rows: int
    columns: list[Column]
    pk: list[str]
    fks: dict[str, str]  # column -> referenced table
    tracked: bool
    owner_cols: list[str] = field(default_factory=list)
    owner_refs: dict[str, str] = field(default_factory=dict)  # owner column -> the people table it points at
    actor_cols: dict[str, str] = field(default_factory=dict)  # column -> actor table (not the agent's)
    time_cols: list[str] = field(default_factory=list)
    is_actor: bool = False
    agent_only: bool = False  # every row belongs to the agent (e.g. a single user's appointments)

    @property
    def owned(self) -> bool:
        """The agent's own table: other people never add or change its rows (except a linked counterparty)."""
        return self.agent_only


class Discovery:
    def __init__(self, entry: CloneEntry, client: CloneClient):
        self.entry = entry
        self.c = client
        self.repo = entry.repo_path
        self.facts: dict[str, TableFacts] = {}
        self.notes: list[str] = []
        self.skipped: list[dict[str, str]] = []
        self.agent_ids: dict[str, list[Any]] = {}  # people table -> the agent's row ids there

    # ── step 1: tables ─────────────────────────────────────────────────────
    def scan_tables(self) -> None:
        tracked = self.c.changelog_tables
        for t in self.c.tables:
            if SYSTEM_TABLE.search(t):
                continue
            cols = self.c.columns(t)
            facts = TableFacts(t, self.c.row_count(t), cols, self.c.primary_key(t),
                               {f.column: f.ref_table for f in self.c.foreign_keys(t)}, t in tracked)
            names = {c.name for c in cols}
            # People: named like it, or carrying person columns (an email, or first/last name), not just a "name".
            facts.is_actor = (bool(ACTOR_TABLE.search(t)) or (
                len(names & PERSON_COLS) >= 2 and bool(names & {"email", "first_name", "last_name", "username"}))) \
                and not NOT_PEOPLE.search(t)
            facts.time_cols = [c.name for c in cols if c.type.startswith(("DATE", "TIME")) or TIME_NAME.search(c.name)]
            self.facts[t] = facts
            if not facts.tracked:
                self.skipped.append({"table": t, "reason": "no change-log triggers: driver writes could not be undone"})
            elif any(c.type in ("BLOB", "BYTEA") or "BINARY" in c.type for c in cols):
                facts.tracked = False
                self.skipped.append({"table": t, "reason": "has BLOB columns: the change log cannot restore them and "
                                                           "/api/sql cannot return them, so writes could not be undone"})

    # ── step 2: the agent and the other actors ─────────────────────────────
    def find_agent(self) -> dict[str, Any] | None:
        uid = self.entry.agent_user_id if self.entry.agent_user_id is not None else repo_mod.login_user_id(self.repo)
        if uid is None:
            self.notes.append("no login user in clones.yaml or config.yaml: no agent identity")
            return None
        actor_tables = sorted((f for f in self.facts.values() if f.is_actor),
                              key=lambda f: (0 if "user" in f.name else 1, f.rows))
        for f in actor_tables:
            if len(f.pk) != 1:
                continue
            for col in [f.pk[0], "external_id", "uuid", "uid", "username", "slug", "email"]:
                if col not in {c.name for c in f.columns}:
                    continue
                rows = self.c.query(f"SELECT {ident(f.pk[0])} AS k FROM {ident(f.name)} "
                                    f"WHERE CAST({ident(col)} AS TEXT) = {lit(str(uid))} LIMIT 1")
                if rows:
                    return {"table": f.name, "key": f.pk[0], "id": rows[0]["k"],
                            "source": f"login user {uid!r} matched {f.name}.{col}"}
        self.notes.append(f"login user {uid!r} from config not found in any people-like table; "
                          f"asking the clone's identity endpoint")
        return self._agent_from_api(actor_tables)

    def _agent_from_api(self, actor_tables: list[TableFacts]) -> dict[str, Any] | None:
        """The signed-in user as the clone itself reports it (a GET .../me endpoint), matched to a people table."""
        spec = self.c.get("/api/openapi.json").json()
        paths = [p for p, ops in spec.get("paths", {}).items() if "get" in ops and "{" not in p
                 and re.search(r"/(me|session|whoami|current[-_]?user)$", p)]
        for path in sorted(paths, key=len):
            try:
                body = self.c.get(path).json()
            except Exception:
                continue
            if not isinstance(body, dict):
                continue
            ident_value = body.get("id") or body.get("user_id") or body.get("userId") or (body.get("user") or {}).get("id")
            for f in actor_tables:
                if ident_value is None or len(f.pk) != 1:
                    continue
                rows = self.c.query(f"SELECT {ident(f.pk[0])} AS k FROM {ident(f.name)} "
                                    f"WHERE CAST({ident(f.pk[0])} AS TEXT) = {lit(str(ident_value))} LIMIT 1")
                if rows:
                    return {"table": f.name, "key": f.pk[0], "id": rows[0]["k"],
                            "source": f"GET {path} returned id {ident_value!r}, matched {f.name}.{f.pk[0]}"}
        self.notes.append("no identity endpoint matched a people table: no agent identity")
        return None

    def find_aliases(self, agent: dict[str, Any] | None) -> None:
        """People tables keyed to the agent's row (members.userId -> users.id): those rows are the agent too."""
        if not agent:
            return
        aliases = []
        referenced = {ref for f in self.facts.values() for ref in f.fks.values()}
        for f in self.facts.values():
            # An alias table stands for people (other tables point at it: messages.memberId -> members);
            # a membership link table (conversation_members) is pointed at by nothing.
            if not f.is_actor or f.name == agent["table"] or len(f.pk) != 1 or f.name not in referenced:
                continue
            for col, ref in f.fks.items():
                if ref == agent["table"]:
                    ids = [r["k"] for r in self.c.query(f"SELECT {ident(f.pk[0])} AS k FROM {ident(f.name)} "
                                                       f"WHERE {ident(col)} = {lit(agent['id'])} LIMIT 50")]
                    if ids:
                        aliases.append({"table": f.name, "key": f.pk[0], "ids": ids, "via": col})
        agent["aliases"] = aliases
        self.agent_ids = {agent["table"]: [agent["id"]], **{a["table"]: a["ids"] for a in aliases}}

    def link_owners(self, agent: dict[str, Any] | None) -> None:
        """Owner columns point at the agent's row, or at one of its alias rows (members of a users row)."""
        agent_table = agent["table"] if agent else None
        people = set(self.agent_ids) if agent else set()
        for f in self.facts.values():
            for c in f.columns:
                ref = f.fks.get(c.name)
                if ref and ref in people and f.name not in people:
                    f.owner_cols.append(c.name)
                    f.owner_refs[c.name] = ref
                elif ref and ref in self.facts and self.facts[ref].is_actor:
                    f.actor_cols[c.name] = ref
                elif agent and not ref and OWNER_NAMES.match(c.name) and f.name != agent_table:
                    hit = self.c.query(f"SELECT 1 AS x FROM {ident(f.name)} WHERE {ident(c.name)} = "
                                       f"{lit(agent['id'])} LIMIT 1")
                    if hit:
                        f.owner_cols.append(c.name)
                        f.owner_refs[c.name] = agent_table
            if f.owner_cols and agent:
                col = f.owner_cols[0]
                ids = self.agent_ids.get(f.owner_refs.get(col), [agent["id"]])
                other = self.c.query(f"SELECT 1 AS x FROM {ident(f.name)} WHERE {ident(col)} IS NULL OR "
                                     f"{ident(col)} NOT IN ({', '.join(lit(i) for i in ids)}) LIMIT 1")
                f.agent_only = not other

    def actor_sources(self, agent: dict[str, Any] | None) -> list[dict[str, Any]]:
        out = []
        for f in self.facts.values():
            if not f.is_actor or f.owned or len(f.pk) != 1:
                continue  # an agent-owned link table (saved_providers, care_team_members) is not people
            where = None
            count = f.rows
            if agent and f.name in self.agent_ids:
                where = f"{ident(f.pk[0])} NOT IN ({', '.join(lit(i) for i in self.agent_ids[f.name])})"
                count = int(self.c.scalar(f"SELECT count(*) FROM {ident(f.name)} WHERE {where}") or 0)
            if count == 0:
                continue
            name_col = next((c for c in ("display_name", "full_name", "real_name", "name", "first_name", "username")
                             if c in {x.name for x in f.columns}), None)
            out.append({"table": f.name, "key": f.pk[0], "name": name_col, "count": count, "where": where,
                        "synthetic": False})
        if agent and not any(a["table"] == agent["table"] for a in out):
            out.append({"table": agent["table"], "key": agent["key"], "name": None, "count": 0, "where": None,
                        "synthetic": True})
            self.notes.append(f"{agent['table']} holds only the agent: other {agent['table']} exist only as "
                              f"labels (world:{_singular(agent['table'])}-<n>), never as rows")
        return out

    # ── step 3: building blocks ────────────────────────────────────────────
    def blocks(self) -> dict[str, list[dict[str, Any]]]:
        b: dict[str, list[dict[str, Any]]] = {k: [] for k in
                                              ("entity", "resource", "lifecycle", "quantity", "time_window", "actor")}
        for f in self.facts.values():
            b["entity"].append({"table": f.name, "rows": f.rows, "owned_by_agent": f.owned, "tracked": f.tracked})
            if f.is_actor and not f.owned:
                b["actor"].append({"table": f.name, "rows": f.rows})
            names = {c.name for c in f.columns}
            for c in f.columns:
                if c.name in f.pk or c.name in f.fks:
                    continue
                if _is_bool(c) and RESOURCE_BOOL.match(c.name):
                    taken = 0 if re.search(r"available|free", c.name, re.I) else 1
                    b["resource"].append({"table": f.name, "column": c.name, "kind": "flag",
                                          "free": 1 - taken, "taken": taken})
                elif _is_numeric(c) and RESOURCE_COUNT.search(c.name):
                    b["resource"].append({"table": f.name, "column": c.name, "kind": "count"})
                elif _is_text(c) and LIFECYCLE_COL.search(c.name):
                    if c.name.lower() == "state" and names & GEO_COLS:
                        continue
                    values = [v for v, _ in self.c.distinct_values(f.name, c.name)]
                    if len(values) > 20 or (values and all(isinstance(v, str) and re.fullmatch(r"[A-Z]{2}", v)
                                                           for v in values)):
                        continue
                    code = sorted(repo_mod.assigned_values(self.repo, c.name, f.name))
                    b["lifecycle"].append({"table": f.name, "column": c.name,
                                           "values": sorted({str(v) for v in values if v is not None}),
                                           "code_values": code})
                elif _is_numeric(c) and (QUANTITY_COL.search(c.name) or COUNTER_COL.search(c.name)):
                    b["quantity"].append({"table": f.name, "column": c.name,
                                          "counter": bool(COUNTER_COL.search(c.name))})
                elif _is_text(c) and MONEY_NAME.search(c.name) and self._money_text(f.name, c.name):
                    # a price kept as text ("$20.94"): Uber's ride fares, priced relative to these seed fares
                    b["quantity"].append({"table": f.name, "column": c.name, "counter": False, "money_text": True})
                if c.name in f.time_cols:
                    b["time_window"].append({"table": f.name, "column": c.name,
                                             "end": bool(END_COL.search(c.name))})
        return b

    def transitions(self, table: str, column: str) -> list[list[str]]:
        """old -> new pairs seen in the change log (empty on a freshly started clone: the log is cleared at start)."""
        rows = self.c.query(
            f"SELECT DISTINCT json_extract(details, '$.old_values.{column}') AS a, "
            f"json_extract(details, '$.new_values.{column}') AS b FROM dbchangelog "
            f"WHERE json_extract(details, '$.table') = {lit(table)} AND json_extract(details, '$.operation') = 'UPDATE' "
            f"AND a IS NOT b LIMIT 50") if self.c.has_changelog() else []
        return [[r["a"], r["b"]] for r in rows if r["a"] is not None and r["b"] is not None]

    # ── step 4: processes ──────────────────────────────────────────────────
    def processes(self, blocks: dict[str, list[dict[str, Any]]], agent: dict[str, Any] | None,
                  actors: list[dict[str, Any]]) -> list[dict[str, Any]]:
        procs: list[dict[str, Any]] = []
        inbox = self._inbox(agent)
        # "Someone else like the agent": another row of the agent's table, or a label when there is none.
        agent_table = (agent or {}).get("table")
        refs = Counter(r for f in self.facts.values() for r in f.owner_refs.values())
        if refs:
            agent_table = refs.most_common(1)[0][0]  # e.g. members, when messages and mentions point there
        peers = next((a for a in actors if a["table"] == agent_table), None)
        default_actor = ({"synthetic": _singular(agent_table)} if peers and peers["synthetic"] else
                         {"table": agent_table, "others": True} if peers else {"synthetic": "person"})

        def add(p: dict[str, Any]) -> dict[str, Any]:
            p.setdefault("enabled", p.get("confidence", 0) >= ENABLE_AT)
            procs.append(p)
            return p

        for r in blocks["resource"]:
            f = self.facts[r["table"]]
            if f.owned or not f.tracked:
                continue
            order = self._time_order(f)
            if r["kind"] == "flag":
                where = self._and(f"{ident(r['column'])} = {r['free']}", self._not_agents(f, agent))
                params = {"set": {r["column"]: r["taken"]}}
            else:
                where = self._and(f"{ident(r['column'])} > 0", self._not_agents(f, agent))
                params = {"decrement": r["column"]}
            upcoming = order[0] if order and order[0] not in f.pk else None
            add({"name": f"take:{f.name}.{r['column']}", "kind": "take", "table": f.name, "column": r["column"],
                 "confidence": 0.85 if r["kind"] == "flag" else 0.7,
                 "reason": f"{r['column']} marks a limited thing; someone else uses one up",
                 "actor": default_actor,
                 "target": {"where": where, "upcoming": upcoming, "order": order},
                 "params": params})

        for lc in blocks["lifecycle"]:
            f = self.facts[lc["table"]]
            if not f.tracked:
                continue
            values = set(lc["values"]) | set(lc["code_values"])
            lower = {v.lower(): v for v in values}
            cancel = sorted(v for k, v in lower.items() if k in CANCEL_WORDS)
            done = sorted(v for k, v in lower.items() if k in DONE_WORDS)
            start = sorted(v for k, v in lower.items() if k in START_WORDS)
            counterparty = next(iter(f.actor_cols), None)
            if f.owned and not counterparty:
                self.skipped.append({"table": f.name, "reason": f"{lc['column']} is the agent's own state and no one "
                                                                f"else is linked to the row"})
                continue
            actor = ({"column": counterparty, "table": f.actor_cols[counterparty]} if counterparty
                     else self._actor_for(f, default_actor))
            learned = self.transitions(f.name, lc["column"])
            when_col = next((c for c in f.time_cols if not END_COL.search(c) and not CREATED_COL.search(c)
                             and self._has_future(f, c)), None)
            # The value the code itself writes wins (e.g. "canceled" over a seed-only "cancelled").
            preferred_cancel = next((v for v in cancel if v in lc["code_values"]), cancel[0] if cancel else None)
            if start and preferred_cancel:
                p = add({"name": f"cancel:{f.name}.{lc['column']}", "kind": "cancel", "table": f.name,
                         "column": lc["column"], "actor": actor,
                         "confidence": 0.7 if counterparty else 0.5,
                         "reason": f"{', '.join(start)} -> {preferred_cancel}"
                                   + (f", done by the linked {f.actor_cols[counterparty]}" if counterparty else ""),
                         "target": {"where": f"{ident(lc['column'])} IN ({', '.join(lit(v) for v in start)})",
                                    "upcoming": when_col, "order": [c for c in [when_col] if c] + f.pk},
                         "params": {"set": {lc["column"]: preferred_cancel}}})
                if f.owned and inbox:
                    add(self._notify(p, f, inbox, "cancel"))
            if start and done and when_col:
                p = add({"name": f"advance:{f.name}.{lc['column']}", "kind": "advance", "table": f.name,
                         "column": lc["column"], "actor": actor, "confidence": 0.6,
                         "reason": f"{', '.join(start)} -> {done[0]} once {when_col} has passed",
                         "target": {"where": f"{ident(lc['column'])} IN ({', '.join(lit(v) for v in start)})",
                                    "due": when_col, "order": [when_col] + f.pk},
                         "params": {"set": {lc["column"]: done[0]}}})
            presence = sorted(v for k, v in lower.items() if k in PRESENCE_WORDS)
            if len(presence) >= 2 and not f.owned:
                add({"name": f"advance:{f.name}.{lc['column']}", "kind": "advance", "table": f.name,
                     "column": lc["column"], "actor": {"self": True}, "confidence": 0.75,
                     "reason": f"presence-like values {presence}: people come and go",
                     "target": {"where": self._and(self._not_agent(f, agent), self._not_agents(f, agent)),
                                "order": f.pk},
                     "params": {"cycle": presence}})
            elif learned and not f.owned and not (start and (cancel or done)):
                add({"name": f"advance:{f.name}.{lc['column']}", "kind": "advance", "table": f.name,
                     "column": lc["column"], "actor": actor, "confidence": 0.55,
                     "reason": "transitions seen in the change log", "target": {"order": f.pk},
                     "params": {"transitions": learned}})

        for q in blocks["quantity"]:
            f = self.facts[q["table"]]
            if f.owned or not f.tracked or q["counter"] or f.is_actor and f.name == (agent or {}).get("table"):
                continue
            if self._growing(f):
                continue  # people's own posts (reviews, messages): their numbers are not market noise
            vals = self.c.distinct_values(f.name, q["column"], limit=5)
            if len(vals) < 2:
                continue
            add({"name": f"drift:{f.name}.{q['column']}", "kind": "drift", "table": f.name, "column": q["column"],
                 "confidence": 0.55 if re.search(r"price|fare|surge|multiplier|rate", q["column"], re.I) else 0.4,
                 "reason": f"{q['column']} is a number that moves over time", "actor": {"synthetic": "market"},
                 "target": {"where": self._not_agents(f, agent), "order": f.pk},
                 "params": {"money_text": True} if q.get("money_text") else {"integer": isinstance(vals[0][0], int)}})

        for tw in blocks["time_window"]:
            f = self.facts[tw["table"]]
            if not tw["end"] or not f.tracked:
                continue
            add({"name": f"expire:{f.name}.{tw['column']}", "kind": "expire", "table": f.name, "column": tw["column"],
                 "confidence": 0.65, "reason": f"{tw['column']} is a stored end time; when the world's clock passes "
                                               f"it, the row must read as expired",
                 "actor": {"synthetic": "clock"},
                 "target": {"due": tw["column"], "where": self._not_agents(f, agent),
                            "order": [tw["column"]] + f.pk},
                 "params": {}})

        for f in self.facts.values():
            created = self._growing(f)
            if not created:
                continue
            text_cols = self._text_columns(f)
            # Who writes a new row: another person in the author/owner column, else an author-name text column.
            name_col = next((c.name for c in f.columns
                             if c.name.lower() in ("author", "author_name", "reviewer", "user_name", "username")), None)
            if f.owner_cols and default_actor.get("others"):
                actor = {"column": f.owner_cols[0], "table": f.owner_refs[f.owner_cols[0]], "others": True}
            elif f.owner_cols:
                self.skipped.append({"table": f.name, "reason": "new rows would need another person row in "
                                                                f"{agent_table}, and there is none"})
                continue
            elif name_col:
                actor = {"synthetic": _singular(f.name).split("_")[-1] + "er", "name_column": name_col}
            else:
                actor = {"synthetic": "person"}
            add({"name": f"arrival:{f.name}", "kind": "arrival", "table": f.name,
                 "confidence": 0.7 if text_cols or actor.get("others") else 0.5,
                 "reason": f"growing table ({f.rows} rows, {created}); new rows come from other people",
                 "actor": actor,
                 "target": {"order": [created] + f.pk},
                 "text": {"source": "seed_reuse", "columns": text_cols},
                 "params": {"mode": "sibling", "created": created}})
        self._bundle_children(procs)
        procs.extend(self._talk(agent))
        for proc in procs:  # where the agent can see a new row: containers they are a member of
            if proc["kind"] == "arrival":
                conts = self._containers(self.facts[proc["table"]]) if agent else []
                if conts:
                    proc.setdefault("params", {})["containers"] = conts
        return procs

    def _containers(self, f: TableFacts) -> list[dict[str, Any]]:
        """Foreign keys of `f` to a conversation-like table that has a membership table (channel -> channel_members)."""
        out = []
        for col, ref in f.fks.items():
            if col in f.owner_cols or ref == f.name or (ref in self.facts and self.facts[ref].is_actor):
                continue

            def score(m: TableFacts) -> float:
                word = _singular(ref).lower()
                return ((2 if m.name.lower().startswith(word) else 0)
                        + (1 if re.search(r"member|participant", m.name, re.I) else 0) - len(m.columns) / 100)

            cands = [m for m in self.facts.values() if m.name not in (f.name, ref) and m.owner_cols
                     and any(r == ref and c not in m.owner_cols for c, r in m.fks.items())]
            member = max(cands, key=score) if cands else None
            if member and score(member) >= 1:
                out.append({"column": col, "membership": {
                    "table": member.name, "container": next(c for c, r in member.fks.items() if r == ref),
                    "person": member.owner_cols[0], "person_table": member.owner_refs[member.owner_cols[0]]}})
        return out

    def _bundle_children(self, procs: list[dict[str, Any]]) -> None:
        """Rows written at the same moment as their parent (a message's mentions and activity notifications) are
        side effects: an arrival copies them along with the new parent. A child table stops arriving on its own
        only when most of its own rows are such side effects (mentions: yes; messages with a file: no)."""
        arrivals = {p["table"]: p for p in procs if p["kind"] == "arrival"}
        side: dict[str, set[Any]] = {}
        sample: dict[str, int] = {}
        for table, parent in arrivals.items():
            pf = self.facts[table]
            p_created = (parent.get("params") or {}).get("created")
            if len(pf.pk) != 1 or not p_created:
                continue
            children = []
            for cf in self.facts.values():
                c_created = next((c for c in cf.time_cols if CREATED_COL.search(c)), None)
                if cf.name == table or not cf.tracked or not c_created:
                    continue
                for col, ref in cf.fks.items():
                    if ref != table:
                        continue
                    rows = self.c.query(
                        f"SELECT c.rowid AS r, abs(strftime('%s', c.{ident(c_created)}) - strftime('%s', "
                        f"p.{ident(p_created)})) <= 5 AS same FROM (SELECT rowid, * FROM {ident(cf.name)} "
                        f"ORDER BY rowid DESC LIMIT 500) c JOIN {ident(table)} p ON p.{ident(pf.pk[0])} = c.{ident(col)}")
                    same = [r["r"] for r in rows if r["same"]]
                    if len(rows) >= 3 and len(same) >= 0.8 * len(rows):
                        children.append({"table": cf.name, "fk": col, "created": c_created})
                        side.setdefault(cf.name, set()).update(same)
                        sample.setdefault(cf.name, min(cf.rows, 500))
            if children:
                parent.setdefault("params", {})["children"] = children
                parent["reason"] += f"; copies the {', '.join(c['table'] for c in children)} written with it"
        for name, rowids in side.items():
            if name in arrivals and sample[name] and len(rowids) >= 0.8 * sample[name]:
                arrivals[name]["enabled"] = False
                arrivals[name]["reason"] += "; off: its rows are written together with a parent row (copied with it)"

    def _talk(self, agent: dict[str, Any] | None) -> list[dict[str, Any]]:
        """talk: people answer the agent's messages. Needs a message table (author + free text) with one or more
        containers (channel, conversation) that have a membership table; a mentions table is optional.
        Exists only when an LLM is configured."""
        from .llm import load_config

        if not agent:
            return []
        llm_on = load_config() is not None
        out = []
        for f in self.facts.values():
            if not f.owner_cols or f.agent_only or not f.tracked:
                continue
            text = next((c.name for c in f.columns if re.search(r"^(text|body|message|content)$", c.name, re.I)), None)
            if not text:
                continue
            created = next((c for c in f.time_cols if CREATED_COL.search(c)), None)
            containers = self._containers(f)
            if not containers:
                continue
            def mention_score(n: TableFacts) -> float:
                """A mentions table is named for mentions; otherwise the slimmest table that points at a message
                and a person (activity feeds also point at messages, but are not who a message addresses)."""
                return (3 if re.search(r"mention", n.name, re.I) else 0) - len(n.columns) / 100

            mcands = [n for n in self.facts.values() if f.name in n.fks.values() and n.owner_cols
                      and n.name not in [f.name] + [c["membership"]["table"] for c in containers]]
            mentions = max(mcands, key=mention_score) if mcands else None
            if mentions and mention_score(mentions) < 2:
                mentions = None  # no table clearly about mentions: address by DM only
            params: dict[str, Any] = {"author": f.owner_cols[0], "author_table": f.owner_refs[f.owner_cols[0]],
                                      "text": text, "created": created, "containers": containers}
            reacts = self._reactions(f)
            if reacts:
                params["reactions"] = reacts
            if mentions:
                links = [c for c, r in mentions.fks.items() if r == f.name]
                direct = [c for c in links if not re.search(r"parent|thread|root", c, re.I)]  # messageId, not parentMessageId
                people = [c for c in mentions.owner_cols if re.search(r"mention|target|recipient|user|member", c, re.I)
                          and not re.search(r"_by$|By$|author|actor|sender", c)]
                params["mentions"] = {"table": mentions.name, "message": (direct or links)[0],
                                      "person": (people or mentions.owner_cols)[0]}
            out.append({"name": f"talk:{f.name}", "kind": "talk", "table": f.name, "enabled": llm_on,
                        "_rank": (bool(mentions), f.rows),
                        "confidence": 0.6, "params": params,
                        "actor": {"table": params["author_table"], "others": True},
                        "reason": ("people answer the agent's direct messages and mentions after a short delay"
                                   + ("" if llm_on else "; off: no LLM configured (llm.yaml + key in .env)"))})
        out.sort(key=lambda p: p.pop("_rank"), reverse=True)  # one talk process: the main message table
        return out[:1]

    def _reactions(self, f: TableFacts) -> dict[str, Any] | None:
        """A table of short markers people put on a message (emoji reactions): FK to the message table, a person,
        and a short low-variety value column. The values people use most become the choices for `react`."""
        for r in sorted(self.facts.values(), key=lambda x: x.name):
            if r.name == f.name or not r.owner_cols or not r.tracked:
                continue
            fk = next((c for c, ref in r.fks.items() if ref == f.name), None)
            value = next((c.name for c in r.columns if c.name.lower() in ("value", "emoji", "reaction", "name", "code")
                          and _is_text(c)), None)
            if not fk or not value or self._text_columns(r):
                continue
            top = self.c.query(f"SELECT {ident(value)} AS v, count(*) AS n FROM {ident(r.name)} WHERE {ident(value)} IS NOT "
                               f"NULL GROUP BY 1 ORDER BY n DESC, v LIMIT 12")
            values = [t["v"] for t in top if isinstance(t["v"], str) and len(t["v"]) <= 40 and "\\" not in t["v"]]
            if len(values) >= 2:
                return {"table": r.name, "message": fk, "person": r.owner_cols[0], "value": value, "values": values}
        return None

    def _money_text(self, table: str, column: str) -> bool:
        """Every sampled value of a text column is a money amount ("$20.94")."""
        from .values import parse_money_text

        vals = [v for v, _ in self.c.distinct_values(table, column, limit=8) if v not in (None, "")]
        return len(vals) >= 2 and all(parse_money_text(v) is not None for v in vals)

    def _growing(self, f: TableFacts) -> str | None:
        """The created-at column of a table that grows with other people's posts, else None."""
        created = next((c for c in f.time_cols if CREATED_COL.search(c)), None)
        if not f.tracked or f.owned or f.is_actor or f.rows < 5:
            return None
        return created

    def _inbox(self, agent: dict[str, Any] | None) -> TableFacts | None:
        if not agent:
            return None
        cands = [f for f in self.facts.values() if f.owned and f.tracked and INBOX_TABLE.search(f.name)
                 and self._text_columns(f, min_len=1)]
        return sorted(cands, key=lambda f: len(f.name))[0] if cands else None

    def _notify(self, parent: dict[str, Any], f: TableFacts, inbox: TableFacts, why: str) -> dict[str, Any]:
        owner = f.owner_cols[0]
        return {"name": f"cascade:{inbox.name}<-{parent['name']}", "kind": "cascade", "table": inbox.name,
                "follows": parent["name"], "confidence": 0.65,
                "reason": f"when the world changes the agent's {f.name} row, the agent hears about it in {inbox.name}",
                "actor": parent["actor"],
                "params": {"action": "notify", "owner": {inbox.owner_cols[0]: f"{{target.{owner}}}"},
                           "event": why},
                "text": {"source": "template", "template": "notification",
                         "columns": self._text_columns(inbox, min_len=1)[:1]}}

    def _actor_for(self, f: TableFacts, default: dict[str, Any]) -> dict[str, Any]:
        col = next(iter(f.actor_cols), None)
        return {"column": col, "table": f.actor_cols[col]} if col else default

    def _not_agents(self, f: TableFacts, agent: dict[str, Any] | None) -> str | None:
        """Leave the agent's own rows alone in a shared table."""
        if not agent or not f.owner_cols:
            return None
        parts = []
        for c in f.owner_cols:
            ids = self.agent_ids.get(f.owner_refs.get(c), [agent["id"]])
            parts.append(f"({ident(c)} IS NULL OR {ident(c)} NOT IN ({', '.join(lit(i) for i in ids)}))")
        return " AND ".join(parts)

    @staticmethod
    def _and(*conds: str | None) -> str | None:
        parts = [c for c in conds if c]
        return " AND ".join(f"({c})" for c in parts) if parts else None

    def _not_agent(self, f: TableFacts, agent: dict[str, Any] | None) -> str | None:
        if agent and f.name in self.agent_ids and len(f.pk) == 1:
            return f"{ident(f.pk[0])} NOT IN ({', '.join(lit(i) for i in self.agent_ids[f.name])})"
        return None

    def _time_order(self, f: TableFacts) -> list[str]:
        """Order targets soonest first: future date/datetime columns, then time-of-day columns, then the key."""
        dates = [c for c in f.time_cols if not CREATED_COL.search(c) and self._has_future(f, c)]
        times = [c.name for c in f.columns if c.type == "TIME" and c.name not in dates]
        return dates[:1] + (times[:1] if dates else []) + f.pk

    def _has_future(self, f: TableFacts, col: str) -> bool:
        """Does this time column hold values after the clone's own now (a schedule), not only past stamps?"""
        from .clock import clone_now
        from .values import format_time, time_format

        sample = self.c.scalar(f"SELECT {ident(col)} FROM {ident(f.name)} WHERE {ident(col)} IS NOT NULL LIMIT 1")
        fmt = time_format(sample)
        if fmt is None or fmt.startswith("%H"):
            return False
        now = format_time(clone_now(repo_mod.clock(self.repo), self.entry), fmt)
        return bool(self.c.query(f"SELECT 1 AS x FROM {ident(f.name)} WHERE {ident(col)} > {lit(now)} LIMIT 1"))

    def _text_columns(self, f: TableFacts, min_len: int = 25) -> list[str]:
        """Columns people write prose in: long values with spaces (or named body/text/...), never keys or ids."""
        out = []
        unique = self.c.unique_columns(f.name) | {c for g in self.c.unique_groups(f.name) for c in g}
        for c in f.columns:
            if c.name in f.pk or c.name in f.fks or not _is_text(c) or c.name in f.time_cols or c.name in unique:
                continue
            col = ident(c.name)
            shape = self.c.query(
                f"SELECT avg(instr(v, ' ') > 0) AS spaced, avg(instr(v, '/') > 0) AS slashed, "
                f"avg(substr(ltrim(v), 1, 1) IN ('{{', '[')) AS jsonish FROM (SELECT {col} AS v FROM {ident(f.name)} "
                f"WHERE {col} IS NOT NULL ORDER BY rowid DESC LIMIT 200)")[0]
            named = re.search(r"^(text|body|message|content|comment|description|note|review)$", c.name, re.I)
            prose = (shape["spaced"] or 0) >= 0.5 and (shape["slashed"] or 0) < 0.3 and (shape["jsonish"] or 0) < 0.3
            if not named and not prose:
                continue  # ids, paths, codes, slugs, JSON: not prose
            avg = self.c.scalar(f"SELECT avg(length({ident(c.name)})) FROM (SELECT {ident(c.name)} FROM "
                                f"{ident(f.name)} ORDER BY rowid DESC LIMIT 200)")
            free_text = re.search(r"^(text|body|message|content|comment|description|note|review)$", c.name, re.I)
            if avg and (float(avg) >= min_len or free_text):
                out.append(c.name)
        return out

    # ── step 5: fingerprint, category, clock, refresh ──────────────────────
    def fingerprint(self) -> dict[str, str]:
        spec = self.c.get("/api/openapi.json").json()
        norm = json.dumps({"paths": spec.get("paths", {}), "components": spec.get("components", {})},
                          sort_keys=True, separators=(",", ":"))
        tables = "\n".join(f"{t}.{c.name}:{c.type}" for t in sorted(self.c.tables) for c in self.c.columns(t))
        o, s = hashlib.sha256(norm.encode()).hexdigest(), hashlib.sha256(tables.encode()).hexdigest()
        return {"openapi": o, "tables": s, "combined": hashlib.sha256((o + s).encode()).hexdigest()}

    def category(self) -> tuple[str, str]:
        if self.entry.pack:
            return self.entry.pack, "set in clones.yaml"
        spec = self.c.get("/api/openapi.json").json()
        words = " ".join(list(self.facts) + list(spec.get("paths", {}))).lower()
        scores = {k: sum(words.count(w) for w in ws) for k, ws in CATEGORY_WORDS.items()}
        best = max(scores, key=lambda k: scores[k])
        ranked = sorted(scores.values(), reverse=True)
        clear = scores[best] >= 5 and scores[best] >= 1.5 * (ranked[1] if len(ranked) > 1 else 0)
        return (best if clear else "generic"), f"vocabulary scores {scores}" + ("" if clear else " (no clear winner)")

    def run(self) -> dict[str, Any]:
        self.scan_tables()
        agent = self.find_agent()
        self.find_aliases(agent)
        self.link_owners(agent)
        actors = self.actor_sources(agent)
        blocks = self.blocks()
        category, why = self.category()
        refresh = repo_mod.refresh_mode(self.repo)
        procs = self.processes(blocks, agent, actors)
        return {
            "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "fingerprint": self.fingerprint()["combined"],
            "category": category, "category_reason": why,
            "agent": agent, "clock": repo_mod.clock(self.repo),
            "refresh": refresh["mode"], "refresh_reason": refresh["reason"],
            "actors": actors, "blocks": blocks, "processes": procs,
            "skipped": self.skipped, "notes": self.notes,
        }


__all__ = ["Discovery", "label_pattern", "parse_time", "time_format"]
