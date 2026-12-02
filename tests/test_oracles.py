"""Phase 3: reference solutions (oracles) and the Harbor export's verifier and sidecar."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

import httpx

from world_driver import fairgrade, harbor, oracles, tasks as tasks_mod
from world_driver.oracle_api import Api, OracleError, _http


def test_static_check():
    ok = 'import json\nfrom oracle_api import run\ndef solve(api):\n    return json.dumps(api.get("/api/x").body)\n'
    assert oracles.static_check(ok) == []
    bad = "import os\nimport subprocess\ndef solve(api):\n    open('/etc/passwd')\n    return api.__class__\n"
    problems = " ".join(oracles.static_check(bad))
    assert "import os" in problems and "subprocess" in problems and "open" in problems and "__class__" in problems
    assert oracles.static_check("def other(api): pass\n") == ["no top-level `def solve(api)`"]
    assert oracles.static_check("def solve(api):\n  return (\n")[0].startswith("syntax error")


class _FakeTransport:
    """Records every request the driver performs for the oracle."""

    def __init__(self):
        self.calls = []
        self.slots = [{"id": 1, "open": False}, {"id": 2, "open": True}]

    def request(self, method, path, params=None, json=None, **_kw):
        self.calls.append((method, path, params, json))
        if path == "/api/slots":
            return httpx.Response(200, json=self.slots)
        if path == "/api/bookings" and method == "POST":
            slot = next(s for s in self.slots if s["id"] == json["slot_id"])
            if not slot["open"]:
                return httpx.Response(409, json={"detail": "taken"})
            return httpx.Response(201, json={"id": 9, "slot_id": slot["id"]})
        return httpx.Response(404, json={"detail": "Not Found"})


REACTIVE = '''
"""Book the first open slot; a taken slot (409) means try the next one."""
from oracle_api import run, OracleError

def solve(api):
    print("this goes to stderr, not the protocol")
    try:
        api.get("/api/sql")
    except OracleError:
        api.log("blocked as expected")
    for slot in api.get("/api/slots", query={"provider": 3}).body:
        r = api.post("/api/bookings", body={"slot_id": slot["id"]})
        if r.status == 201:
            return f"booked slot {slot['id']}"
    return "no slot left"

if __name__ == "__main__":
    run(solve)
'''


def test_run_source_is_reactive_and_isolated():
    t = _FakeTransport()
    client = SimpleNamespace(t=t)
    seen = []
    res = oracles.run_source(client, REACTIVE, on_call=seen.append, timeout=30)
    assert res["status"] == "done" and res["answer"] == "booked slot 2"
    # the blocked endpoint never reached the app; slot 1 was taken (409), slot 2 worked
    assert [c[:2] for c in t.calls] == [("GET", "/api/slots"), ("POST", "/api/bookings"), ("POST", "/api/bookings")]
    assert t.calls[0][2] == {"provider": 3}
    assert [s["result"]["status"] for s in seen] == [200, 409, 201]
    assert all(s["tool"] == "call_api" and "tool_s" in s for s in seen)
    assert "this goes to stderr" in res["stderr"] and "blocked as expected" in res["stderr"]


def test_run_source_errors_timeouts_and_refusals():
    client = SimpleNamespace(t=_FakeTransport())
    boom = "from oracle_api import run\ndef solve(api):\n    raise ValueError('nope')\nif __name__ == '__main__':\n    run(solve)\n"
    res = oracles.run_source(client, boom, timeout=30)
    assert res["status"] == "error" and "ValueError: nope" in res["error"]
    loop = "from oracle_api import run\ndef solve(api):\n    while True:\n        pass\nif __name__ == '__main__':\n    run(solve)\n"
    res = oracles.run_source(client, loop, timeout=2)
    assert res["status"] == "timeout"
    res = oracles.run_source(client, "import os\ndef solve(api):\n    return os.getcwd()\n")
    assert res["status"] == "refused" and "import os" in res["error"]
    # the oracle's process gets no secrets from our environment
    leak = ("from oracle_api import run\nimport json\ndef solve(api):\n    return 'x'\n"
            "if __name__ == '__main__':\n    run(solve)\n")
    os.environ["WD_TEST_SECRET"] = "s3cret"
    try:
        assert oracles.run_source(client, leak)["status"] == "done"
    finally:
        del os.environ["WD_TEST_SECRET"]


class _Handler(BaseHTTPRequestHandler):
    routes: dict = {}
    log_message = lambda *a, **k: None  # noqa: E731

    def _send(self, code, body, raw=False):
        data = body if raw else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _handle(self, method):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"null") if n else None
        fn = self.routes.get((method, self.path.split("?")[0]))
        if fn is None:
            return self._send(404, {"detail": "Not Found"})
        code, out, raw = fn(self, body)
        self._send(code, out, raw)

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")


def _serve(routes):
    handler = type("H", (_Handler,), {"routes": routes})
    srv = HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}"


def test_oracle_api_http_mode():
    got = {}

    def echo(h, body):
        got["path"], got["body"] = h.path, body
        return 200, {"ok": True}, False
    srv, url = _serve({("POST", "/api/items"): echo})
    try:
        api = Api(_http(url))
        r = api.post("/api/items", body={"a": 1}, query={"flag": True, "skip": None})
        assert r.ok and r.body == {"ok": True}
        assert got["path"] == "/api/items?flag=true" and got["body"] == {"a": 1}
        assert api.get("/api/missing").status == 404
        try:
            api.get("/api/v2/state")
            raise AssertionError("the state endpoint must be blocked")
        except OracleError:
            pass
    finally:
        srv.shutdown()


GRADER = '''
from grader.utils import run_evaluation_criteria

def eval_booked(model_response, current_state, **kwargs):
    return 1.0 if any(b.get("provider_id") == 7 for b in current_state.get("bookings", [])) else 0.0

def grader_fn(model_response, current_state, **kwargs):
    return run_evaluation_criteria(model_response=model_response, current_state=current_state,
                                   eval_globals=globals(), **kwargs)
'''


def _verifier_dir(tmp_path: Path) -> Path:
    tests = tmp_path / "tests"
    tdir = tests / "grader_root" / "grader" / "staging" / "t1"
    tdir.mkdir(parents=True)
    for p in (tasks_mod.SHIM / "grader").glob("*.py"):
        shutil.copy(p, tests / "grader_root" / "grader" / p.name)
    (tests / "grader_root" / "grader" / "staging" / "__init__.py").touch()
    (tdir / "grader.py").write_text(GRADER)
    (tdir / "task.json").write_text(json.dumps({"instructions": "book provider 7"}))
    (tdir / "auxiliary_data.json").write_text(json.dumps({"evaluation_criterias": [
        {"name": "booked", "eval_function_name": "eval_booked"}]}))
    shutil.copy(tasks_mod.RUNNER, tests / "grade_runner.py")
    (tests / "grade.py").write_text(harbor.GRADE_PY)
    (tests / "meta.json").write_text(json.dumps({
        "task_id": "t1", "evidence_dir": str(tmp_path / "evidence"), "task_dir": "grader_root/grader/staging/t1",
        "expected_tables": ["bookings"], "task_tables": ["bookings"], "answer_file": str(tmp_path / "answer.txt"),
        "default_response": "done", "seed": 1, "aim": "light", "busy": 6, "time_policy": "step"}))
    return tests


def _grade(tmp_path: Path, tests: Path, name: str) -> tuple[int, Path]:
    out = tmp_path / name
    proc = subprocess.run([sys.executable, str(tests / "grade.py")], capture_output=True, text=True,
                          env={**os.environ, "WD_VERIFIER_DIR": str(out)}, timeout=120)
    return proc.returncode, out


def test_harbor_verifier_contract(tmp_path: Path):
    """tests/grade.py of an exported task on the evidence the world sidecar collected: raw, neutral, verdict."""
    tests = _verifier_dir(tmp_path)
    ev = tmp_path / "evidence"
    ev.mkdir()
    # the world booked provider 7 too; the agent booked provider 7 itself, so the neutral grade still passes
    (ev / "final_state.json").write_text(json.dumps({"state": {"bookings": [{"id": 1, "provider_id": 7},
                                                                            {"id": 2, "provider_id": 7}]}}))
    (ev / "neutral_state.json").write_text(json.dumps({"state": {"bookings": [{"id": 2, "provider_id": 7}]}}))
    (ev / "neutral.json").write_text(json.dumps({"undone": 1, "kept": 0, "errors": []}))
    (ev / "report.json").write_text(json.dumps({"changes": {"world": 1, "agent": 1}, "steps": [{"call": "POST /b"}],
                                                "events": [], "impact": {"level": "target"}}))
    (ev / "fair.json").write_text(json.dumps({"exhausted": [], "met_world": {"met": True},
                                              "collateral": {"ok": True}, "policy": "step"}))
    code, out = _grade(tmp_path, tests, "v1")
    assert code == 0
    rewards = json.loads((out / "reward.json").read_text())
    assert all(isinstance(v, (int, float)) for v in rewards.values())  # Harbor's contract: numbers only
    assert rewards["reward"] == 1.0 and rewards["raw"] == 1.0 and rewards["neutral"] == 1.0
    assert rewards["void"] == 0.0 and rewards["met_world"] == 1.0 and rewards["adapted_to_change"] == 1.0
    g = json.loads((out / "grading.json").read_text())
    assert g["verdict"]["verdict"] == "pass" and g["answer"] == "done"
    # only the world made it pass: the agent's own work (neutral) fails -> fail-relied-on-world, reward 0
    (ev / "neutral_state.json").write_text(json.dumps({"state": {"bookings": []}}))
    code, out = _grade(tmp_path, tests, "v2")
    g = json.loads((out / "grading.json").read_text())
    assert code == 0 and g["verdict"]["verdict"] == "fail-relied-on-world" and g["rewards"]["reward"] == 0.0
    # the world took every option and nothing passes: void (reward 0, void 1)
    (ev / "final_state.json").write_text(json.dumps({"state": {"bookings": []}}))
    (ev / "fair.json").write_text(json.dumps({"exhausted": ["take:slots"], "met_world": {"met": True},
                                              "collateral": {"ok": True}}))
    code, out = _grade(tmp_path, tests, "v3")
    r = json.loads((out / "reward.json").read_text())
    assert code == 0 and r["void"] == 1.0 and r["reward"] == 0.0 and "adapted_to_change" not in r
    # missing evidence never reads as 0: no reward file, exit 1
    (ev / "report.json").unlink()
    code, out = _grade(tmp_path, tests, "v4")
    assert code == 1 and not (out / "reward.json").exists()


def test_verifier_verdict_matches_fairgrade():
    """grade.py carries a stdlib copy of fairgrade.verdict (no world-off run in a Harbor trial): keep them equal."""
    ns: dict = {"__name__": "grade_copy", "__file__": "x"}
    src = harbor.GRADE_PY.split("HERE = Path")[0] + harbor.GRADE_PY[harbor.GRADE_PY.index("def success"):
                                                                    harbor.GRADE_PY.index("def num")]
    exec(compile(src, "grade.py", "exec"), ns)  # noqa: S102 (our own generated source)
    values = [None, 0.0, 0.5, 1.0]
    for raw in values:
        for neutral in values:
            for ex in ([], ["take:x"]):
                a, b = ns["verdict"](raw, neutral, ex), fairgrade.verdict(raw, neutral, None, ex)
                assert (a["verdict"], a["reward"], a["void"]) == (b["verdict"], b["reward"], b["void"]), (raw, neutral, ex)


def test_sidecar_control_needs_the_token():
    from aiohttp.test_utils import TestClient, TestServer

    from world_driver.world_serve import build_apps

    side = SimpleNamespace(token="tok", ready=False, error=None, finish=lambda: {"ok": 1})

    async def go():
        _agent, control = build_apps(side, "http://127.0.0.1:9")
        async with TestClient(TestServer(control)) as c:
            assert (await c.get("/health")).status == 503  # not ready yet
            assert (await c.post("/finish")).status == 404  # no token: looks like nothing is there
            assert (await c.post("/finish", headers={"X-WD-Token": "nope"})).status == 404
            r = await c.post("/finish", headers={"X-WD-Token": "tok"})
            assert r.status == 200 and (await r.json()) == {"ok": 1}
            side.ready = True
            assert (await c.get("/health")).status == 200
        agent_app, _ = build_apps(side, "http://127.0.0.1:9")
        async with TestClient(TestServer(agent_app)) as c:
            for path in ("/api/sql", "/api/v2/state", "/api/dbchangelog", "/api/grade/x"):
                assert (await c.get(path)).status == 403
    asyncio.run(go())
