#!/usr/bin/env bash
# Prove a clone works with no LLM key: init, check, live run, two seed-42 episodes (identical), replay, reset.
#   scripts/nokey_check.sh <clone> [episode_start_iso]
# OPENAI_API_KEY is set to empty, which the driver treats exactly like "no key" (the .env value is not used).
set -uo pipefail
CLONE=${1:?clone}; START=${2:-}
cd "$(dirname "$0")/.."
export OPENAI_API_KEY=""
WD=.venv/bin/wd
S=${START:+--start $START}
echo "== $CLONE without an LLM key"
$WD llm test | head -1
$WD init "$CLONE" | grep -E "^rl_|talk|^learned|^protected" | cut -c1-150
$WD check "$CLONE" | tail -1
$WD run "$CLONE" --mode live --speed 60 --duration 2m --seed 3 --quiet | grep -E '"ok"|world_changes|recorded' | tr -s ' '
LIVE=$(ls -td runs/"$CLONE"-live-s3-* | head -1); $WD reset "$(basename "$LIVE")" | cut -c1-120
$WD run "$CLONE" --mode episode --seed 42 --duration 1h --instant $S --quiet >/dev/null
A=$(ls -td runs/"$CLONE"-episode-s42-* | head -1); $WD reset --all "$(basename "$A")" >/dev/null
$WD run "$CLONE" --mode episode --seed 42 --duration 1h --instant $S --quiet >/dev/null
B=$(ls -td runs/"$CLONE"-episode-s42-* | head -1)
if cmp -s "$A/checksums.json" "$B/checksums.json"; then echo "episode seed 42 twice: IDENTICAL changes"; else echo "episode seed 42 twice: DIFFERENT"; fi
grep -l '"source": "llm"' "$B/events.jsonl" >/dev/null && echo "LLM text used (unexpected)" || echo "no LLM text used"
$WD replay "$(basename "$B")" | grep -E "events_applied|mismatched|matches" | tr -s ' '
$WD reset "$(basename "$B")" | cut -c1-120
