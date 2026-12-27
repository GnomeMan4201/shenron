"""Confirmed evidence-integrity defects that are not fixed yet.

Each test states the correct behavior and is a strict expected failure, so
fixing a defect makes its test fail here until the marker is removed. See
docs/assurance/FINDINGS.md for causes and measurements.
"""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from core.reports import run_evidence

ROOT = Path(__file__).resolve().parent.parent


def known(reason):
    return pytest.mark.xfail(strict=True, raises=AssertionError, reason=reason)


def run_cli(tmp_path, *args):
    return subprocess.run([sys.executable, str(ROOT / "shenron.py"), *args], cwd=ROOT, text=True,
                          capture_output=True, timeout=120,
                          env={**os.environ, "SHENRON_HOME": str(tmp_path)})


@known("bananaTREE copies expected_findings instead of detecting them")
def test_dry_run_reports_no_findings():
    from core.scenarios.runner import run_scenario
    context = run_scenario(str(ROOT / "scenarios/examples/persistence_pressure_test.json"),
                           dry_run=True, verbose=False)
    assert sum(len(phase.findings) for phase in context.phases.values()) == 0


@known("status lines are printed to stdout with the JSON document")
def test_validate_json_stdout_is_json(tmp_path):
    out = run_cli(tmp_path, "validate", "--rules", str(ROOT / "sigma/rules/c2"),
                  "--no-mutations", "--format", "json").stdout
    try:
        json.loads(out)
        parsed = True
    except json.JSONDecodeError:
        parsed = False
    assert parsed


@known("two runs sharing one log each claim the other's records")
def test_simultaneous_runs_keep_their_own_evidence(tmp_path, monkeypatch):
    log = tmp_path / "simulation_artifacts.jsonl"
    monkeypatch.setattr(run_evidence, "artifact_log_path", lambda: log)
    first, second = run_evidence.log_position(), run_evidence.log_position()
    log.write_text('{"layer": "a", "run": 1}\n{"layer": "a", "run": 2}\n', encoding="utf-8")
    assert len(run_evidence.artifacts_since(first)) == 1
    assert len(run_evidence.artifacts_since(second)) == 1


@known("unparsable lines inside a run's evidence are dropped without notice")
def test_corrupt_run_evidence_is_not_reported_as_complete(tmp_path, monkeypatch):
    log = tmp_path / "simulation_artifacts.jsonl"
    monkeypatch.setattr(run_evidence, "artifact_log_path", lambda: log)
    monkeypatch.setattr(run_evidence, "get_log_dir", lambda: tmp_path)
    start = run_evidence.log_position()
    log.write_text('{"layer": "a"}\n{"layer": "b", \n', encoding="utf-8")
    run = {"artifact_evidence": run_evidence.evidence_range(start)}
    assert run_evidence.load_run_evidence(run).basis != run_evidence.RECORDED


@known("a malformed scoring config is replaced by defaults without notice")
def test_malformed_scoring_config_is_reported(tmp_path, capsys):
    from core.brittleness.scorer import BrittlenessScorer
    config = tmp_path / "shenron.config.yml"
    config.write_text("brittleness: [broken\n", encoding="utf-8")
    try:
        BrittlenessScorer.load_weights_from_config(str(config))
        reported = bool("".join(capsys.readouterr()))
    except ValueError:
        reported = True
    assert reported


@known("rules that cannot be parsed are left out of mutation testing without notice")
def test_unparsable_rule_is_reported(tmp_path, capsys):
    from core.mutation.sigma_aware import SigmaTargetExtractor
    (tmp_path / "bad.yml").write_text("title: [broken\n", encoding="utf-8")
    try:
        SigmaTargetExtractor().load_rules(str(tmp_path))
        reported = bool("".join(capsys.readouterr()))
    except ValueError:
        reported = True
    assert reported


@known("the taxonomy maps six layers that were never written")
def test_taxonomy_names_only_real_layers():
    text = (ROOT / "taxonomy/mitre_mappings.json").read_text(encoding="utf-8")
    unwritten = ["covert_tunnel_sim", "entropy_anchor_sim", "entropy_seeder_sim",
                 "manifest_hijack_sim", "packet_covert_channel_sim", "payload_timing_sim"]
    assert not [layer for layer in unwritten
                if layer in text and not list((ROOT / "core/layers").rglob(f"{layer}.py"))]
