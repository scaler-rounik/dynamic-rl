#!/usr/bin/env python3
"""Fixed deterministic grading engine — shipped into every bundle as tests/grade.py.

Never LLM-authored. Grades a task by evaluating each criterion in
reward_criteria.toml against the app's final DB snapshot:

  - criterion with `check` -> evaluated against the final state snapshot:
      .db snapshot   -> the check is one read-only SQL SELECT; first cell of
                        the first row truthy => 1.0 else 0.0
      .json snapshot -> the check is one Python boolean expression over the
                        parsed document bound as `state` (multi-RL: one JSON
                        document holding every subapp, state['<subapp>']…)
    Authoring-time validation already executed every check against the
    INITIAL snapshot and required falsy, so a pre-satisfied or broken check
    cannot ship.
  - criterion without `check` -> LLM-judge criterion ("judge where necessary"):
    delegated to rewardkit over a judge-only copy of the criteria.

reward = weighted mean over ALL criteria. Contract mirrors run_grader.py:
reward.json + reward-breakdown.json into --output-dir; on infra failure the
engine deletes both reward artifacts and exits 1 — a broken grader must never read as 0.0.

Evidence layout (same as the subjective/rewardkit contract):
  $EVIDENCE_ROOT (default /tmp/grading)/apps/<app>/final_state.db
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import tomllib
from pathlib import Path


DEFAULT_JUDGE_MAX_RETRIES = 3
DEFAULT_JUDGE_RETRY_BACKOFF_SECONDS = 15.0
DEFAULT_JUDGE_PROCESS_TIMEOUT_SECONDS = 900


def _find_final_state(evidence_root: Path) -> Path:
    hits = sorted(evidence_root.glob("apps/*/final_state.db")) or sorted(
        evidence_root.glob("apps/*/final_state.json")
    )
    if not hits:
        raise RuntimeError(f"no apps/*/final_state.(db|json) under {evidence_root}")
    return hits[0]


# Expression checks get comprehensions + these; no imports, no dunders.
EXPR_BUILTINS = {
    "len": len, "sum": sum, "any": any, "all": all, "min": min, "max": max,
    "sorted": sorted, "set": set, "str": str, "int": int, "float": float, "bool": bool,
}


def _bind_state(doc):
    """Normalize /api/state exports so checks target the data.

    Single-RL exports wrap the data as {"schema": ..., "state": ...} -> unwrap.
    Multi-RL exports wrap every subapp's own export as {"apps": {name: {...}}}
    -> {name: <that app's unwrapped state>}, so checks read state['<subapp>']
    exactly as the authoring prompt promises. Bare states pass through.
    Mirrored in hybrid_prompt and verification/evidence — keep in sync."""
    if (
        isinstance(doc, dict)
        and isinstance(doc.get("state"), (dict, list))
        and set(doc) <= {"schema", "state"}
    ):
        return doc["state"]
    if (
        isinstance(doc, dict)
        and isinstance(doc.get("apps"), dict)
        and set(doc) <= {"apps"}
    ):
        # The hub fills a slot it could not fetch with {"error": ...} so the
        # combined document stays valid JSON. Grading through that hole scores
        # every criterion of the missing app 0.0 for an INFRASTRUCTURE reason,
        # which is indistinguishable from the task being hard — say so instead.
        missing = sorted(
            name for name, sub in doc["apps"].items()
            if isinstance(sub, dict) and "error" in sub and "state" not in sub
        )
        if missing:
            raise ValueError(
                "combined /api/state is incomplete: the hub could not fetch "
                + ", ".join(missing)
                + " — refusing to grade, because every criterion on "
                + ("those apps" if len(missing) > 1 else "that app")
                + " would score 0.0 for an infrastructure reason"
            )
        return {name: _bind_state(sub) for name, sub in doc["apps"].items()}
    return doc


def make_checker(state_path: Path):
    """Returns check(str) -> float for the snapshot's format."""
    if state_path.suffix == ".db":
        uri = f"file:{state_path}?mode=ro"

        def _sql(check: str) -> float:
            with sqlite3.connect(uri, uri=True) as conn:
                row = conn.execute(check).fetchone()
            return 1.0 if row and row[0] else 0.0

        return _sql

    state = _bind_state(json.loads(state_path.read_text()))

    def _expr(check: str) -> float:
        # state goes in GLOBALS, not locals: comprehension bodies run in their
        # own scope that resolves free names via globals only, so a locals-bound
        # state raises NameError inside `any(... for x in ... if state[...])`.
        result = eval(  # noqa: S307 — LLM-authored data, same trust level as the
            # bundle's own test.sh; namespace restricted to the state + list builtins
            check, {"__builtins__": EXPR_BUILTINS, "state": state},
        )
        return 1.0 if result else 0.0

    return _expr


def _criterion_entries(details) -> list[dict]:
    """Per-criterion entries from reward-details.json, tolerant of shape.

    Mirrors app/jobs/subjective_grading.py:_criterion_entries — real rewardkit
    output can nest everything under a "reward" object, hence the recursion.
    """
    if isinstance(details, list):
        return [c for c in details if isinstance(c, dict)]
    if isinstance(details, dict):
        for key in ("criteria", "criterion", "results", "evaluation_results"):
            if isinstance(details.get(key), list):
                return [c for c in details[key] if isinstance(c, dict)]
        nested = details.get("reward")
        if isinstance(nested, dict):
            return _criterion_entries(nested)
    return []


def _judge_artifact_issue(details) -> tuple[str, bool] | None:
    """Return ``(reason, retryable)`` when RewardKit did not produce a real verdict.

    RewardKit currently exits zero when its Codex judge hits the timeout and writes
    zeroes for every affected criterion.  Those zeroes are infrastructure output,
    not a task score.  The judge can also follow the prompt's ABSTAIN rule when an
    evidence snapshot is unavailable; that is fail-closed but not retryable here,
    because rerunning the model cannot recreate missing evidence.
    """
    payload = details.get("reward", details) if isinstance(details, dict) else None
    if not isinstance(payload, dict):
        return "judge details have no reward object", True

    entries = _criterion_entries(details)
    if not entries:
        return "judge returned no criterion results", True

    warnings = payload.get("warnings") or []
    if isinstance(warnings, str):
        warnings = [warnings]
    for warning in warnings:
        text = str(warning)
        lowered = text.lower()
        if any(token in lowered for token in (
            "timed out", "timeout", "rate limit", "429", "overloaded",
            "temporarily unavailable", "service unavailable", "gateway",
        )):
            return f"judge warning: {text}", True

    for entry in entries:
        reasoning = str(entry.get("reasoning") or "")
        if "abstain" in reasoning.lower():
            return f"judge abstained for {entry.get('name', 'unknown criterion')}: {reasoning}", False
        if entry.get("error"):
            return (
                f"judge error for {entry.get('name', 'unknown criterion')}: {entry['error']}",
                True,
            )
    return None


def _bounded_env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        value = default
    return min(max(value, minimum), maximum)


def _bounded_env_float(name: str, default: float, minimum: float, maximum: float) -> float:
    try:
        value = float(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        value = default
    return min(max(value, minimum), maximum)


def _run_judge(tests_dir: Path, judge_criteria: list[dict], workdir: Path) -> dict[str, float]:
    """Grade judge-only criteria via rewardkit; returns {name: score in [0,1]}."""
    # RE-RUNNABLE: the loop grades the same task several times (one benchmark
    # round per hardening pass) and the harness keeps the run directory between
    # rounds (KEEP_ARTIFACTS), so this path already exists from the previous
    # round. A bare mkdir() raised FileExistsError, grade.py exited rc=1, no
    # reward.json was written, and the round silently scored off the PREVIOUS
    # round's leftovers. Clear rather than exist_ok: a stale criteria file or a
    # stale reward-details.json is a wrong grade, which is worse than a crash.
    judge_dir = workdir / "judge_tests"
    if judge_dir.exists():
        shutil.rmtree(judge_dir)
    judge_dir.mkdir(parents=True)
    # judge-only criteria file: reuse the bundle's [judge]/[scoring] header verbatim
    src = (tests_dir / "reward_criteria.toml").read_text()
    header = src.split("[[criterion]]", 1)[0]
    blocks = []
    for c in judge_criteria:
        lines = ['[[criterion]]', f'name = {json.dumps(c["name"])}',
                 f'description = {json.dumps(c["description"])}',
                 f'type = {json.dumps(c.get("type", "binary"))}', f'weight = {c.get("weight", 1.0)}']
        if c.get("type") == "numeric":
            lines += [f'min = {c.get("min", 0)}', f'max = {c.get("max", 100)}']
        blocks.append("\n".join(lines))
    (judge_dir / "reward_criteria.toml").write_text(header + "\n\n".join(blocks) + "\n")
    shutil.copy(tests_dir / "judge_prompt.md", judge_dir / "judge_prompt.md")

    out = workdir / "judge_out"
    cmd = os.environ.get("REWARDKIT_CMD", "uvx --from harbor-rewardkit rewardkit").split()
    cmd += [str(judge_dir), "--workspace", str(workdir), "--output", str(out / "reward.json"),
            "--judge", os.environ.get("REWARDKIT_JUDGE", "codex")]
    max_retries = _bounded_env_int(
        "REWARDKIT_MAX_RETRIES", DEFAULT_JUDGE_MAX_RETRIES, 0, 10)
    backoff = _bounded_env_float(
        "REWARDKIT_RETRY_BACKOFF_SECONDS",
        DEFAULT_JUDGE_RETRY_BACKOFF_SECONDS, 0.0, 300.0)
    process_timeout = _bounded_env_int(
        "REWARDKIT_PROCESS_TIMEOUT_SECONDS",
        DEFAULT_JUDGE_PROCESS_TIMEOUT_SECONDS, 60, 7200)
    total_attempts = max_retries + 1
    expected = {str(item["name"]) for item in judge_criteria}
    last_issue = "judge did not run"

    for attempt in range(1, total_attempts + 1):
        if out.exists():
            shutil.rmtree(out)  # never read a previous attempt's partial verdict
        out.mkdir(parents=True)
        retryable = True
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=process_timeout,
                check=False)
            if proc.returncode != 0:
                diagnostic = (proc.stderr or proc.stdout or "no output")[-600:]
                last_issue = f"rewardkit exited rc={proc.returncode}: {diagnostic}"
            else:
                details_path = out / "reward-details.json"
                if not details_path.is_file():
                    last_issue = "rewardkit produced no reward-details.json"
                else:
                    try:
                        details = json.loads(details_path.read_text())
                    except (OSError, json.JSONDecodeError) as exc:
                        last_issue = f"invalid reward-details.json: {exc}"
                    else:
                        artifact_issue = _judge_artifact_issue(details)
                        if artifact_issue is not None:
                            last_issue, retryable = artifact_issue
                        else:
                            scores: dict[str, float] = {}
                            for item in _criterion_entries(details):
                                raw = item.get("value", item.get("score", item.get("reward", 0.0)))
                                lo, hi = item.get("min"), item.get("max")
                                value = float(raw)
                                if lo is not None and hi is not None and hi > lo:
                                    value = (value - lo) / (hi - lo)
                                scores[str(item["name"])] = max(0.0, min(1.0, value))
                            missing = sorted(expected - set(scores))
                            if not missing:
                                return scores
                            last_issue = f"judge returned no score for: {', '.join(missing)}"
        except subprocess.TimeoutExpired:
            last_issue = f"rewardkit process timed out after {process_timeout}s"
        except (OSError, ValueError, TypeError) as exc:
            last_issue = f"rewardkit output failure: {type(exc).__name__}: {exc}"

        if retryable and attempt < total_attempts:
            delay = backoff * (2 ** (attempt - 1))
            print(
                f"JUDGE RETRY {attempt}/{max_retries}: {last_issue}; "
                f"backing off {delay:g}s",
                file=sys.stderr,
                flush=True,
            )
            if delay:
                time.sleep(delay)
            continue
        qualifier = f" after {attempt} attempt{'s' if attempt != 1 else ''}"
        raise RuntimeError(f"judge infrastructure failure{qualifier}: {last_issue}")

    raise RuntimeError(f"judge infrastructure failure: {last_issue}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tests-dir", default=str(Path(__file__).resolve().parent))
    ap.add_argument("--evidence-root", default=os.environ.get("EVIDENCE_ROOT", "/tmp/grading"))
    ap.add_argument("--output-dir", default="/logs/verifier")
    args = ap.parse_args()

    tests_dir = Path(args.tests_dir)
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    reward_path = out_dir / "reward.json"
    breakdown_path = out_dir / "reward-breakdown.json"
    reward_path.unlink(missing_ok=True)
    breakdown_path.unlink(missing_ok=True)

    try:
        criteria = tomllib.loads((tests_dir / "reward_criteria.toml").read_text())["criterion"]
        run_check = make_checker(_find_final_state(Path(args.evidence_root)))

        breakdown = []
        judge_needed = [c for c in criteria if not c.get("check")]
        judge_scores = (
            _run_judge(tests_dir, judge_needed, out_dir / "work") if judge_needed else {}
        )
        for c in criteria:
            if c.get("check"):
                score, source = run_check(c["check"]), "programmatic"
            else:
                if c["name"] not in judge_scores:
                    raise RuntimeError(
                        f"judge returned no score for criterion {c['name']!r}"
                    )
                score, source = judge_scores[c["name"]], "judge"
            breakdown.append({
                "name": c["name"], "score": score, "source": source,
                "weight": float(c.get("weight", 1.0)),
            })

        wsum = sum(b["weight"] for b in breakdown) or 1.0
        reward = sum(b["score"] * b["weight"] for b in breakdown) / wsum
        reward_path.write_text(json.dumps({"reward": reward}))
        breakdown_path.write_text(json.dumps(breakdown, indent=2))
        print(f"reward={reward:.3f} ({len(breakdown)} criteria, "
              f"{sum(1 for b in breakdown if b['source'] == 'judge')} judged)")
        return 0
    except Exception as exc:  # noqa: BLE001 — infra failure must not read as 0.0
        reward_path.unlink(missing_ok=True)
        breakdown_path.unlink(missing_ok=True)
        print(f"GRADER FAILURE: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
