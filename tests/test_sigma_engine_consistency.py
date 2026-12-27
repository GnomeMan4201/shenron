"""Every command must evaluate Sigma rules with pySigma and reach the same verdicts."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
RULE = """title: Needs pySigma
id: 11111111-2222-4333-8444-555555555555
status: test
logsource: {category: test}
detection:
  selection:
    behavior_class|re: '^periodic_[a-z]+$'
  condition: selection
"""


def with_path(first):
    """Add to PYTHONPATH without dropping entries: an RPM build supplies pySigma there."""
    return os.pathsep.join(filter(None, [str(first), os.environ.get("PYTHONPATH")]))


@pytest.fixture
def cli(tmp_path):
    (tmp_path / "rules").mkdir()
    (tmp_path / "rules" / "r.yml").write_text(RULE)
    (tmp_path / "e.jsonl").write_text(json.dumps(
        {"layer": "x", "behavior_class": "periodic_beacon", "simulation_only": True}) + "\n")

    def run(*args, code=None):
        command = ["-c", code] if code else [str(ROOT / "shenron.py"), *args]
        env = {**os.environ, "SHENRON_HOME": str(tmp_path / "home"), "PYTHONPATH": with_path(ROOT),
               "SHENRON_REPORT_DIR": str(tmp_path / "out")}
        return subprocess.run([sys.executable, *command], cwd=tmp_path, env=env,
                              capture_output=True, text=True, timeout=120)
    return run


@pytest.mark.parametrize("args", [("sigma", "validate"), ("--validate-sigma",)], ids=" ".join)
def test_single_rule_commands_use_pysigma(cli, args):
    result = cli(*args, "rules/r.yml", "--events", "e.jsonl")
    assert "Detection [pysigma]" in result.stdout, result.stdout
    assert re.search(r"STATUS:\s+TRIGGERED", result.stdout), result.stdout
    assert "[WARN]" not in result.stderr


def test_directory_commands_agree(cli):
    outputs = [cli(*args, "rules", "--events", "e.jsonl").stdout
               for args in (("sigma", "validate-dir"), ("--validate-sigma-dir",))]
    summaries = [re.search(r"Summary: (.*)", out).group(1) for out in outputs]
    assert summaries == ["{'TRIGGERED': 1}"] * 2


def test_shipped_rules_get_the_same_verdicts_from_both_commands(cli, tmp_path):
    assert cli("campaign", "--scenario", "apt29-style", "--output", "c.jsonl").returncode == 0
    rules = str(ROOT / "sigma" / "rules")
    lines = [[line for line in cli(*args, rules, "--events", "c.jsonl").stdout.splitlines()
              if re.match(r"\s+\[.\] ", line)]
             for args in (("sigma", "validate-dir"), ("--validate-sigma-dir",))]
    assert lines[0] and lines[0] == lines[1]


def test_importing_legacy_commands_does_not_shadow_pysigma(cli):
    result = cli(code="import core.cli.commands.legacy, sigma.collection; print(sigma.__file__)")
    assert result.returncode == 0, result.stderr
    assert "core/sigma" not in result.stdout


def test_fallback_is_announced(cli):
    code = ("import sys; sys.modules['sigma'] = None\n"
            "from core.sigma.evaluator import evaluate_sigma_rule as e\n"
            "e('rules/r.yml', 'e.jsonl'); e('rules/r.yml', 'e.jsonl')\n")
    result = cli(code=code)
    assert result.stderr.count("pySigma is unavailable") == 1, result.stderr
