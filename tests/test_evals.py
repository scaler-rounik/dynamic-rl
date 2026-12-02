"""Phase 1: statistics, the labelled reward breakdown, and evaluation reports (no clone, no LLM)."""

from __future__ import annotations

import json
import math
from types import SimpleNamespace

import pytest

from world_driver import evals, stats, taskrun
from world_driver.taskrun import reward_breakdown


def test_pass_at_k_and_pass_hat_k():
    # n=5 runs, c=2 successes
    assert stats.pass_at_k(5, 2, 1) == pytest.approx(0.4)
    assert stats.pass_at_k(5, 2, 2) == pytest.approx(1 - math.comb(3, 2) / math.comb(5, 2))  # 0.7
    assert stats.pass_at_k(5, 2, 4) == 1.0  # n - c < k: some success is certain
    assert stats.pass_hat_k(5, 2, 1) == pytest.approx(0.4)
    assert stats.pass_hat_k(5, 2, 2) == pytest.approx(1 / 10)
    assert stats.pass_hat_k(5, 2, 3) == 0.0
    assert stats.pass_hat_k(5, 5, 5) == 1.0 and stats.pass_at_k(5, 0, 5) == 0.0
    assert stats.pass_at_k(2, 1, 3) is None  # needs n >= k


def test_summarize_bands_and_clustered_se():
    s = stats.summarize([1.0, 1.0, 0.0, None, 0.5], k=3)  # None = no result, left out; 0.5 is not a success
    assert s["n"] == 4 and s["successes"] == 2 and s["pass1"] == 0.5
    assert s["se"] == pytest.approx(math.sqrt(0.25 / 4))
    assert s["band"] == "medium" and s["k_used"] == 3
    assert s["pass_hat_curve"][0] == pytest.approx(0.5) and s["pass_hat_curve"][-1] == 0.0
    assert stats.band(1.0) == "easy" and stats.band(0.2) == "hard" and stats.band(0.0) == "unsolved"
    agg = stats.aggregate([stats.summarize([1, 1, 1], 3), stats.summarize([0, 0, 0], 3)], 3)
    assert agg["pass1"] == 0.5 and agg["se"] == pytest.approx(0.5)  # sd([1, 0]) / sqrt(2)
    assert agg["pass_hat_k"] == 0.5 and agg["pass_at_k"] == 0.5 and agg["bands"] == {"easy": 1, "unsolved": 1}


def test_reward_breakdown_controls_gate():
    st = {"before": {"reward": 0.0}, "after": {"reward": 1.0, "criteria": [{"passed": True}, {"passed": False}]},
          "static": {"grade": {"reward": 1.0}},
          "controls": {"world_only": {"grade": {"reward": 0.0}}}}
    r = reward_breakdown(st)
    assert r == {"reward": 1.0, "success": 1.0, "criteria": 0.5, "goal_static": 1.0, "adapted": 1.0, "nop": 0.0,
                 "world_only": 0.0, "controls_ok": 1.0, "gated_reward": 1.0}
    st["controls"]["world_only"]["grade"]["reward"] = 1.0  # the world alone passes the grader: the task is broken
    r = reward_breakdown(st)
    assert r["controls_ok"] == 0.0 and r["gated_reward"] == 0.0 and r["reward"] == 1.0
    st2 = {"before": {"reward": 0.0}, "after": {"reward": 0.0}, "static": {"grade": {"reward": 1.0}}}
    r2 = reward_breakdown(st2)
    assert r2["adapted"] == 0.0 and r2["world_only"] is None and r2["controls_ok"] == 1.0  # only nop ran
    assert reward_breakdown({"before": {"reward": 0.0}, "after": {"reward": 0.0}})["adapted"] is None


