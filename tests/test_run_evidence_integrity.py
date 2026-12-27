"""A run's findings and evidence must come from that run, and from all of it."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from core.reports import run_evidence
from core.safety.contract import make_safe_record_fields
from core.scenarios.runner import _observed

ROOT = Path(__file__).resolve().parents[1]
SAFE = {"layer": "x", "safety": make_safe_record_fields()}


def command(tmp_path, *args):
    return subprocess.Popen([sys.executable, str(ROOT / "shenron.py"), *args], cwd=tmp_path, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env={**os.environ, "SHENRON_HOME": str(tmp_path / "home")})


def run_cli(tmp_path, *args):
    process = command(tmp_path, *args)
    out, err = process.communicate(timeout=120)
    return process.returncode, out, err


def ranges(tmp_path):
    timeline = (tmp_path / "home/logs/scenario_timelines.jsonl").read_text(encoding="utf-8")
    records = map(json.loads, timeline.splitlines())
    return [r["artifact_evidence"] for r in records if "artifact_evidence" in r]


def test_findings_are_the_expected_signals_present_in_the_telemetry():
    telemetry = [{"behavior_class": "periodic_beacon", "detection_opportunities": ["subnet sweep"]}]
    assert _observed(["periodic_beacon", "subnet_sweep", "never_emitted"], telemetry) == \
        ["periodic_beacon", "subnet_sweep"]


@pytest.mark.skipif(run_evidence.fcntl is None, reason="needs file locking")
def test_simultaneous_runs_keep_their_own_evidence(tmp_path):
    runs = [command(tmp_path, "--scenario", "apt_kill_chain") for _ in range(3)]
    for process in runs:
        out, err = process.communicate(timeout=180)
        assert process.returncode == 0, out + err
    spans = sorted((span["start"], span["end"]) for span in ranges(tmp_path))
    size = (tmp_path / "home/logs/simulation_artifacts.jsonl").stat().st_size
    assert len(spans) == 3 and all(start < end for start, end in spans)
    # Together the ranges cover the log exactly, with no overlap and no gap.
    assert [start for start, _ in spans] + [size] == [0] + [end for _, end in spans]


@pytest.fixture
def recorded(tmp_path, monkeypatch):
    """Record a run that writes the given text."""
    logs = tmp_path / "home/logs"
    logs.mkdir(parents=True)
    log = logs / "simulation_artifacts.jsonl"
    monkeypatch.setattr(run_evidence, "artifact_log_path", lambda: log)
    monkeypatch.setattr(run_evidence, "get_log_dir", lambda: logs)

    def record(text, run_id="r1"):
        start = run_evidence.log_position()
        with open(log, "a", encoding="utf-8") as f:
            f.write(text)
        span = run_evidence.evidence_range(start)
        with open(logs / "scenario_timelines.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"record_type": "bananatree_campaign_start", "run_id": run_id}) + "\n")
            f.write(json.dumps({"record_type": "bananatree_campaign_end", "artifact_evidence": span}) + "\n")
        return {"artifact_evidence": span}
    return record


@pytest.mark.parametrize("bad", ['{"layer": "b", \n', "[1]\n"])
def test_unreadable_lines_make_run_evidence_unavailable(recorded, bad):
    evidence = run_evidence.load_run_evidence(recorded('{"layer": "a"}\n' + bad))
    assert (evidence.artifacts, evidence.basis) == ([], run_evidence.UNREADABLE)


def test_verify_latest_checks_only_the_latest_run(recorded, tmp_path):
    recorded('{"layer": "old and incomplete"}\n', "old")
    recorded(json.dumps(SAFE) + "\n", "new")
    code, out, _ = run_cli(tmp_path, "artifact", "verify", "latest")
    assert code == 0 and "latest run new" in out, out


@pytest.mark.parametrize("text", ['{"layer": "incomplete"}\n', json.dumps(SAFE) + "\n{broken\n", ""])
def test_verify_latest_fails_on_a_bad_latest_run(recorded, tmp_path, text):
    recorded(json.dumps(SAFE) + "\n", "old")
    recorded(text, "new")
    code, out, _ = run_cli(tmp_path, "artifact", "verify", "latest")
    assert code == 1 and "latest run new" in out, out


def test_verify_latest_without_a_run_is_an_error(tmp_path):
    code, out, _ = run_cli(tmp_path, "artifact", "verify", "latest")
    assert code == 1 and "No scenario run recorded" in out
