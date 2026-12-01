"""grade_task: same contract as the clones' grader/core.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any


def grade_task(*, task_id: str, model_response: str, current_state: dict, tasks_dir: Path | None = None) -> dict:
    root = Path(tasks_dir) if tasks_dir else Path(__file__).parent / "staging"
    path = root / task_id / "grader.py"
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result: Any = module.grader_fn(model_response=model_response, current_state=current_state)
    if isinstance(result, dict) and "reward" in result and "metadata" in result:
        return result
    score = float(result.get("score", result.get("reward", 0.0))) if isinstance(result, dict) else float(result or 0)
    return {"reward": score, "metadata": result if isinstance(result, dict) else {"score": score}}
