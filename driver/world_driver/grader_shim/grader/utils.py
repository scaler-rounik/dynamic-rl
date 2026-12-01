"""run_evaluation_criteria: same contract as the clones' grader/utils.py (each criterion scores 0.0 or 1.0)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def run_evaluation_criteria(*, model_response: str, current_state: dict, eval_globals: dict,
                            evaluation_criterias: list | None = None, **kwargs: Any) -> dict:
    criterias = evaluation_criterias
    if criterias is None:
        aux = Path(eval_globals["__file__"]).with_name("auxiliary_data.json")
        criterias = json.loads(aux.read_text()).get("evaluation_criterias") or []
    if not criterias:
        raise RuntimeError("No evaluation criteria configured for grader.")
    results = []
    for c in criterias:
        fn = eval_globals.get(c.get("eval_function_name"))
        if not callable(fn):
            raise RuntimeError(f"Evaluation function {c.get('eval_function_name')!r} is not defined")
        score = 1.0 if float(fn(model_response=model_response, current_state=current_state, **kwargs)) == 1.0 else 0.0
        results.append({"name": c.get("name"), "eval_function": c.get("eval_function_name"), "score": score,
                        "passed": score == 1.0})
    avg = sum(r["score"] for r in results) / len(results)
    return {"reward": avg, "metadata": {"evaluation_results": results, "total_evaluations": len(results),
                                        "passed_evaluations": sum(r["passed"] for r in results),
                                        "average_score": avg}}


__all__ = ["run_evaluation_criteria"]
