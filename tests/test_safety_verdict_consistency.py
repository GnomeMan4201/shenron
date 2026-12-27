"""Every output must agree on whether evidence passes the safety contract."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

from core.reports.evidence import verify_safety
from core.reports.html_report import assess_safety
from core.safety.contract import SAFETY_CONTRACT, make_safe_record_fields, verify_records

ROOT = Path(__file__).resolve().parents[1]
FULL = {"artifact_id": "a", "session_id": "s", "layer": "x", "phase": "p", "behavior_class": "b", "timestamp": "2026-01-01T00:00:00+00:00",
        "mitre_techniques": ["T1059"], "detection_opportunities": ["d"],
        "simulation_only": True, "executable": False, "safety": make_safe_record_fields()}
CASES = {
    "full-contract": [FULL],
    "no-nested-block": [{k: v for k, v in FULL.items() if k != "safety"}],
    "one-record-incomplete": [FULL, {**FULL, "safety": {"simulation_only": True}}],
    "top-level-contradicts-nested": [{**FULL, "executable": True}],
    "nested-contradicts-top-level": [{**FULL, "safety": {**make_safe_record_fields(), "executable": True}}],
    "no-records": [],
}


def cli(tmp_path, *args):
    return subprocess.run([sys.executable, str(ROOT / "shenron.py"), *map(str, args)], cwd=tmp_path,
                          env={**os.environ, "SHENRON_HOME": str(tmp_path / "home"),
                               "SHENRON_REPORT_DIR": str(tmp_path / "out")},
                          capture_output=True, text=True, timeout=120)


@pytest.mark.parametrize("name", CASES)
def test_cli_json_html_audit_and_markdown_agree_on_pass(tmp_path, name):
    records = CASES[name]
    events = tmp_path / "e.jsonl"
    events.write_text("".join(json.dumps(r) + "\n" for r in records))

    audit = cli(tmp_path, "audit", "bundle", "--events", events, "--out", tmp_path / "audit",
                "--rules", ROOT / "sigma/rules", "--assumptions", ROOT / "assumptions/examples")
    audit_json = tmp_path / "audit" / "safety_verification.json"
    html = cli(tmp_path, "report", "html", "--events", events)
    passes = {
        "artifact verify": cli(tmp_path, "artifact", "verify", events).returncode == 0,
        "--verify-safety": cli(tmp_path, "--verify-safety", events).returncode == 0,
        "audit json": audit_json.exists() and json.loads(audit_json.read_text())["verdict"] == "PASS",
        "html": "Safety: PASS" in html.stdout,
        "report model": verify_safety(records).verdict == "PASS",
    }
    assert set(passes.values()) == {name == "full-contract"}, (passes, audit.stdout[-600:])


@pytest.mark.parametrize("field", sorted(SAFETY_CONTRACT))
def test_top_level_contradiction_fails_for_every_field(field):
    record = {**FULL, field: not SAFETY_CONTRACT[field]}
    assert verify_records([record])["verdict"] == "FAIL"
    assert assess_safety([record])["verdict"] != "PASS"
    assert verify_safety([record]).verdict != "PASS"


@pytest.mark.parametrize("args", [("export", "hec"), ("export", "ecs"), ("--export-format", "splunk")],
                         ids=" ".join)
def test_exports_report_the_flag_instead_of_asserting_it(tmp_path, args):
    events = tmp_path / "e.jsonl"
    events.write_text(json.dumps(FULL) + "\n" + json.dumps({**FULL, "simulation_only": False}) + "\n")
    extra = ("--out", tmp_path / "x.json") if args[0] == "export" else ("--out-dir", tmp_path / "x")
    result = cli(tmp_path, *args, "--events", events, *extra)
    assert "WARNING: simulation_only: true on 1 of 2 records" in result.stdout
    assert "No real adversarial activity" not in result.stdout


def test_campaign_marks_contracts_it_added_itself(tmp_path):
    out = tmp_path / "c.jsonl"
    assert cli(tmp_path, "campaign", "--scenario", "supply-chain", "--output", out).returncode == 0
    records = [json.loads(line) for line in out.read_text().splitlines()]
    assert any(r.get("safety_source") == "campaign-builder" for r in records)
