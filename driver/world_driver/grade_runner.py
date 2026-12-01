"""Grade one task in a subprocess: `python -I grade_runner.py <root> <task_dir> <model_response>`, state on stdin.

<root> holds a `grader/` package (a mirror of the clone's branch, or the driver's compatible shim). The task's own
grader.py runs through that package's `core.grade_task`, exactly as the clone's runner does. If grading raises,
the criteria are run one by one so the report says which one failed and why. Prints one JSON object.
Standalone on purpose: no world_driver imports, so the grader sees only its own package.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import traceback
from pathlib import Path


def _criteria_one_by_one(task_dir: Path, response: str, state: dict) -> list[dict]:
    spec = importlib.util.spec_from_file_location("grader_task_module", task_dir / "grader.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    aux = json.loads((task_dir / "auxiliary_data.json").read_text())
    out = []
    for c in aux.get("evaluation_criterias") or []:
        fn = getattr(module, c.get("eval_function_name") or "", None)
        try:
            score = 1.0 if float(fn(model_response=response, current_state=state)) == 1.0 else 0.0
            out.append({"name": c.get("name"), "eval_function": c.get("eval_function_name"), "score": score,
                        "passed": score == 1.0})
        except Exception as exc:
            out.append({"name": c.get("name"), "eval_function": c.get("eval_function_name"), "score": 0.0,
                        "passed": False, "error": f"{type(exc).__name__}: {exc}"})
    return out


def main() -> None:
    root, task_dir, response = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    sys.path.insert(0, str(root))
    state = json.load(sys.stdin)
    if isinstance(state, dict) and isinstance(state.get("state"), dict):
        state = state["state"]
    try:
        from grader.core import grade_task  # type: ignore

        result = grade_task(task_id=task_dir.name, model_response=response, current_state=state,
                            tasks_dir=task_dir.parent)
        meta = result.get("metadata") or {}
        print(json.dumps({"reward": float(result.get("reward", 0.0)),
                          "criteria": meta.get("evaluation_results") or [], "error": None}, default=str))
    except Exception as exc:
        err = f"{type(exc).__name__}: {exc}"
        tb = traceback.format_exc(limit=4)
        try:
            criteria = _criteria_one_by_one(task_dir, response, state)
        except Exception as exc2:
            criteria = [{"name": "grader", "score": 0.0, "passed": False, "error": f"{type(exc2).__name__}: {exc2}"}]
        reward = sum(c["score"] for c in criteria) / len(criteria) if criteria else 0.0
        print(json.dumps({"reward": reward, "criteria": criteria, "error": err, "traceback": tb[-1500:]}, default=str))


if __name__ == "__main__":
    main()
