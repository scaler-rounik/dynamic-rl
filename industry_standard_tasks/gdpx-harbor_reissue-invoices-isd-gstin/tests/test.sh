#!/bin/bash
# Deterministic checks D1-D8 (tests/check.py). Reward = fraction passed (GDPx-style partial; binary = 1.0 only).
mkdir -p /logs/verifier
python3 -c "import openpyxl" 2>/dev/null || pip install -q openpyxl
python3 /tests/check.py /app/workspace/deliverables /tests/expected.json > /logs/verifier/check_output.txt 2>&1
cat /logs/verifier/check_output.txt
python3 - <<'PY' > /logs/verifier/reward.txt
import re
t=open('/logs/verifier/check_output.txt').read(); m=re.search(r'passed (\d+)/(\d+)',t)
print(round(int(m.group(1))/int(m.group(2)),4) if m else 0.0)
PY
cat /logs/verifier/reward.txt
