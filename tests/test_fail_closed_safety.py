"""The safety contract fails closed, and SHENRON never supplies a missing declaration."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

import pytest

from core.engine import payload_registry
from core.safety.contract import (
    ALIASES, SAFETY_CONTRACT, make_safe_record_fields, record_verdict, verify_records,
)
from core.safety.observer import OBSERVED_FIELDS, UNOBSERVED_FIELDS, observe

ROOT = Path(__file__).resolve().parents[1]
FULL = {"layer": "x", "simulation_only": True, "executable": False, "safety": make_safe_record_fields()}
NO_BLOCK = {"layer": "x", "simulation_only": True, "executable": False}
LEGACY = {"layer": "x", "behavior_class": "periodic_beacon"}
INVALID = {**FULL, "safety": {**make_safe_record_fields(), "payload_present": "no"}}
CONTRADICTORY = {**FULL, "executable": True}

CONDITIONS = {
    "complete and valid": (FULL, "PASS"),
    "missing contract": (NO_BLOCK, "INCOMPLETE"),
    "invalid declaration": (INVALID, "FAIL"),
    "contradictory": (CONTRADICTORY, "FAIL"),
    "legacy without metadata": (LEGACY, "UNVERIFIED"),
}


def run_cli(cwd, *args):
    return subprocess.run([sys.executable, str(ROOT / "shenron.py"), *map(str, args)], cwd=cwd,
                          env={**os.environ, "SHENRON_HOME": str(cwd / "home")},
                          capture_output=True, text=True, timeout=120)


@pytest.mark.parametrize("name", CONDITIONS)
def test_each_condition_has_its_own_verdict(tmp_path, name):
    record, verdict = CONDITIONS[name]
    before = json.dumps(record)
    assert record_verdict(record) == verify_records([record])["verdict"] == verdict
    assert json.dumps(record) == before, "verification must not change the evidence"
    events = tmp_path / "e.jsonl"
    events.write_text(before + "\n")
    result = run_cli(tmp_path, "artifact", "verify", events)
    assert f"[VERDICT]     {verdict}\n" in result.stdout
    assert result.returncode == (0 if verdict == "PASS" else 1)
    assert events.read_text() == before + "\n"


@pytest.mark.parametrize("records,verdict", [
    ([FULL, LEGACY], "UNVERIFIED"), ([FULL, LEGACY, NO_BLOCK], "INCOMPLETE"),
    ([FULL, LEGACY, NO_BLOCK, INVALID], "FAIL"), ([], "NO_RECORDS"),
])
def test_a_file_takes_its_worst_verdict(records, verdict):
    assert verify_records(records)["verdict"] == verdict


def test_a_recorded_run_cannot_claim_to_be_legacy():
    assert record_verdict(LEGACY, recorded_run=True) == "INCOMPLETE"


@pytest.mark.parametrize("block", ["yes", [], 1, True])
def test_a_safety_value_that_is_not_a_mapping_fails(block):
    assert record_verdict({**FULL, "safety": block}) == "FAIL"


@pytest.mark.parametrize("alias", ALIASES)
def test_older_field_names_can_contradict_the_contract(alias):
    _, required = ALIASES[alias]
    assert record_verdict({**FULL, alias: required}) == "PASS"
    assert record_verdict({**FULL, alias: not required}) == "FAIL"


def test_observed_and_unobserved_fields_cover_the_contract():
    assert sorted(OBSERVED_FIELDS + UNOBSERVED_FIELDS) == sorted(SAFETY_CONTRACT)


# ── Observation ──────────────────────────────────────────────────────────────

def _connect():
    with socket.socket() as s:
        s.settimeout(1)
        s.connect_ex(("127.0.0.1", 9))


ACTIONS = {
    "process": (lambda tmp: subprocess.run([sys.executable, "-c", ""]), {"subprocess_spawned"}),
    "shell": (lambda tmp: subprocess.run("true", shell=True), {"subprocess_spawned", "shell_invoked"}),
    "os.system": (lambda tmp: os.system("true"), {"subprocess_spawned", "shell_invoked"}),
    "network": (lambda tmp: _connect(), {"network_connection"}),
    "write": (lambda tmp: (tmp / "x").write_text("x"), {"real_file_written"}),
    "delete": (lambda tmp: (tmp / "keep").unlink(), {"real_file_written"}),
    "read": (lambda tmp: (tmp / "keep").read_text(), set()),
}


@pytest.fixture
def shenron_home(tmp_path, monkeypatch):
    monkeypatch.setenv("SHENRON_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("SHENRON_SCOPED_LOG", raising=False)
    (tmp_path / "keep").write_text("x")
    return tmp_path


@pytest.mark.skipif(os.name == "nt", reason="uses POSIX commands")
@pytest.mark.parametrize("name", ACTIONS)
def test_observer_sees_real_actions(shenron_home, name):
    action, expected = ACTIONS[name]
    with observe(enforce=False) as seen:
        action(shenron_home)
    assert set(seen.violations) == expected, seen.events


def test_writing_shenrons_own_log_is_not_a_violation(shenron_home):
    from core.config import artifact_log_path
    with observe(enforce=False) as seen:
        with open(artifact_log_path(), "a") as f:
            f.write("{}\n")
    assert not seen.violations, seen.events


def test_a_relocated_log_is_not_a_violation(shenron_home, monkeypatch):
    log = shenron_home / "elsewhere/run.jsonl"
    monkeypatch.setenv("SHENRON_SCOPED_LOG", str(log))
    with observe(enforce=False) as seen:
        log.parent.mkdir()
        log.write_text("{}\n")
    assert not seen.violations, seen.events
    with observe(enforce=False) as seen:
        (log.parent / "other").write_text("x")
    assert seen.violations == ["real_file_written"]


@pytest.fixture
def layer(shenron_home):
    from core.config import artifact_log_path

    def register(action, record=FULL):
        def main():
            with open(artifact_log_path(), "a") as f:
                f.write(json.dumps(record) + "\n")
            action()
        payload_registry.register_payload("test_layer")(main)
        return payload_registry.run("test_layer")
    yield register
    payload_registry._REGISTRY.pop("test_layer", None)


def _executions(home):
    return [json.loads(line) for line in (home / "home/logs/layer_executions.jsonl").read_text().splitlines()]


@pytest.mark.skipif(os.name == "nt", reason="uses POSIX commands")
def test_a_layer_that_declares_safety_but_spawns_a_process_fails(shenron_home, layer, capsys):
    assert layer(lambda: os.system("true")) is False
    assert "UNSAFE: blocked" in capsys.readouterr().out
    (entry,) = _executions(shenron_home)
    assert entry["completed"] is False and entry["attempted"]["subprocess_spawned"] is True


def test_a_clean_layer_records_what_was_and_was_not_observable(shenron_home, layer):
    assert layer(lambda: None) is True
    (entry,) = _executions(shenron_home)
    assert entry["attempted"] == dict.fromkeys(OBSERVED_FIELDS, False)
    assert entry["not_observable"] == list(UNOBSERVED_FIELDS)
    assert entry["artifact_evidence"]["end"] > entry["artifact_evidence"]["start"]


def test_observed_behavior_overrides_a_complete_declaration(shenron_home, tmp_path):
    logs = tmp_path / "home/logs"
    logs.mkdir(parents=True)
    data = json.dumps(FULL) + "\n"
    (logs / "simulation_artifacts.jsonl").write_text(data)
    import hashlib
    span = {"log": "simulation_artifacts.jsonl", "start": 0, "end": len(data),
            "sha256": hashlib.sha256(data.encode()).hexdigest()}
    (logs / "scenario_timelines.jsonl").write_text(
        json.dumps({"record_type": "bananatree_campaign_start", "run_id": "r"}) + "\n" +
        json.dumps({"record_type": "bananatree_campaign_end", "artifact_evidence": span}) + "\n")

    def executions(spawned):
        (logs / "layer_executions.jsonl").write_text(json.dumps(
            {"layer": "x", "artifact_evidence": span,
             "outcome": "blocked" if spawned else "clean"}) + "\n")
        return run_cli(tmp_path, "artifact", "verify", "latest")
    assert executions(False).returncode == 0
    unsafe = executions(True)
    assert unsafe.returncode == 1 and "[VERDICT]     FAIL" in unsafe.stdout


# ── Nothing is fabricated ────────────────────────────────────────────────────

def test_campaign_states_only_what_was_observed(tmp_path):
    out = tmp_path / "c.jsonl"
    assert run_cli(tmp_path, "campaign", "--scenario", "supply-chain", "--output", out).returncode == 0
    records = [json.loads(line) for line in out.read_text().splitlines()]
    added = [r for r in records if r.get("safety_source") == "observed-during-execution"]
    assert added
    for record in added:
        assert record["safety"] == dict.fromkeys(OBSERVED_FIELDS, False)
        assert record["safety_unverified"] == list(UNOBSERVED_FIELDS)
        assert record_verdict(record) == "INCOMPLETE"


def test_a_layer_that_writes_nothing_stops_the_campaign(monkeypatch):
    from core.campaign.builder import CampaignBuilder, CampaignStage, LayerExecutionError
    payload_registry.register_payload("silent_layer")(lambda: None)
    try:
        builder = CampaignBuilder.from_custom_sequence([(CampaignStage.EXFIL, "silent_layer")])
        with pytest.raises(LayerExecutionError, match="wrote no records"):
            builder.build()
    finally:
        payload_registry._REGISTRY.pop("silent_layer", None)


@pytest.mark.parametrize("name,allowed", [
    ("complete and valid", True), ("missing contract", True), ("legacy without metadata", False),
    ("invalid declaration", False), ("contradictory", False),
])
def test_audit_needs_an_explicit_flag_for_incomplete_evidence(tmp_path, name, allowed):
    base = {"artifact_id": "a", "session_id": "s", "phase": "p", "behavior_class": "b",
            "timestamp": "2026-01-01T00:00:00+00:00", "mitre_techniques": ["T1059"],
            "detection_opportunities": ["d"]}
    record, verdict = CONDITIONS[name]
    events = tmp_path / "e.jsonl"
    events.write_text(json.dumps({**base, **record}) + "\n")

    def audit(*flags):
        return run_cli(tmp_path, "audit", "bundle", "--events", events, "--out", tmp_path / "out",
                       "--rules", ROOT / "sigma/rules/c2", "--assumptions", tmp_path / "none", *flags)
    assert (audit().returncode == 0) == (verdict == "PASS")
    result = audit("--allow-incomplete")
    assert (result.returncode == 0) == allowed, result.stdout
    if allowed:
        assert json.loads((tmp_path / "out/safety_verification.json").read_text())["verdict"] == verdict
