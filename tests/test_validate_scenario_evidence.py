"""validate must evaluate the scenario it names, not the bundled demo file."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

from core.campaign.builder import SCENARIOS

ROOT = Path(__file__).resolve().parents[1]


def validate(tmp_path, *args):
    return subprocess.run(
        [sys.executable, str(ROOT / "shenron.py"), "validate", "--rules", str(ROOT / "sigma/rules"),
         "--no-mutations", *map(str, args)],
        cwd=tmp_path, env={**os.environ, "SHENRON_HOME": str(tmp_path / "home")},
        capture_output=True, text=True, timeout=120)


def field(result, name):
    return re.search(rf"\[VALIDATE\] {name}\s+: (.*)", result.stdout).group(1)


@pytest.mark.parametrize("name", ["ransomware-precursor", "supply-chain"])
def test_named_scenario_is_generated_and_evaluated(tmp_path, name):
    result = validate(tmp_path, "--scenario", name, "--out", "report.md")
    assert result.returncode in (0, 1), result.stderr
    assert field(result, "Scenario") == name
    artifact = tmp_path / field(result, "Artifact")
    layers = {json.loads(line)["layer"] for line in artifact.read_text().splitlines()}
    assert layers == {layer for _, layer in SCENARIOS[name]}
    report = (tmp_path / "report.md").read_text()
    assert name in report and artifact.name in report


def test_default_is_labelled_as_the_demo(tmp_path):
    result = validate(tmp_path)
    assert field(result, "Scenario") == "bundled demo"
    assert field(result, "Artifact").endswith("artifacts/demo/shenron_demo_run.jsonl")


def test_unknown_scenario_is_an_error(tmp_path):
    result = validate(tmp_path, "--scenario", "nope")
    assert result.returncode == 3
    assert "Unknown scenario" in result.stderr


def test_scenario_and_artifact_cannot_be_combined(tmp_path):
    assert validate(tmp_path, "--scenario", "supply-chain", "--artifact", "x.jsonl").returncode == 2
