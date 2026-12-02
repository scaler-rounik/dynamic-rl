"""Readers for what a sheet holds besides cell values: notes, comment threads,
conditional-formatting rules, hidden rows / columns and the filter.

Each one is fetched the way the web UI fetches it (``GET /api/notes/sheet/{id}``,
``GET /api/comments/...``, ``GET /api/v1/sheets/{id}/conditional-formatting``, the viewport's
``row_metadata`` / ``col_metadata`` and the sheet's ``metadata_json``) and returned in a
shape the read tools share.
"""

from __future__ import annotations

import json
import re
from typing import Any

from excel_mcp.a1 import cell_a1, col_letter
from excel_mcp.client import backend, sheet_ref, workbook_ref
from excel_mcp.identity import person

PAGE: int = 1000
_MENTION_RE = re.compile(r"@\[user:(\d+)\]")

# ManageRulesView.tsx: RULE_TYPE_LABELS / OPERATOR_LABELS / getRuleDescription
_RULE_TYPE_LABELS: dict[str, str] = {
    "cellIs": "Cell Value", "top10": "Top/Bottom", "aboveAverage": "Above/Below Average",
    "colorScale": "Color Scale", "dataBar": "Data Bar", "iconSet": "Icon Set", "formula": "Formula",
}
_OPERATOR_LABELS: dict[str, str] = {
    "greaterThan": ">", "lessThan": "<", "between": "between", "equalTo": "=",
    "greaterThanOrEqual": ">=", "lessThanOrEqual": "<=", "notBetween": "not between",
    "notEqualTo": "!=", "textContains": "text contains", "textNotContains": "does not contain",
    "textBeginsWith": "begins with", "textEndsWith": "ends with", "dateOccurring": "date occurring",
    "duplicateValues": "duplicate values", "uniqueValues": "unique values", "top": "top",
    "bottom": "bottom", "above": "above average", "below": "below average",
    "equalOrAbove": "equal or above average", "equalOrBelow": "equal or below average",
}
_STYLE_NAMES: tuple[tuple[str, str], ...] = (
    ("bg", "fill_color"), ("fc", "font_color"), ("bl", "bold"), ("it", "italic"),
    ("ul", "underline"), ("cl", "strikethrough"), ("dataBar", "data_bar"),
    ("iconSet", "icon_set"), ("skipText", "skip_text"),
)


