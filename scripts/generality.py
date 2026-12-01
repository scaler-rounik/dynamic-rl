"""M8 generality pass: for each clone, start a backend-only sandbox, run `wd init` and `wd check`, stop it.

    .venv/bin/python scripts/generality.py [clone ...]

Output: runs/generality/<clone>.{sandbox,init,check}.log and runs/generality/summary.json.
Nothing touches ../dynamic-rl: sandboxes are disposable clones in .sandboxes/.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs" / "generality"
WD = str(ROOT / ".venv" / "bin" / "wd")
CLONES = {  # api port, web port, seed DB to copy (only for a DB that exists locally but is not in git)
    "rl_bill": (8103, 3103, None),
    "rl_rentcafe": (8107, 3107, None),
    "rl_unity": (8109, 3109, None),
    "rl_uber": (8108, 3108, str(ROOT.parent / "dynamic-rl" / "rl_uber" / "backend" / "data" / "data.db")),
    "rl_wexbenefits": (8110, 3110, None),
    "rl_charlesschwab": (8105, 3105, None),
    "rl_booking_com": (8104, 3104, None),
    "rl_fandango": (8106, 3106, None),
}


def run(cmd: list[str], log: Path, timeout: int) -> int:
    with log.open("w") as fh:
        try:
            return subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, timeout=timeout, cwd=ROOT).returncode
        except subprocess.TimeoutExpired:
            fh.write(f"\nTIMEOUT after {timeout}s\n")
            return 124


def one(name: str) -> dict:
    api, web, seed = CLONES[name]
    url = f"http://127.0.0.1:{api}"
    result: dict = {"clone": name, "api": url}
    log = OUT / f"{name}.sandbox.log"
    cmd = [str(ROOT / "scripts" / "sandbox.sh"), name, str(api), str(web)] + ([seed] if seed else [])
    proc = subprocess.Popen(cmd, stdout=log.open("w"), stderr=subprocess.STDOUT, cwd=ROOT,
                            env={**os.environ, "API_ONLY": "1"}, start_new_session=True)
    t0 = time.time()
    try:
        while time.time() - t0 < 1200:
            if proc.poll() is not None:
                result["error"] = f"sandbox exited early ({proc.returncode}); see {log.name}"
                return result
            try:  # openapi.json, not /api/health: some clones report 503 health without their frontend
                if httpx.get(url + "/api/openapi.json", timeout=5).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(3)
        else:
            result["error"] = "sandbox not healthy after 20 minutes"
            return result
        result["startup_s"] = round(time.time() - t0)
        result["init_rc"] = run([WD, "init", name], OUT / f"{name}.init.log", 1800)
        result["check_rc"] = run([WD, "check", name], OUT / f"{name}.check.log", 1800)
        d = ROOT / "clones" / name
        if (d / "world.yaml").exists():
            import yaml

            g = yaml.safe_load((d / "world.yaml").read_text())["generated"]
            result["category"] = g["category"]
            result["agent"] = g["agent"]
            result["clock"] = g["clock"]["mode"]
            result["refresh"] = g["refresh"]
            result["processes"] = [{"name": p["name"], "enabled": p["enabled"], "confidence": p.get("confidence")}
                                   for p in g["processes"]]
        if (d / "templates.json").exists():
            t = json.loads((d / "templates.json").read_text())
            result["templates"] = {"learned": len(t["templates"]), "skipped": len(t["skipped"])}
        if (d / "protected.json").exists():
            pr = json.loads((d / "protected.json").read_text())
            result["protected"] = {"tasks": len(pr["tasks"]), "rows": sum(len(v) for v in pr["rows"].values())}
        if (d / "readiness.json").exists():
            rd = json.loads((d / "readiness.json").read_text())
            result["readiness"] = [{k: r.get(k) for k in ("process", "status", "evidence", "reason")}
                                   for r in rd["results"]]
        return result
    finally:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
        # uvicorn can outlive its process group; make sure nothing still listens on this clone's port
        subprocess.run(["pkill", "-f", f"uvicorn app.main:app --host 127.0.0.1 --port {api}"], check=False)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    names = sys.argv[1:] or list(CLONES)
    summary_path = OUT / "summary.json"
    summary = json.loads(summary_path.read_text()) if summary_path.exists() else {}
    for name in names:
        t0 = time.time()
        print(f"== {name} ...", flush=True)
        summary[name] = one(name)
        summary[name]["total_s"] = round(time.time() - t0)
        summary_path.write_text(json.dumps(summary, indent=2, default=str) + "\n")
        r = summary[name]
        passed = sum(x["status"] == "pass" for x in r.get("readiness", []))
        print(f"   {r.get('error') or ''} init={r.get('init_rc')} check={r.get('check_rc')} "
              f"processes={len(r.get('processes', []))} pass={passed} in {r['total_s']}s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
