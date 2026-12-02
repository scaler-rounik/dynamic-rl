#!/usr/bin/env python3
"""Turn the judge's per-criterion verdicts into the task score: the weighted mean of PASS verdicts,
the same aggregation as the original rewardkit rubric (weighted_mean of binary criteria)."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import judge_reply as jr  # noqa: E402


def main() -> int:
    criteria = json.loads((HERE / "criteria.json").read_text())
    weights = {c["name"]: float(c["weight"]) for c in criteria}
    try:
        verdict, source = jr.judge_json("verdict.json", "criteria")
    except jr.ContractError as error:
        return jr.fail_contract(error)
    items = verdict.get("criteria")
    if not isinstance(items, list):
        return jr.fail_contract(jr.ContractError("criteria_not_a_list"))
    seen = {}
    for item in items:
        if isinstance(item, dict) and item.get("name") in weights:
            seen[item["name"]] = str(item.get("verdict", "")).strip().upper()
    missing = [n for n in weights if n not in seen]
    if missing:
        return jr.fail_contract(jr.ContractError("missing_criteria", missing=missing[:10], count=len(missing)))
    bad = {n: v for n, v in seen.items() if v not in ("PASS", "FAIL", "ABSTAIN")}
    if bad:
        return jr.fail_contract(jr.ContractError("invalid_verdicts", values=dict(list(bad.items())[:5])))
    total = sum(weights.values())
    earned = sum(w for n, w in weights.items() if seen[n] == "PASS")
    score = earned / total if total else 0.0
    counts = {k: sum(v == k for v in seen.values()) for k in ("PASS", "FAIL", "ABSTAIN")}
    jr.write_output(score, {"judge_output_source": source, "verdicts": seen, "counts": counts},
                    {"passed": counts["PASS"], "failed": counts["FAIL"], "abstained": counts["ABSTAIN"]})
    return 0


if __name__ == "__main__":
    os.environ.setdefault("SCORER_OUTPUT_FILE", "/tmp/scorer_output.json")
    raise SystemExit(main())
