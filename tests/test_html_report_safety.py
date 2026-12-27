"""The HTML report must report the evidence's safety and must not execute it."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

from core.reports.html_report import assess_safety, generate_html_report
from core.safety.contract import make_safe_record_fields

ROOT = Path(__file__).resolve().parents[1]
SAFE = {"layer": "x", "simulation_only": True, "executable": False, "safety": make_safe_record_fields()}
PAYLOAD = "<script>alert(1)</script>"


@pytest.fixture(params=[("report", "html"), ("--report-html",)], ids=["subcommand", "legacy"])
def html(request, tmp_path):
    def run(records):
        events = tmp_path / "events.jsonl"
        events.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(ROOT / "shenron.py"), *request.param, "--events", str(events)],
            cwd=ROOT, env={**os.environ, "SHENRON_HOME": str(tmp_path / "home"),
                           "SHENRON_REPORT_DIR": str(tmp_path / "out")},
            capture_output=True, text=True, timeout=120)
        assert result.returncode == 0, result.stdout + result.stderr
        (path,) = (tmp_path / "out").glob("*.html")
        return path.read_text(encoding="utf-8")
    return run


def _verdict(page):
    return re.search(r"Safety Verdict</th>\s*<td class=\"([\w-]+)\">([^<]+)<", page).groups()


@pytest.mark.parametrize("record,expected", [
    (SAFE, ("safety-ok", "PASS")),
    ({**SAFE, "simulation_only": False}, ("safety-fail", "UNSAFE")),
    ({**SAFE, "executable": True}, ("safety-fail", "UNSAFE")),
    ({**SAFE, "safety": {**make_safe_record_fields(), "payload_present": True}}, ("safety-fail", "UNSAFE")),
    ({"layer": "x", "simulation_only": True, "executable": False}, ("safety-fail", "INCOMPLETE")),
], ids=["safe", "not-simulated", "executable", "nested-payload", "undeclared"])
def test_verdict_comes_from_the_records(html, record, expected):
    page = html([SAFE, record])
    assert _verdict(page) == expected
    assert "enforced" not in page
    assert "events.jsonl" in page


def test_no_records_is_not_a_pass():
    assert assess_safety([])["verdict"] == "NOT VERIFIED"


def test_evidence_text_is_escaped(html):
    page = html([{**SAFE, "layer": PAYLOAD, "phase": PAYLOAD,
                  "detection_opportunities": [PAYLOAD], "mitre_techniques": ["T1059"]}])
    assert PAYLOAD not in page
    assert page.count("&lt;script&gt;") >= 3


def test_every_field_is_escaped(tmp_path):
    out = tmp_path / "r.html"
    generate_html_report(
        {"run_id": PAYLOAD, "campaign_name": PAYLOAD, "timestamp": PAYLOAD,
         "safety": {"verdict": PAYLOAD}, "coverage": {"score": 0, "verdict": PAYLOAD}},
        output_path=str(out),
        sigma_results=[{"rule_id": PAYLOAD, "rule_title": PAYLOAD, "verdict": PAYLOAD,
                        "triggered_count": PAYLOAD}],
        assumption_results=[{"assumption_id": PAYLOAD, "status": PAYLOAD,
                             "out_of_scope_violations": [PAYLOAD], "safe_conclusion": PAYLOAD}],
    )
    assert "<script" not in out.read_text(encoding="utf-8")
