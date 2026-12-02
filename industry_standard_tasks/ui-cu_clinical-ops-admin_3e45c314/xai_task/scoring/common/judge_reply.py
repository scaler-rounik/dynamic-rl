"""Shared plumbing for the AGENTIC_JUDGE parse scripts.

The executor runs a parse script after the judge harness finishes, with
``JUDGE_REPLY_FILE`` (the judge's final reply), ``AGENTIC_JUDGE_WORKDIR`` (the
per-sample scratch directory the judge was told about) and
``SCORER_OUTPUT_FILE`` (where ScoredScript JSON must land) in the environment.

Exit codes follow the executor contract: 0 is a valid score, 1 means the judge
broke the scoring contract (the sample is discarded), anything else is a
verifier-side failure.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

CONTRACT_EXIT = 1
INFRA_EXIT = 2

MAX_EVIDENCE_CHARS = 500
MAX_REASONING_CHARS = 300


class ContractError(Exception):
    """The judge reply cannot be turned into a valid score."""

    def __init__(self, reason: str, **details: Any) -> None:
        super().__init__(reason)
        self.reason = reason
        self.details = details


def output_path() -> Path:
    return Path(os.environ.get("SCORER_OUTPUT_FILE", "/tmp/scorer_output.json"))


def workdir() -> Path | None:
    raw = os.environ.get("AGENTIC_JUDGE_WORKDIR", "").strip()
    return Path(raw) if raw else None


def read_reply() -> str:
    raw = os.environ.get("JUDGE_REPLY_FILE", "").strip()
    if not raw or not os.path.isfile(raw):
        return ""
    return Path(raw).read_text(encoding="utf-8", errors="replace")


def read_json(path: Path) -> Any | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return None


def write_output(score: float, metadata: dict[str, Any], metrics: dict[str, float] | None = None) -> None:
    payload: dict[str, Any] = {"score": float(score), "metadata": metadata}
    if metrics:
        payload["metrics"] = {name: float(value) for name, value in metrics.items()}
    path = output_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def fail_contract(error: ContractError, extra: dict[str, Any] | None = None) -> int:
    metadata: dict[str, Any] = {"reason": error.reason, **error.details, **(extra or {})}
    write_output(0.0, metadata)
    print(f"judge contract failure: {error.reason} {json.dumps(error.details, default=str)[:800]}", file=sys.stderr)
    return CONTRACT_EXIT


def _extract_json_object(text: str) -> dict[str, Any] | None:
    depth = 0
    in_string = False
    escape_next = False
    for index, char in enumerate(text):
        if escape_next:
            escape_next = False
            continue
        if char == "\\" and in_string:
            escape_next = True
            continue
        if char == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                try:
                    parsed = json.loads(text[: index + 1])
                except json.JSONDecodeError:
                    return None
                return parsed if isinstance(parsed, dict) else None
    return None


def _strip_fences(text: str) -> str:
    return re.sub(r"```(?:json)?", "", text)


def find_json_with_key(text: str, key: str) -> dict[str, Any] | None:
    """Return the last JSON object in ``text`` that carries ``key``."""
    text = _strip_fences(text)
    pattern = re.compile(r"\{[^{}]*\"" + re.escape(key) + r"\"\s*:", re.DOTALL)
    for match in reversed(list(pattern.finditer(text))):
        parsed = _extract_json_object(text[match.start() :])
        if parsed is not None and key in parsed:
            return parsed
    for match in reversed(list(re.finditer(r"\{[\s\S]*?\}", text))):
        try:
            parsed = json.loads(match.group(0))
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict) and key in parsed:
            return parsed
    return None


def judge_json(file_name: str, key: str) -> tuple[dict[str, Any], str]:
    """Locate the judge's JSON: the scratch-dir file first, then the reply text."""
    scratch = workdir()
    if scratch is not None:
        parsed = read_json(scratch / file_name)
        if isinstance(parsed, dict) and key in parsed:
            return parsed, f"workdir:{file_name}"
    reply = read_reply()
    if not reply.strip():
        raise ContractError("empty_judge_reply")
    parsed = find_json_with_key(reply, key)
    if parsed is None:
        raise ContractError("no_json_in_reply", key=key, reply_chars=len(reply))
    return parsed, "reply"


def evidence_terms(text: str) -> set[str]:
    split_camel = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    split_camel = re.sub(r"[_-]+", " ", split_camel)
    return {term.lower() for term in re.findall(r"[A-Za-z][A-Za-z0-9_]{2,}", split_camel)}


def item_max_score(item: dict[str, Any]) -> int:
    for key in ("max_score", "score"):
        if key in item:
            try:
                return int(item.get(key) or 0)
            except (TypeError, ValueError):
                return 0
    return 0


def clamp_awarded(raw: object, max_score: int) -> int:
    low, high = min(0, max_score), max(0, max_score)
    try:
        return max(low, min(high, int(raw)))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0


def collect_scores(
    entries: object,
    items: list[dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Normalize judge entries onto the rubric; returns (by_id, unknown_ids)."""
    if not isinstance(entries, list):
        raise ContractError("scores_not_a_list")
    by_rubric = {item["rubric_item_id"]: item for item in items}
    collected: dict[str, dict[str, Any]] = {}
    unknown: list[str] = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise ContractError("score_entry_not_an_object")
        rubric_id = str(entry.get("rubric_item_id", ""))
        item = by_rubric.get(rubric_id)
        if item is None:
            unknown.append(rubric_id)
            continue
        max_score = item_max_score(item)
        collected[rubric_id] = {
            "rubric_item_id": rubric_id,
            "criterion": item.get("criterion", ""),
            "evidence_source": item.get("evidence_source", ""),
            "max_score": max_score,
            "score_awarded": clamp_awarded(entry.get("score_awarded", 0), max_score),
            "evidence": str(entry.get("evidence", ""))[:MAX_EVIDENCE_CHARS],
            "reasoning": str(entry.get("reasoning", ""))[:MAX_REASONING_CHARS],
            "screenshot_paths": [
                str(path) for path in entry.get("screenshot_paths", []) or [] if isinstance(path, str)
            ],
        }
    return collected, unknown


def totals(scored: dict[str, dict[str, Any]], items: list[dict[str, Any]]) -> tuple[int, int]:
    total = sum(int(scored[item["rubric_item_id"]]["score_awarded"]) for item in items)
    maximum = sum(item_max_score(item) for item in items if item_max_score(item) > 0)
    return total, maximum


def tail(path: Path, max_chars: int = 4000) -> str:
    if not path.is_file():
        return ""
    data = path.read_bytes()
    return data[-max_chars * 4 :].decode("utf-8", errors="replace")[-max_chars:]
