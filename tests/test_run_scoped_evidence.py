"""Per-run commands must use only the evidence the selected run produced."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

from core.reports.run_evidence import (
    CHANGED, MISSING, NOT_RECORDED, RECORDED, evidence_range, load_run_evidence, log_position,
)

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = "recon_to_exfil"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("SHENRON_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("SHENRON_REPORT_DIR", str(tmp_path / "out"))
    monkeypatch.delenv("SHENRON_SCOPED_LOG", raising=False)
    return tmp_path


def cli(cwd, *args):
    return subprocess.run([sys.executable, str(ROOT / "shenron.py"), *args],
                          cwd=cwd, env=os.environ.copy(), capture_output=True, text=True, timeout=120)


def rows(home, name="simulation_artifacts"):
    path = home / "home" / "logs" / f"{name}.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def run_scenario(home, name=SCENARIO, *extra):
    before = len(rows(home))
    result = cli(home, "--scenario", str(name), *extra)
    assert result.returncode == 0, result.stdout + result.stderr
    return rows(home, "scenario_timelines")[-1]["scenario_id"], len(rows(home)) - before


def v2_events(home, run_id="latest"):
    result = cli(home, "--report-v2", run_id)
    assert result.returncode == 0, result.stdout + result.stderr
    return int(re.search(r"Evidence: (\d+) artifacts", result.stdout).group(1)), result.stdout


def coverage(home, run_id="latest"):
    return re.search(r"\[COVERAGE\]\s+([\d.]+)%", cli(home, "--validate", run_id).stdout).group(1)


def test_report_v2_counts_each_run_separately(home):
    runs = [run_scenario(home) for _ in range(3)]
    for run_id, produced in runs:
        assert produced and v2_events(home, run_id)[0] == produced
    assert v2_events(home)[0] == runs[-1][1]


def test_dry_run_borrows_no_evidence(home):
    run_scenario(home)
    _, produced = run_scenario(home, SCENARIO, "--dry-run")
    assert produced == 0
    events, out = v2_events(home)
    assert events == 0
    assert "Safety contract: NOT VERIFIED" in out
    assert float(coverage(home)) == 0.0


def test_validation_does_not_depend_on_earlier_runs(home):
    first, _ = run_scenario(home)
    alone = coverage(home, first)
    run_scenario(home, "basic_c2_persistence")
    run_scenario(home)
    assert coverage(home, first) == alone


def test_compare_scores_each_run_on_its_own_evidence(home):
    real, _ = run_scenario(home)
    dry, _ = run_scenario(home, SCENARIO, "--dry-run")
    result = cli(home, "--compare", real, dry)
    assert result.returncode == 0, result.stdout + result.stderr
    (report,) = (home / "reports").glob("compare_*.md")
    assert float(coverage(home, real)) > float(coverage(home, dry)) == 0.0
    assert f"{coverage(home, real)}%" in report.read_text(encoding="utf-8")


def test_include_validation_works_for_a_named_run(home):
    run_id, _ = run_scenario(home)
    result = cli(home, "--report-v2", run_id, "--include-validation")
    assert result.returncode == 0, result.stdout + result.stderr


def test_unsafe_record_affects_only_its_own_run(home):
    log = home / "home" / "logs" / "simulation_artifacts.jsonl"
    log.parent.mkdir(parents=True)
    log.write_text(json.dumps({"artifact_id": "old", "layer": "beacon_emitter_cloak",
                               "simulation_only": False, "executable": True}) + "\n")
    run_scenario(home)
    # Layer logs do not state the whole contract, so INCOMPLETE is the best result.
    assert "Safety contract: INCOMPLETE" in v2_events(home)[1]


@pytest.mark.parametrize("layer", ["llm_shroud_writer", "dependency_confusion_sim"])
def test_layers_without_usable_timestamps_are_counted(home, layer):
    scenario = home / "custom.json"
    scenario.write_text(json.dumps({
        "name": "custom", "description": "d", "mitre_coverage": ["T1059"],
        "stages": [{"layer": layer, "label": "a", "delay_sim": 0}],
    }))
    _, produced = run_scenario(home, scenario)
    assert produced
    assert v2_events(home)[0] == produced
    result = cli(home, "--report")
    assert result.returncode == 0, result.stderr
    assert re.search(rf"ARTIFACTS GENERATED\s+: {produced}\b", result.stdout)


def test_bananatree_runs_record_their_evidence(home, monkeypatch):
    from core.reports.evidence import get_campaign_runs, load_timeline
    scenario = home / "cycle.json"
    scenario.write_text(json.dumps({
        "name": "cycle", "phases": {"SIMULATE": {"layers": ["beacon_emitter_cloak"]}},
    }))
    code = ("from core.scenarios.runner import run_scenario; "
            f"run_scenario({str(scenario)!r}, dry_run=False, verbose=False)")
    for _ in range(2):
        before = len(rows(home))
        subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=True, capture_output=True, timeout=120)
        run = get_campaign_runs(load_timeline())[-1]
        evidence = load_run_evidence(run)
        assert evidence.available and len(evidence.artifacts) == len(rows(home)) - before > 0


def test_unavailable_evidence_is_reported_not_substituted(home):
    log = home / "home" / "logs" / "simulation_artifacts.jsonl"
    log.parent.mkdir(parents=True)
    log.write_text('{"layer": "earlier"}\n')
    start = log_position()
    with open(log, "a") as f:
        f.write('{"layer": "mine"}\n')
    run = {"artifact_evidence": evidence_range(start)}

    found = load_run_evidence(run)
    assert (found.basis, [r["layer"] for r in found.artifacts]) == (RECORDED, ["mine"])
    assert load_run_evidence({}).basis == NOT_RECORDED
    original = log.read_text()
    log.write_text(original.replace("mine", "fake"))
    assert load_run_evidence(run).basis == CHANGED
    log.write_text('{"layer": "earlier"}\n')
    changed = load_run_evidence(run)
    assert (changed.basis, changed.artifacts) == (MISSING, [])


def test_stealth_score_ignores_other_homes_and_earlier_runs(home, monkeypatch):
    layer = "beacon_emitter_cloak"

    def scores():
        assert cli(home, "--run", layer).returncode == 0
        return [r["stealth_score"] for r in rows(home, "mutation_history")[-2:]]

    clean = scores()
    poison = json.dumps({"layer": layer, "executable": True}) + "\n"
    other = home / "user" / "SHENRON" / "logs"
    other.mkdir(parents=True)
    (other / "simulation_artifacts.jsonl").write_text(poison)
    monkeypatch.setenv("HOME", str(home / "user"))
    with open(home / "home" / "logs" / "simulation_artifacts.jsonl", "a") as f:
        f.write(poison)
    assert scores() == clean