def test_evaluation_report(tmp_path, monkeypatch):
    monkeypatch.setattr(taskrun, "TASKRUNS", tmp_path / "tasks")
    monkeypatch.setattr(evals, "TASKRUNS", tmp_path / "tasks")
    monkeypatch.setattr(evals, "EVALS", tmp_path / "evals")
    monkeypatch.setattr(evals, "RUNS_DIR", tmp_path)
    entry = SimpleNamespace(name="fake")
    tasks = [{"id": "aaaa1111", "feature": "Book"}, {"id": "bbbb2222", "feature": "Cancel"}]
    ev, runs = evals.create(entry, tasks, k=3, aims=["light"], base_seed=100, controls=True)
    assert len(runs) == 6 and len({r.id for r in runs}) == 6
    assert [r.seed for r in runs] == [100, 100, 101, 101, 102, 102]  # trial i uses base_seed + i for every task
    assert [r.controls for r in runs] == [True, True, False, False, False, False]  # controls in trial 1 only
    # finish the runs by hand: task A passes 3/3 (static 3/3), task B passes 1/3 (static 3/3), B's world-only passes
    results = {("aaaa1111", 1): 1.0, ("aaaa1111", 2): 1.0, ("aaaa1111", 3): 1.0,
               ("bbbb2222", 1): 0.0, ("bbbb2222", 2): 1.0, ("bbbb2222", 3): 0.0}
    for run, it in zip(runs, ev["runs"]):
        st = dict(run.state, status="done", before={"reward": 0.0}, after={"reward": results[(it["task_id"], it["trial"])]},
                  static={"grade": {"reward": 1.0}})
        if it["trial"] == 1:
            st["controls"] = {"world_only": {"grade": {"reward": 1.0 if it["task_id"] == "bbbb2222" else 0.0}}}
        st["reward"] = reward_breakdown(st)
        (run.dir / "run.json").write_text(json.dumps(st))
    rep = evals.report(evals.load(ev["id"]))
    assert rep["status"] == "done" and rep["progress"] == {"total": 6, "done": 6, "active": 0, "no_result": 0, "reasons": {}}
    light = rep["per_aim"]["light"]
    a, b = light["tasks"]
    assert a["dynamic"]["pass1"] == 1.0 and a["dynamic"]["pass_hat_k"] == 1.0 and a["controls"]["valid"] is True
    assert b["dynamic"]["pass1"] == pytest.approx(1 / 3) and b["dynamic"]["pass_at_k"] == 1.0
    assert b["dynamic"]["pass_hat_k"] == 0.0 and b["controls"]["valid"] is False and b["world_effect"] == pytest.approx(2 / 3)
    assert light["dynamic"]["pass1"] == pytest.approx(2 / 3) and light["static"]["pass1"] == 1.0
    assert light["controls"] == {"checked": 2, "valid": 1, "nop_passes": 0, "world_only_passes": 1}
    assert light["dynamic_valid_only"]["pass1"] == 1.0  # only task A counts when broken tasks are left out
    s = evals.summary(evals.load(ev["id"]))
    assert s["headline"]["light"]["valid"] == 1 and s["tasks"] == 2


def test_llm_failures_are_no_result_and_can_be_rerun(tmp_path, monkeypatch):
    monkeypatch.setattr(taskrun, "TASKRUNS", tmp_path / "tasks")
    monkeypatch.setattr(evals, "TASKRUNS", tmp_path / "tasks")
    monkeypatch.setattr(evals, "EVALS", tmp_path / "evals")
    monkeypatch.setattr(evals, "RUNS_DIR", tmp_path)
    entry = SimpleNamespace(name="fake")
    tasks = [{"id": "aaaa1111", "feature": "Book"}]
    ev, runs = evals.create(entry, tasks, k=3, aims=["light"], base_seed=5, controls=True)
    for run, it in zip(runs, ev["runs"]):
        st = dict(run.state, status="done", before={"reward": 0.0}, after={"reward": 1.0 if it["trial"] == 1 else 0.0})
        if it["trial"] == 2:  # an older run: the agent's LLM failed (401) but the run was graded 0
            st["agent"] = {"status": "llm-error"}
        if it["trial"] == 3:  # a newer run: the LLM failure is an error, no grade
            st = dict(run.state, status="failed", error_kind="llm", error="LLMUnavailable: 401")
        st["reward"] = reward_breakdown(st) if st["status"] == "done" else None
        (run.dir / "run.json").write_text(json.dumps(st))
    rep = evals.report(evals.load(ev["id"]))
    assert rep["progress"]["done"] == 1 and rep["progress"]["no_result"] == 2
    assert rep["progress"]["reasons"] == {"llm-error": 2}
    t = rep["per_aim"]["light"]["tasks"][0]
    assert t["dynamic"]["n"] == 1 and t["dynamic"]["pass1"] == 1.0  # the failed LLM runs do not count as 0
    new = evals.resume(evals.load(ev["id"]), entry, {"aaaa1111": tasks[0]})
    assert [r.state["trial"] for r in new] == [2, 3] and [r.seed for r in new] == [6, 7]  # same trials, same seeds
    assert not any(r.controls for r in new)  # trial 1 already measured the controls
    ev2 = evals.load(ev["id"])
    assert ev2["runs"][1]["replaced"] == [runs[1].id] and ev2["runs"][1]["run_id"] == new[0].id
