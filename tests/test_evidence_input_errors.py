"""Unusable evidence must never produce a result, a zero exit status or a traceback."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "sigma" / "rules"
RULE = sorted(RULES.rglob("*.yml"))[0]
ASSUMPTION = ROOT / "assumptions" / "examples" / "c2_coverage.yaml"
GOOD = json.dumps({"layer": "x", "simulation_only": True, "mitre_techniques": ["T1059"]}) + "\n"
BAD = {"empty": "", "junk": "not json\n", "corrupt-line": GOOD + '{"trunc\n', "not-an-object": GOOD + "[]\n"}
COMMANDS = {
    "sigma validate": ["sigma", "validate", RULE, "--events"],
    "sigma validate-dir": ["sigma", "validate-dir", RULES, "--events"],
    "--validate-sigma": ["--validate-sigma", RULE, "--events"],
    "--validate-sigma-dir": ["--validate-sigma-dir", RULES, "--events"],
    "validate --artifact": ["validate", "--rules", RULES, "--no-mutations", "--artifact"],
    "schema validate": ["schema", "validate", "--events"],
    "report html": ["report", "html", "--events"],
    "--report-html": ["--report-html", "--events"],
    "export ecs": ["export", "ecs", "--out", "x", "--events"],
    "export hec": ["export", "hec", "--out", "x", "--events"],
    "--export-format": ["--export-format", "splunk", "--out-dir", "o", "--events"],
    "--mutate": ["--mutate", "--out-dir", "m", "--events"],
    "--validate-assumption": ["--validate-assumption", ASSUMPTION, "--events"],
    "--assumption": ["--assumption", ASSUMPTION, "--events"],
}


def cli(tmp_path, *args):
    return subprocess.run([sys.executable, str(ROOT / "shenron.py"), *map(str, args)], cwd=tmp_path,
                          env={**os.environ, "SHENRON_HOME": str(tmp_path / "home"),
                               "SHENRON_REPORT_DIR": str(tmp_path / "out")},
                          capture_output=True, text=True, timeout=120)


@pytest.mark.parametrize("kind", [*BAD, "missing"])
@pytest.mark.parametrize("command", COMMANDS)
def test_bad_evidence_fails_cleanly(tmp_path, command, kind):
    path = tmp_path / "e.jsonl"
    if kind != "missing":
        path.write_text(BAD[kind])
    result = cli(tmp_path, *COMMANDS[command], path)
    assert result.returncode in (1, 3), result.stdout + result.stderr
    assert "Traceback" not in result.stderr
    assert not list((tmp_path / "out").glob("*.html"))


@pytest.mark.parametrize("flag", ["--validate-assumption", "--assumption"])
def test_unsupported_assumption_exits_nonzero(tmp_path, flag):
    path = tmp_path / "e.jsonl"
    path.write_text(GOOD)
    result = cli(tmp_path, flag, ASSUMPTION, "--events", path)
    assert result.returncode == 1 and "UNSUPPORTED" in result.stdout


@pytest.mark.parametrize("args", [
    ("--validate",), ("--report-v2",), ("--validate", "nope"), ("--report-v2", "nope"),
    ("--validate-sigma", "x.yml"), ("--validate-assumption", "x.yaml"), ("report", "html"),
], ids=" ".join)
def test_nothing_to_report_exits_nonzero(tmp_path, args):
    result = cli(tmp_path, *args)
    assert result.returncode != 0
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize("args", [("sigma", "validate-dir"), ("--validate-sigma-dir",)], ids=" ".join)
def test_unreadable_rule_is_an_error(tmp_path, args):
    (tmp_path / "rules").mkdir()
    (tmp_path / "rules" / "bad.yml").write_text("title: broken\ndetection:\n  a: [1\n")
    (tmp_path / "e.jsonl").write_text(GOOD)
    result = cli(tmp_path, *args, "rules", "--events", "e.jsonl")
    assert result.returncode == 3
    assert "bad.yml" in result.stderr and "Traceback" not in result.stderr


def test_mitre_check_without_data_is_not_a_pass(tmp_path):
    result = subprocess.run(
        [sys.executable, "shenron.py", "--check-mitre-drift", "--drift-offline",
         "--drift-cache", str(tmp_path / "none.json")],
        cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert result.returncode == 3
    assert "not checked" in result.stderr


def test_empty_verification_does_not_list_fields_as_pass(tmp_path):
    path = tmp_path / "e.jsonl"
    path.write_text("")
    result = cli(tmp_path, "artifact", "verify", path)
    assert result.returncode == 1 and "PASS" not in result.stdout
