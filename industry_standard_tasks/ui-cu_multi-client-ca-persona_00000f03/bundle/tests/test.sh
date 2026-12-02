#!/usr/bin/env bash
set -euo pipefail

# The SQLite conversion lives in run.sh, after the uvx bootstrap. It used to run
# here, one line before `exec`, which is one line BEFORE run.sh installs uvx —
# so it never ran at all (185/185 of the 2026-10-04 cohort logged
# `uvx: command not found` and `|| true` ate it). All this script owes run.sh is
# the bundle's own `apps` roster, which to_sqlite needs to refuse a partial
# database; the state paths it can glob for itself.
export REWARDKIT_STATE_EXPECT="adobe_acrobat,ms_excel"

exec bash /opt/harbor/rewardkit/run.sh
