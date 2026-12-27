"""The operator dashboard must show the evaluators' real results."""
from collections import Counter
import json
import subprocess
from types import SimpleNamespace

import pytest

import shenron_server as server
from core.sigma.evaluator import evaluate_sigma_rule


def test_sigma_verdicts_match_the_evaluator():
    shown = Counter(r["verdict"] for r in server.run_sigma())
    actual = Counter(evaluate_sigma_rule(str(p), str(server.ARTIFACTS)).verdict.value
                     for p in server.SIGMA_DIR.rglob("*.yml"))
    assert shown == actual
    assert shown["NOT_TRIGGERED"]


def test_sigma_errors_are_not_verdicts(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "ARTIFACTS", tmp_path / "missing.jsonl")
    assert {r["verdict"] for r in server.run_sigma()} == {"ERROR"}


def test_assumption_table_is_read_by_column():
    table = """
  [✓] persistence   SUPPORTED                    4     0  persistence_coverage.yaml
  [✗] identity      UNSUPPORTED                  0     4  identity_spoofing_coverage.yaml
  [~] c2            PARTIALLY SUPPORTED          2     1  c2_coverage.yaml
  [✓] VERDICT: ALL SUPPORTED — 7 categories validated
"""
    assert {r["id"]: r["status"] for r in server.parse_assumptions(table)} == {
        "persistence": "SUPPORTED", "identity": "UNSUPPORTED", "c2": "PARTIALLY_SUPPORTED"}


@pytest.mark.parametrize("outcome", ["empty", "crash"])
def test_failed_validation_is_never_supported(monkeypatch, outcome):
    def run(*args, **kwargs):
        if outcome == "crash":
            raise subprocess.TimeoutExpired("shenron", 1)
        return SimpleNamespace(stdout="", returncode=1)
    monkeypatch.setattr(server.subprocess, "run", run)
    assert [r["status"] for r in server.run_assumptions()] == ["ERROR"]


def test_summary_has_no_assumed_results(monkeypatch, tmp_path):
    monkeypatch.setenv("SHENRON_HOME", str(tmp_path))
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "mutation_history.jsonl").write_text(
        json.dumps({"payload": "x", "mutation": "executed"}) + "\n")
    monkeypatch.setattr(server, "run_health", lambda: [])
    monkeypatch.setattr(server, "run_assumptions", lambda: [])
    monkeypatch.setattr(server, "run_sigma", lambda: [
        {"rule": "a", "verdict": "TRIGGERED"}, {"rule": "b", "verdict": "NOT_TRIGGERED"}])
    data = server.build_dashboard_data()
    assert data["detection_coverage"] == "50.0%"
    assert data["mitre_status"] == "unknown"
    assert data["total_executions"] == 1
