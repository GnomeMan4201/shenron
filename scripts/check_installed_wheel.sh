#!/usr/bin/env bash
# Use an installed SHENRON from an empty folder, away from the repository.
#   scripts/check_installed_wheel.sh /path/to/shenron /path/to/sigma/rules
set -u
shenron=$(realpath -s "$1"); rules=$(realpath "$2")
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
cd "$work" || exit 1
export SHENRON_HOME="$work/home"; unset PYTHONPATH
failed=0
expect() {  # expect STATUS TEXT COMMAND...
    want=$1 text=$2; shift 2
    out=$("$@" 2>&1); got=$?
    if [ "$got" -eq "$want" ] && grep -qF -- "$text" <<< "$out" && ! grep -q Traceback <<< "$out"
    then echo "ok    shenron ${*:2}"
    else echo "FAIL  shenron ${*:2}: exit $got, expected $want and '$text'"; tail -5 <<< "$out"; failed=1; fi
}
expect 0 "shenron" "$shenron" --version
expect 0 "61 ok  |  0 failed" "$shenron" run all
expect 0 "[PASS]" "$shenron" doctor
expect 0 "OUTPUT" "$shenron" campaign --scenario apt29-style --output c.jsonl
expect 0 "TRIGGERED" "$shenron" sigma validate-dir "$rules" --events c.jsonl
expect 1 "INCOMPLETE" "$shenron" artifact verify c.jsonl
expect 3 "Evidence" "$shenron" sigma validate-dir "$rules" --events missing.jsonl
# The wheel does not include the demo evidence. That must be an error, not a quiet success.
expect 3 "does not include it" "$shenron" quickstart
exit "$failed"
