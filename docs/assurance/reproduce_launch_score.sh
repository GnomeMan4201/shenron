#!/usr/bin/env bash
# Show that v0.1.0 scored the launch article's scenario 31/31 with no evidence.
#
# Run from a full clone. Needs git and python3. It calls only the v0.1.0 scoring
# function; no simulation layer runs. The repository is left unchanged.
set -euo pipefail
repo=$(git rev-parse --show-toplevel)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
git -C "$repo" archive v0.1.0 core/validation core/reports core/config.py core/__init__.py \
    scenarios shenron_manifest.json 2>/dev/null | tar -x -C "$work" \
    || { echo "could not read the v0.1.0 tag; run: git fetch --tags" >&2; exit 1; }
cd "$work"
SHENRON_HOME="$work/home" "${PYTHON:-python3}" - <<'PY'
import json
import sys
from collections import Counter

sys.path.insert(0, ".")
from core.validation.scorer import score_run

scenario = json.load(open("scenarios/examples/c2_shape_detection_test.json"))
run = {"phases": [{"layers_run": phase["layers"]} for phase in scenario["phases"].values()]}
statuses = Counter(result.status.name for result in score_run(run, []).results)
print("evidence records: 0")
print(f"expected:         {sum(statuses.values())}")
print(f"matched:          {statuses['PASS']}")
PY
