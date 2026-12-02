"""Statistics for repeated task runs (an evaluation): the measures industry benchmarks report.

- pass@1: the share of runs that succeed (a run succeeds when the grader's reward is 1.0).
- pass@k: the chance that at least one of k runs succeeds. Unbiased estimate from n >= k runs with c successes
  (Chen et al. 2021, HumanEval): 1 - C(n-c, k) / C(n, k).
- pass^k: the chance that all k runs succeed, i.e. the agent is reliable (tau-bench, Yao et al. 2024):
  C(c, k) / C(n, k).
- standard error (SE) of pass@1: for one task, the binomial SE sqrt(p (1 - p) / n); across tasks, the clustered SE
  of the mean of the task means, sd(task means) / sqrt(T) (each task is one cluster of runs; "Adding error bars to
  evals", Miller 2024).
- difficulty band from the pass rate (Terminal-Bench style): easy >= 2/3, medium >= 1/3, hard > 0, unsolved = 0.
"""

from __future__ import annotations

import math
from typing import Any, Iterable

SUCCESS = 1.0 - 1e-9


def success(reward: float | None) -> bool:
    return reward is not None and float(reward) >= SUCCESS


def pass_at_k(n: int, c: int, k: int) -> float | None:
    """At least one of k runs succeeds (n runs, c successes). None when n < k."""
    if n <= 0 or k <= 0 or k > n:
        return None
    if n - c < k:
        return 1.0
    return 1.0 - math.comb(n - c, k) / math.comb(n, k)


def pass_hat_k(n: int, c: int, k: int) -> float | None:
    """All of k runs succeed (n runs, c successes). None when n < k."""
    if n <= 0 or k <= 0 or k > n:
        return None
    return math.comb(c, k) / math.comb(n, k)


def binomial_se(p: float, n: int) -> float | None:
    return math.sqrt(p * (1.0 - p) / n) if n > 0 else None


def clustered_se(means: list[float]) -> float | None:
    """SE of the mean of per-task means (tasks are the clusters)."""
    t = len(means)
    if t < 2:
        return None
    m = sum(means) / t
    var = sum((x - m) ** 2 for x in means) / (t - 1)
    return math.sqrt(var / t)


def band(p: float | None) -> str | None:
    if p is None:
        return None
    if p >= 2 / 3:
        return "easy"
    if p >= 1 / 3:
        return "medium"
    return "hard" if p > 0 else "unsolved"


def summarize(rewards: Iterable[float | None], k: int) -> dict[str, Any]:
    """Stats for one task's runs: rewards of finished runs (None = no result, left out)."""
    rs = [float(r) for r in rewards if r is not None]
    n = len(rs)
    c = sum(success(r) for r in rs)
    p = c / n if n else None
    return {"n": n, "successes": c, "pass1": p, "se": binomial_se(p, n) if p is not None else None,
            "mean_reward": sum(rs) / n if n else None,
            "pass_at_k": pass_at_k(n, c, min(k, n)) if n else None,
            "pass_hat_k": pass_hat_k(n, c, min(k, n)) if n else None,
            "k_used": min(k, n),
            "pass_hat_curve": [pass_hat_k(n, c, j) for j in range(1, n + 1)],
            "band": band(p)}


def aggregate(per_task: list[dict[str, Any]], k: int) -> dict[str, Any]:
    """Macro averages over tasks (each task weighs the same) with the clustered SE."""
    done = [t for t in per_task if t.get("n")]
    if not done:
        return {"tasks": 0, "pass1": None, "se": None, "pass_at_k": None, "pass_hat_k": None, "runs": 0,
                "pass_hat_curve": [], "bands": {}}
    means = [t["pass1"] for t in done]
    curve_len = min(len(t["pass_hat_curve"]) for t in done)
    curve = [sum(t["pass_hat_curve"][j] for t in done) / len(done) for j in range(curve_len)]
    bands: dict[str, int] = {}
    for t in done:
        bands[t["band"]] = bands.get(t["band"], 0) + 1
    full = [t for t in done if t["n"] >= k]
    return {"tasks": len(done), "runs": sum(t["n"] for t in done), "pass1": sum(means) / len(means),
            "se": clustered_se(means),
            "pass_at_k": sum(t["pass_at_k"] for t in full) / len(full) if full else None,
            "pass_hat_k": sum(t["pass_hat_k"] for t in full) / len(full) if full else None,
            "tasks_with_k_runs": len(full), "pass_hat_curve": curve, "bands": bands}
