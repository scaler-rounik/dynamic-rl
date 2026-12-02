#!/bin/sh
# capture.sh PHASE DIR MODE [APPS]  (run with sudo by the pre/post-rollout hooks)
# The app states the judge grades: the hub's GET /api/state, saved under /opt/task-evidence/apps/DIR/.
set -u
phase=$1; dir=/opt/task-evidence/apps/$2; mode=$3; apps=${4:-}
case $phase in initial|final) ;; *) echo "bad phase $phase" >&2; exit 2 ;; esac
mkdir -p "$dir"
i=0
until curl -sf -o /dev/null --max-time 30 http://app/api/health; do
  i=$((i+1)); [ $i -gt 300 ] && { echo "hub /api/health never answered" >&2; exit 1; }; sleep 2
done
tmp="$dir/.${phase}_state.part"
rm -f "$tmp"
# an app whose hub keeps /api/state behind HTTP Basic: app-cmd.sh made its key at app start (root-only file)
auth=
[ -r /run/task-state-auth ] && auth="Authorization: Basic $(cat /run/task-state-auth)"
case $mode in
  json)   curl -sfS --max-time 2400 ${auth:+-H "$auth"} http://app/api/state -o "$tmp" && mv "$tmp" "$dir/${phase}_state.json" ;;
  scoped) curl -sfS --max-time 2400 ${auth:+-H "$auth"} "http://app/api/state?apps=$apps" -o "$tmp" && mv "$tmp" "$dir/${phase}_state.json" ;;
  tables) python3 /opt/task/export_tables.py /app/backend/data/data.db /opt/task/tables.json "$tmp" && mv "$tmp" "$dir/${phase}_state.json" ;;
  sqlite) python3 -c 'import sqlite3, sys
src = sqlite3.connect("file:/app/backend/data/data.db?mode=ro", uri=True)
dst = sqlite3.connect(sys.argv[1])
src.backup(dst)
dst.close(); src.close()' "$tmp" && mv "$tmp" "$dir/${phase}_state.db" ;;
  db)     AUTH="$auth" python3 -c 'import os, sys, urllib.request
sys.path.insert(0, "/opt/task")
import snapshot_db
h = os.environ.get("AUTH", "")
req = urllib.request.Request("http://app/api/state", headers=dict([h.split(": ", 1)]) if h else {})
with urllib.request.urlopen(req, timeout=600) as src:
    print(snapshot_db.convert(src, sys.argv[1]))' "$tmp" && mv "$tmp" "$dir/${phase}_state.db" ;;
  *) echo "bad mode $mode" >&2; exit 2 ;;
esac
rc=$?
[ $rc = 0 ] || { echo "capture $phase ($mode) failed: $rc" >&2; rm -f "$tmp"; exit 1; }
# the initial snapshot can hold the answers: root-only while the agent works (user 2026-10-16); the final capture,
# after the rollout and before the judge, opens both snapshots to the judge
if [ $phase = initial ]; then chown -R root:root /opt/task-evidence; chmod -R go-rwx /opt/task-evidence
else chmod -R a+rX /opt/task-evidence; fi
ls -l "$dir"
