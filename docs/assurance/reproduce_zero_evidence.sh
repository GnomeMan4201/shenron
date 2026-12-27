#!/usr/bin/env bash
# Show that --validate scored 100% with no evidence before c3c1124 (2026-06-22).
#
# Run from a full clone. Needs git, python3 and PyYAML. It uses a temporary
# checkout and home directory, and leaves the repository unchanged.
#   docs/assurance/reproduce_zero_evidence.sh [commit]
set -euo pipefail
commit=${1:-61e4f6c}   # the commit the APT kill chain article was written from
repo=$(git rev-parse --show-toplevel)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/src" "$work/home/SHENRON/logs"
git -C "$repo" archive "$commit" | tar -x -C "$work/src"
cd "$work/src"
export HOME="$work/home" SHENRON_HOME="$work/home/SHENRON"
"${PYTHON:-python3}" shenron.py --scenario apt_kill_chain --dry-run > /dev/null
log="$SHENRON_HOME/logs/simulation_artifacts.jsonl"
echo "commit:           $commit"
echo "evidence records: $( [ -f "$log" ] && wc -l < "$log" || echo 0 )"
"${PYTHON:-python3}" shenron.py --validate | grep -E "COVERAGE|VERDICT"
