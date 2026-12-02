"""The API helper every reference solution (oracle) uses. Standard library only, standalone on purpose: the same
file ships into Harbor exports (solution/oracle_api.py) and runs in a bare python:3.12 container.

An oracle is a Python file with `solve(api) -> str` (the answer for the user) that does the task through the app's
own HTTP API, as the signed-in user, exactly like the agent: no SQL, no state export, no grading or change-log
endpoints. It must be *reactive*: read the current state before acting, because other people and time change the
app while it works (an open slot can be gone by the time it books).

Two transports, chosen by the environment:
- HTTP (Harbor, by hand): APP_URL=http://host:port, plain urllib.
- RPC (the World Driver's validation): ORACLE_RPC=1; every call is one JSON line on the original stdout and its
  reply one JSON line on stdin, so the driver performs it, records it as a step and moves the world's clock.
  print() still works: it goes to stderr.

    from oracle_api import run

    def solve(api):
        slots = api.get("/api/providers/42/slots", query={"available": "true"}).body
        ...
        return "Booked Tuesday 10:30."

    if __name__ == "__main__":
        run(solve)
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

BLOCKED = re.compile(r"^/api/(sql|dbchangelog|grade|state|v2/state|webhook|seed|reset|env|live|internal)(/|$)", re.I)
MAX_CALLS = int(os.environ.get("ORACLE_MAX_CALLS") or 200)
TRANSIENT = (429, 502, 503, 504)  # a careful client retries these (noise variants inject 503s on purpose)
RETRIES = 4


class OracleError(RuntimeError):
    """The oracle asked for something it may not do (a blocked endpoint, too many calls)."""


class Response:
    def __init__(self, status: int, body: Any):
        self.status, self.body = status, body

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    def json(self) -> Any:
        return self.body

    def __repr__(self) -> str:
        text = self.body if isinstance(self.body, str) else json.dumps(self.body, default=str)
        return f"<Response {self.status} {text[:200]}>"


def _http(base: str) -> Callable[..., tuple[int, Any]]:
    base = base.rstrip("/")

    def call(method: str, path: str, query: dict[str, Any] | None, body: Any) -> tuple[int, Any]:
        url = base + path
        if query:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(
                {k: (str(v).lower() if isinstance(v, bool) else v) for k, v in query.items() if v is not None},
                doseq=True)
        data = None
        headers = {"Accept": "application/json"}
        if method in ("POST", "PUT", "PATCH") or body is not None:
            data = json.dumps(body if body is not None else {}).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                status, raw = r.status, r.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read()
        text = raw.decode("utf-8", "replace")
        try:
            return status, json.loads(text) if text else None
        except ValueError:
            return status, text
    return call


def _rpc() -> Callable[..., tuple[int, Any]]:
    out = os.fdopen(os.dup(1), "w", buffering=1)  # the protocol keeps the real stdout ...
    sys.stdout = sys.stderr  # ... and the oracle's own prints go to stderr

    def call(method: str, path: str, query: dict[str, Any] | None, body: Any) -> tuple[int, Any]:
        out.write(json.dumps({"op": "call", "method": method, "path": path, "query": query, "body": body},
                             default=str) + "\n")
        line = sys.stdin.readline()
        if not line:
            raise OracleError("the driver closed the connection")
        reply = json.loads(line)
        if reply.get("error"):
            raise OracleError(reply["error"])
        return int(reply["status"]), reply.get("body")
    call.done = lambda answer: out.write(json.dumps({"op": "done", "answer": answer}, default=str) + "\n")  # type: ignore[attr-defined]
    return call


class Api:
    def __init__(self, transport: Callable[..., tuple[int, Any]]):
        self._t = transport
        self.calls = 0

    def call(self, method: str, path: str, query: dict[str, Any] | None = None, body: Any = None) -> Response:
        method = method.upper()
        path = "/" + str(path).lstrip("/")
        if not path.startswith("/api") or BLOCKED.match(path.split("?", 1)[0]):
            raise OracleError(f"{method} {path}: this endpoint is not available to the agent (or an oracle)")
        for attempt in range(RETRIES + 1):
            self.calls += 1
            if self.calls > MAX_CALLS:
                raise OracleError(f"more than {MAX_CALLS} API calls")
            status, data = self._t(method, path, query, body)
            if status not in TRANSIENT or attempt == RETRIES:
                break
            if not getattr(self._t, "done", None):  # HTTP: back off a little (RPC: the retry is the next step)
                import time

                time.sleep(0.5 * (attempt + 1))
        return Response(status, data)

    def get(self, path: str, query: dict[str, Any] | None = None) -> Response:
        return self.call("GET", path, query)

    def post(self, path: str, body: Any = None, query: dict[str, Any] | None = None) -> Response:
        return self.call("POST", path, query, body)

    def put(self, path: str, body: Any = None, query: dict[str, Any] | None = None) -> Response:
        return self.call("PUT", path, query, body)

    def patch(self, path: str, body: Any = None, query: dict[str, Any] | None = None) -> Response:
        return self.call("PATCH", path, query, body)

    def delete(self, path: str, query: dict[str, Any] | None = None, body: Any = None) -> Response:
        return self.call("DELETE", path, query, body)

    @staticmethod
    def log(*parts: Any) -> None:
        print(*parts, file=sys.stderr)


def connect() -> Api:
    if os.environ.get("ORACLE_RPC") == "1":
        return Api(_rpc())
    base = os.environ.get("APP_URL")
    if not base:
        raise SystemExit("set APP_URL to the app's address, e.g. APP_URL=http://localhost:8000")
    return Api(_http(base))


def run(solve: Callable[[Api], Any]) -> None:
    """Entry point of an oracle file: solve, then report the answer (RPC) or print it (HTTP).
    In HTTP mode the answer also goes to $ORACLE_ANSWER_FILE when set (Harbor: the verifier reads it)."""
    api = connect()
    answer = solve(api)
    answer = "" if answer is None else str(answer)
    done = getattr(api._t, "done", None)
    if done:
        done(answer)
        return
    path = os.environ.get("ORACLE_ANSWER_FILE")
    if path:
        with open(path, "w") as fh:  # noqa: PTH123 (stdlib only, runs anywhere)
            fh.write(answer)
    print(json.dumps({"answer": answer, "calls": api.calls}))
