#!/bin/sh
# Checks an installed SHENRON RPM. Run as a normal user:
#   sh packaging/check-installed.sh
set -u
guide=/usr/share/doc/shenron/RPM.md
demo=/usr/share/shenron/artifacts/demo/shenron_demo_run.jsonl
work=$(mktemp -d) || exit 1
trap 'rm -rf "$work"' EXIT
export SHENRON_HOME="$work/home"
cd "$work" || exit 1
failed=0
check() {
    label=$1; shift
    if "$@" >"$work/log" 2>&1; then echo "ok    $label"
    else echo "FAIL  $label"; tail -5 "$work/log"; failed=1; fi
}
prints() {
    text=$1; shift
    "$@" >"$work/out" 2>&1 && grep -qF -- "$text" "$work/out" || { cat "$work/out"; return 1; }
}
fails_with() {
    text=$1; shift
    if "$@" >"$work/out" 2>&1; then echo "unexpectedly succeeded"; return 1; fi
    grep -qF -- "$text" "$work/out" || { cat "$work/out"; return 1; }
}

exits() {
    want=$1; shift
    "$@" >"$work/out" 2>&1; got=$?
    [ "$got" -eq "$want" ] || { echo "exit $got, expected $want"; cat "$work/out"; return 1; }
}

check "guide is registered as documentation" sh -c "rpm -qd shenron | grep -qx $guide"
check "guide is readable" test -r "$guide"
check "safety documents are installed" test -r /usr/share/doc/shenron/docs/SAFETY_MODEL.md -a -r /usr/share/doc/shenron/docs/assurance/HISTORICAL_SAFETY_ADVISORY.md
check "installed files are unmodified" rpm -V shenron
check "both licenses are installed" sh -c 'test "$(rpm -qL shenron | wc -l)" -eq 2'

# What the guide says works
check "quickstart" shenron quickstart
check "campaign" shenron campaign --scenario apt29-style --output campaign.jsonl
check "campaign evidence is audited when allowed" prints "Safety: INCOMPLETE" shenron audit bundle --events campaign.jsonl --out audit --allow-incomplete
check "passing seed" shenron --validate-all-assumptions --seed 2026110500 --scope-dir scoped
check "failing seed fails and prints its replay command" fails_with "--seed 2026110506" shenron --validate-all-assumptions --seed 2026110506 --scope-dir scoped-negative
check "scenario" shenron --scenario recon_to_exfil
check "--report" shenron --report
check "dry run" shenron --scenario recon_to_exfil --dry-run
check "a dry run uses no evidence from earlier runs" prints "Evidence: 0 artifacts" shenron --report-v2
check "a run without evidence is not a pass" prints "Safety contract: NOT VERIFIED" shenron --report-v2
echo '{"layer":"<script>alert(1)</script>","simulation_only":true,"executable":true}' >unsafe.jsonl
check "HTML report flags unsafe evidence" prints "Safety: UNSAFE" shenron report html --events unsafe.jsonl
check "HTML report escapes evidence" sh -c "ls reports/*.html && ! grep -l '<script>alert' reports/*.html"
check "run all, 61 layers" prints "61 ok  |  0 failed" shenron run all
check "doctor" shenron doctor
valid_json() { "$@" 2>/dev/null | python3 -c 'import json, sys; json.load(sys.stdin)'; }
check "validate prints valid JSON" valid_json shenron validate --rules /usr/share/shenron/sigma/rules/c2 --no-mutations --format json
check "doctor prints valid JSON" valid_json shenron doctor --json
runs_do_not_mix() {
    export SHENRON_HOME="$work/shared"
    shenron --scenario apt_kill_chain >one 2>&1 & first=$!
    shenron --scenario apt_kill_chain >two 2>&1 || return 1
    wait "$first" || return 1
    python3 - "$SHENRON_HOME/logs" <<'PY'
import json, os, sys
logs = sys.argv[1]
spans = sorted((r["artifact_evidence"]["start"], r["artifact_evidence"]["end"])
               for r in map(json.loads, open(logs + "/scenario_timelines.jsonl")) if "artifact_evidence" in r)
size = os.path.getsize(logs + "/simulation_artifacts.jsonl")
assert len(spans) == 2 and spans[0][0] == 0 and spans[0][1] == spans[1][0] and spans[1][1] == size, (spans, size)
PY
}
( runs_do_not_mix ) >"$work/log" 2>&1 && echo "ok    simultaneous runs keep separate evidence" || {
    echo "FAIL  simultaneous runs keep separate evidence"; tail -5 "$work/log"; failed=1; }

check "legacy Sigma command uses pySigma" prints "'TRIGGERED': 3," shenron --validate-sigma-dir /usr/share/shenron/sigma/rules --events "$demo"
check "modern Sigma command agrees" prints "'TRIGGERED': 3," shenron sigma validate-dir /usr/share/shenron/sigma/rules --events "$demo" --match-mode strict
for example in /usr/share/shenron/scenarios/examples/*.json; do
    check "example $(basename "$example")" shenron --scenario "$example"
done

all_layers_clean() {
    python3 - "$SHENRON_HOME/logs/layer_executions.jsonl" <<'PY'
import json, sys
runs = [json.loads(line) for line in open(sys.argv[1])]
unsafe = [r["layer"] for r in runs if not r["completed"] or any(r.get("observed", r.get("attempted")).values())]
assert len({r["layer"] for r in runs}) == 61 and not unsafe, unsafe
PY
}
check "all 61 layers were observed without prohibited actions" all_layers_clean
check "version" prints "shenron 0.4.5" shenron --version

# What the guide says fails
check "campaign evidence is refused by default" fails_with "add --allow-incomplete" shenron audit bundle --events campaign.jsonl --out audit-refused
check "campaign evidence is not called verified" fails_with "[VERDICT]     INCOMPLETE" shenron --verify-safety campaign.jsonl
check "--validate below PASS exits 1" exits 1 shenron --validate
check "missing evidence exits 3" exits 3 shenron sigma validate-dir /usr/share/shenron/sigma/rules --events missing.jsonl
echo '{broken' >corrupt.jsonl
check "corrupt evidence exits 3" exits 3 shenron sigma validate-dir /usr/share/shenron/sigma/rules --events corrupt.jsonl
check "unknown scenario exits 3" exits 3 shenron validate --rules /usr/share/shenron/sigma/rules --scenario no-such-scenario
mkdir badconfig; echo 'brittleness: [broken' >badconfig/shenron.config.yml
check "broken configuration exits 3" exits 3 sh -c 'cd badconfig && shenron campaign --scenario apt29-style --stress-test'
check "doctor without evidence exits 1" exits 1 env SHENRON_HOME="$work/empty" shenron doctor
check "bundled demo fails the audit" fails_with "Safety: INCOMPLETE (10 of 50 records do not pass)" shenron audit bundle --events "$demo" --out demo-audit
check "--demo needs a checkout" fails_with "generate_demo_artifacts.py" shenron --demo --out-dir demo-out
check "--release-demo needs a checkout" fails_with "No module named 'scripts'" shenron --release-demo
check "bundled demo fails --verify-safety" fails_with "[VERDICT]     INCOMPLETE" shenron --verify-safety "$demo"
check "bundled demo fails artifact verify" fails_with "[VERDICT]     INCOMPLETE" shenron artifact verify "$demo"

exit "$failed"
