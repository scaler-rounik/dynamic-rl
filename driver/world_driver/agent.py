"""The task agent: an LLM that does a grader task through the clone's own HTTP API, as its signed-in user.

It sees the app's endpoints (from /api/openapi.json, minus the RL plumbing: SQL, state, grading, change log,
seeding, webhooks) and has three tools: describe_endpoint, call_api and done. Every step is recorded with its
wall time, so a task run can line up what the agent did with what the world did meanwhile.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import time
from typing import Any, Callable

from .client import CloneClient
from .events import FAULT_BODY, FAULT_STATUS
from .llm import LLMClient

BLOCKED = re.compile(r"^/api/(sql|dbchangelog|grade|state|v2/state|webhook|seed|reset|env|live|internal)(/|$)", re.I)
METHODS = ("get", "post", "put", "patch", "delete")
MAX_RESULT = 5000

TOOLS = [
    {"type": "function", "function": {
        "name": "describe_endpoint",
        "description": "Parameters and request body of one endpoint from the list.",
        "parameters": {"type": "object", "required": ["method", "path"], "properties": {
            "method": {"type": "string"}, "path": {"type": "string", "description": "as listed, with {placeholders}"}}}}},
    {"type": "function", "function": {
        "name": "call_api",
        "description": "Call the app's API as the signed-in user. Returns the HTTP status and JSON body.",
        "parameters": {"type": "object", "required": ["method", "path"], "properties": {
            "method": {"type": "string", "enum": ["GET", "POST", "PUT", "PATCH", "DELETE"]},
            "path": {"type": "string", "description": "real path, placeholders filled in, e.g. /api/x/42"},
            "query": {"type": "object", "description": "query string parameters"},
            "body": {"type": "object", "description": "JSON body for POST/PUT/PATCH"}}}}},
    {"type": "function", "function": {
        "name": "done",
        "description": "Finish. Give the user a short answer: what you did, or why it could not be done.",
        "parameters": {"type": "object", "required": ["answer"], "properties": {"answer": {"type": "string"}}}}},
]

SYSTEM = """\
You are an assistant operating {product} for its signed-in user{who}, through the app's own HTTP API (the same
calls its web pages make). Today is {today} (the app's clock).

Do exactly what the user asks, nothing more. Look things up before changing them and use real ids from responses.
Before calling an endpoint for the first time, use describe_endpoint to see its parameters. When a call fails
(404, 422), read the error, check the parameters, and try another way (for example a search or list endpoint)
before giving up.
Other people use this app at the same time, so things can change between your calls; if something is no longer
available, adapt like a careful person would, or explain why it cannot be done.
When finished, or if the request cannot be done, call `done` with a short answer for the user.

Endpoints (method path - summary):
{catalog}
"""


def _compact(schema: Any, comps: dict[str, Any], depth: int = 0) -> Any:
    """A short, readable form of an OpenAPI schema (refs resolved a few levels)."""
    if not isinstance(schema, dict):
        return schema
    if "$ref" in schema:
        name = schema["$ref"].rsplit("/", 1)[-1]
        return _compact(comps.get(name, {}), comps, depth + 1) if depth < 4 else name
    for key in ("anyOf", "oneOf", "allOf"):
        if key in schema:
            parts = [_compact(s, comps, depth + 1) for s in schema[key] if s.get("type") != "null"]
            return parts[0] if len(parts) == 1 else {key: parts}
    if schema.get("type") == "object" or "properties" in schema:
        props = {k: _compact(v, comps, depth + 1) for k, v in (schema.get("properties") or {}).items()}
        out: dict[str, Any] = {"properties": props}
        if schema.get("required"):
            out["required"] = schema["required"]
        return out
    if schema.get("type") == "array":
        return [_compact(schema.get("items") or {}, comps, depth + 1)]
    out = {k: schema[k] for k in ("type", "enum", "format", "example", "default", "maxLength") if k in schema}
    return out.get("type") if list(out) == ["type"] else out


class ApiAgent:
    def __init__(self, client: CloneClient, llm: LLMClient, product: str, today: str, who: str = "",
                 max_steps: int = 30, on_step: Callable[[dict[str, Any]], None] | None = None,
                 should_stop: Callable[[], bool] = lambda: False, fault: Callable[[], bool] | None = None):
        self.c, self.llm = client, llm
        self.fault = fault  # noise (events.Faults): True = this call fails with 503 before reaching the app
        self.product, self.today, self.who = product, today, who
        self.max_steps, self.on_step, self.should_stop = max_steps, on_step, should_stop
        spec = client.get("/api/openapi.json").json()
        self.comps = (spec.get("components") or {}).get("schemas") or {}
        self.ops: dict[tuple[str, str], dict[str, Any]] = {}
        for path, item in (spec.get("paths") or {}).items():
            if BLOCKED.match(path) or not path.startswith("/api"):
                continue
            for method, op in item.items():
                if method in METHODS:
                    self.ops[(method.upper(), path)] = op
        self.steps: list[dict[str, Any]] = []

    def catalog(self) -> str:
        return "\n".join(f"{m} {p} - {(op.get('summary') or '').strip()}" for (m, p), op in list(self.ops.items())[:400])

    def describe(self, method: str, path: str) -> dict[str, Any]:
        op = self.ops.get((method.upper(), path))
        if op is None:
            return {"error": f"no endpoint {method} {path} in the list"}
        params = [{"name": p.get("name"), "in": p.get("in"), "required": p.get("required", False),
                   "schema": _compact(p.get("schema") or {}, self.comps)} for p in op.get("parameters") or []]
        body = ((op.get("requestBody") or {}).get("content") or {}).get("application/json") or {}
        return {"method": method.upper(), "path": path, "summary": op.get("summary"),
                "description": (op.get("description") or "")[:600], "parameters": params,
                "body": _compact(body.get("schema") or {}, self.comps) if body else None,
                "body_example": body.get("example")}

    def call(self, method: str, path: str, query: dict[str, Any] | None, body: dict[str, Any] | None) -> dict[str, Any]:
        path = "/" + path.lstrip("/")
        if not path.startswith("/api") or BLOCKED.match(path.split("?")[0]):
            return {"status": 403, "body": "this endpoint is not available to you"}
        if self.fault is not None and self.fault():
            return {"status": FAULT_STATUS, "body": json.dumps(FAULT_BODY)}
        kwargs: dict[str, Any] = {"params": query or None}
        if method.upper() in ("POST", "PUT", "PATCH") or body:
            kwargs["json"] = body if body is not None else {}
        r = self.c.t.request(method.upper(), path, **kwargs)
        try:
            data: Any = r.json()
        except ValueError:
            data = r.text
        text = json.dumps(data, default=str, separators=(",", ":")) if not isinstance(data, str) else data
        return {"status": r.status_code, "body": text[:MAX_RESULT] + ("...(truncated)" if len(text) > MAX_RESULT else "")}

    def _step(self, record: dict[str, Any]) -> None:
        record["at"] = dt.datetime.now(dt.timezone.utc).isoformat()
        record["n"] = len(self.steps) + 1
        self.steps.append(record)
        if self.on_step:
            try:
                self.on_step(record)
            except Exception:
                pass

    def run(self, instructions: str, starting_url: str | None = None) -> dict[str, Any]:
        system = SYSTEM.format(product=self.product, who=f" ({self.who})" if self.who else "", today=self.today,
                               catalog=self.catalog())
        user = instructions + (f"\n\n(I am on the page {starting_url}.)" if starting_url else "")
        messages: list[dict[str, Any]] = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        answer, status = None, "max_steps"
        for _ in range(self.max_steps):
            if self.should_stop():
                status = "stopped"
                break
            msg = self.llm.chat(messages, TOOLS, purpose="agent")
            if msg is None:
                status = "llm-error"
                break
            calls = msg.get("tool_calls") or []
            messages.append({"role": "assistant", "content": msg.get("content"), **({"tool_calls": calls} if calls else {})})
            if not calls:
                answer, status = msg.get("content"), "done"
                self._step({"tool": "answer", "args": {}, "result": {"text": answer}})
                break
            finished = False
            for call in calls:
                t0 = time.monotonic()
                name = call["function"]["name"]
                try:
                    args = json.loads(call["function"].get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                if name == "done":
                    answer, status, finished = args.get("answer", ""), "done", True
                    result: dict[str, Any] = {"ok": True}
                elif name == "describe_endpoint":
                    result = self.describe(str(args.get("method", "")), str(args.get("path", "")))
                elif name == "call_api":
                    try:
                        result = self.call(str(args.get("method", "GET")), str(args.get("path", "")),
                                           args.get("query"), args.get("body"))
                    except Exception as exc:
                        result = {"status": 0, "body": f"request failed: {type(exc).__name__}: {exc}"}
                else:
                    result = {"error": f"unknown tool {name}"}
                self._step({"tool": name, "args": args, "result": _short_result(result),
                            "tool_s": round(time.monotonic() - t0, 3)})
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result, default=str)})
            if finished:
                break
        return {"status": status, "answer": answer, "steps": self.steps}


def _short_result(result: dict[str, Any]) -> dict[str, Any]:
    out = dict(result)
    if isinstance(out.get("body"), str) and len(out["body"]) > 600:
        out["body"] = out["body"][:600] + "..."
    return out