async def _paged(path: str, key: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    skip: int = 0
    while True:
        page = await backend.get(path, skip=skip, limit=PAGE)
        batch: list[dict[str, Any]] = (page or {}).get(key) or []
        rows.extend(batch)
        skip += len(batch)
        if len(batch) < PAGE:
            return rows


# ---------------------------------------------------------------------- notes


def note_view(row: dict[str, Any], users: dict[int, dict[str, Any]], sheet_name: str | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": row["id"], "sheet_id": row["sheet_id"],
        "cell": cell_a1(row["row"], row["col"]), "content": row.get("content"),
        "author": person(users, row.get("user_id")),
        "created_at": row.get("created_at"), "updated_at": row.get("updated_at"),
    }
    if sheet_name is not None:
        out["sheet_name"] = sheet_name
    return out


async def fetch_notes(sheet_id: str) -> list[dict[str, Any]]:
    """Raw note rows of one sheet, in reading order (``GET /api/notes/sheet/{id}``)."""
    rows = await _paged(f"/notes/sheet/{sheet_ref(sheet_id)}", "notes")
    return sorted(rows, key=lambda n: (n["row"], n["col"]))


# ------------------------------------------------------------------- comments


def comment_view(row: dict[str, Any], users: dict[int, dict[str, Any]], sheet_name: str | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": row["id"], "sheet_id": row["sheet_id"], "workbook_id": row["workbook_id"],
        "cell": row.get("cell_ref") or cell_a1(row["row_start"], row["col_start"]),
        "row_start": row["row_start"], "col_start": row["col_start"],
        "content": row.get("content"), "user_id": row["user_id"],
        "author": person(users, row.get("user_id")),
        "is_resolved": bool(row.get("is_resolved")), "parent_comment_id": row.get("parent_comment_id"),
        "created_at": row.get("created_at"), "updated_at": row.get("updated_at"),
    }
    if sheet_name is not None:
        out["sheet_name"] = sheet_name
    mentions: list[dict[str, Any]] = []
    for mention in row.get("mentions") or []:
        entry: dict[str, Any] = {"type": mention.get("entity_type"), "id": mention.get("entity_id")}
        try:
            meta = json.loads(mention.get("meta") or "{}")
        except (TypeError, ValueError):
            meta = {}
        if isinstance(meta, dict):
            entry.update({k: meta[k] for k in ("name", "email") if meta.get(k)})
        mentions.append(entry)
    listed: set[Any] = {m.get("id") for m in mentions if m.get("type") == "user"}
    for match in _MENTION_RE.finditer(str(row.get("content") or "")):   # how the composer stores an @mention
        user_id: int = int(match.group(1))
        if user_id not in listed:
            listed.add(user_id)
            mentions.append({"type": "user", **(person(users, user_id) or {"id": user_id})})
    if mentions:
        out["mentions"] = mentions
    return out


async def fetch_comments(*, workbook_id: str | None = None, sheet_id: str | None = None) -> list[dict[str, Any]]:
    """Raw comment rows (replies included) of a sheet or a whole workbook."""
    path: str = (f"/comments/sheet/{sheet_ref(sheet_id)}" if sheet_id
                 else f"/comments/workbook/{workbook_ref(workbook_id)}")
    return await _paged(path, "comments")


def thread_summaries(rows: list[dict[str, Any]], users: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    """One entry per thread: its cell, state, size and every message in order."""
    roots = sorted((r for r in rows if r.get("parent_comment_id") is None),
                   key=lambda r: (r["row_start"], r["col_start"], r["id"]))
    out: list[dict[str, Any]] = []
    for root in roots:
        replies = sorted((r for r in rows if r.get("parent_comment_id") == root["id"]),
                         key=lambda r: (str(r.get("created_at") or ""), r["id"]))
        out.append({
            "thread_id": root["id"],
            "cell": root.get("cell_ref") or cell_a1(root["row_start"], root["col_start"]),
            "is_resolved": bool(root.get("is_resolved")),
            "messages": [
                {"id": m["id"], "author": (person(users, m.get("user_id")) or {}).get("name") or m.get("user_id"),
                 "content": m.get("content"), "created_at": m.get("created_at")}
                for m in [root, *replies]
            ],
        })
    return out


# ------------------------------------------------- conditional formatting rules


def rule_description(rule: dict[str, Any]) -> str:
    """The line the Manage Rules pane shows for a rule (port of ``getRuleDescription``)."""
    rule_type: str = str(rule.get("rule_type") or "")
    label: str = _RULE_TYPE_LABELS.get(rule_type, rule_type)
    operator: str | None = rule.get("operator")
    values: list[str] = [str(v) for v in rule.get("values") or []]
    if rule_type == "cellIs" and operator:
        shown = ", ".join(v[1:] if v.startswith("=") else v for v in values)
        return f"{label} {_OPERATOR_LABELS.get(operator, operator)} {shown}"
    if rule_type == "top10" and operator and values:
        direction: str = "Top" if operator == "top" else "Bottom"
        mode: str = "%" if len(values) > 1 and values[1] == "percent" else " items"
        return f"{direction} {values[0] or '10'}{mode}"
    if rule_type == "aboveAverage" and operator:
        text = _OPERATOR_LABELS.get(operator)
        return text[0].upper() + text[1:] if text else "Above Average"
    if rule_type == "colorScale" and values and values[0]:
        return f"Color Scale ({values[0]})"
    if rule_type == "dataBar" and values:
        return f"Data Bar ({values[0] or 'Gradient'} {values[1] if len(values) > 1 else ''})".strip()
    if rule_type == "iconSet" and values and values[0]:
        return f"Icon Set ({values[0]})"
    if rule_type == "formula":
        return f'Formula: "{values[0]}"' if values and values[0] else "Formula"
    return label


def rule_view(rule: dict[str, Any], sheet_name: str | None = None) -> dict[str, Any]:
    style: dict[str, Any] = rule.get("format_style") or {}
    out: dict[str, Any] = {
        "id": rule["id"], "sheet_id": rule["sheet_id"],
        "applies_to": rule.get("ranges"), "rule": rule_description(rule),
        "rule_type": rule.get("rule_type"), "operator": rule.get("operator"),
        "values": rule.get("values") or [],
        "format": {name: style[key] for key, name in _STYLE_NAMES if style.get(key) is not None},
        "priority": rule.get("priority"), "stop_if_true": bool(rule.get("stop_if_true")),
        "enabled": bool(rule.get("enabled")),
        "created_at": rule.get("created_at"), "updated_at": rule.get("updated_at"),
    }
    if sheet_name is not None:
        out["sheet_name"] = sheet_name
    return out


async def fetch_rules(sheet_id: str) -> list[dict[str, Any]]:
    """Raw rules of one sheet in evaluation order (priority 1 first), as Manage Rules lists them."""
    page = await backend.get(f"/v1/sheets/{sheet_ref(sheet_id)}/conditional-formatting")
    rules: list[dict[str, Any]] = (page or {}).get("rules") or []
    return sorted(rules, key=lambda r: (r.get("priority") is None, r.get("priority") or 0, r["id"]))


# ------------------------------------------------------ hidden rows / columns


def hidden_rows(meta: dict[str, Any], row_meta: dict[int, dict[str, Any]]) -> dict[int, list[str]]:
    """0-based row -> why it is not shown.

    ``hidden``: the row was hidden (``row_metadata.is_hidden``, or the ``rowConfigs`` entry the
    UI's Hide writes into the sheet metadata). ``filter``: the sheet's filter leaves it out.
    """
    out: dict[int, list[str]] = {}
    for row, stored in row_meta.items():
        if stored.get("is_hidden"):
            out.setdefault(int(row), []).append("hidden")
    for key, cfg in (meta.get("rowConfigs") or {}).items():
        if isinstance(cfg, dict) and cfg.get("hidden") and str(key).lstrip("-").isdigit():
            reasons = out.setdefault(int(key), [])
            if "hidden" not in reasons:
                reasons.append("hidden")
    state: Any = meta.get("filterState")
    if isinstance(state, dict):
        for row in state.get("hiddenRows") or []:
            if isinstance(row, int) or str(row).isdigit():
                out.setdefault(int(row), []).append("filter")
    return dict(sorted(out.items()))


def hidden_cols(meta: dict[str, Any], col_meta: dict[int, dict[str, Any]]) -> list[int]:
    """0-based indexes of hidden columns (``col_metadata.is_hidden`` or ``columnConfigs``)."""
    cols: set[int] = {int(c) for c, stored in col_meta.items() if stored.get("is_hidden")}
    for key, cfg in (meta.get("columnConfigs") or {}).items():
        if isinstance(cfg, dict) and cfg.get("hidden") and str(key).isdigit():
            cols.add(int(key))
    return sorted(cols)


def filter_view(meta: dict[str, Any]) -> dict[str, Any] | None:
    """The sheet's filter as stored: range, per-column criteria and the rows it hides."""
    state: Any = meta.get("filterState")
    enabled: bool = bool(meta.get("isFilterEnabled"))
    if not enabled and not (isinstance(state, dict) and (state.get("range") or state.get("criteria"))):
        return None
    state = state if isinstance(state, dict) else {}
    rng: Any = state.get("range")
    out: dict[str, Any] = {"enabled": enabled, "range": None, "criteria": [], "rows_hidden_by_filter": []}
    if isinstance(rng, dict) and all(k in rng for k in ("startRow", "endRow", "startCol", "endCol")):
        start: str = cell_a1(int(rng["startRow"]), int(rng["startCol"]))
        end: str = cell_a1(int(rng["endRow"]), int(rng["endCol"]))
        out["range"] = f"{start}:{end}"
    for key, rule in sorted((state.get("criteria") or {}).items(), key=lambda kv: int(kv[0]) if str(kv[0]).isdigit() else 0):
        if not isinstance(rule, dict):
            continue
        entry: dict[str, Any] = {"column": col_letter(int(key)) if str(key).isdigit() else key}
        values: Any = rule.get("filters")
        if isinstance(values, dict):
            entry["show_values"] = list(values.get("filters") or [])
            entry["show_blanks"] = bool(values.get("blank"))
        for extra in ("customFilters", "colorFilter", "topNFilter"):
            if rule.get(extra):
                entry[extra] = rule[extra]
        out["criteria"].append(entry)
    out["rows_hidden_by_filter"] = sorted(
        int(r) + 1 for r in state.get("hiddenRows") or [] if isinstance(r, int) or str(r).isdigit()
    )
    return out
