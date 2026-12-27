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

ROOT = Path(__file__).resolve().parent.parent


def known(reason):
    return pytest.mark.xfail(strict=True, raises=AssertionError, reason=reason)


def run_cli(tmp_path, *args):
    return subprocess.run([sys.executable, str(ROOT / "shenron.py"), *args], cwd=ROOT, text=True,
                          capture_output=True, timeout=120,
                          env={**os.environ, "SHENRON_HOME": str(tmp_path)})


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
