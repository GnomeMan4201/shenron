"""Input that cannot be used must be reported, and machine output must stay readable."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from core.brittleness.scorer import BrittlenessScorer
from core.campaign.correlation import CorrelationBrittlenessScorer
from core.mutation.sigma_aware import SigmaTargetExtractor
from core.settings import ConfigError

ROOT = Path(__file__).resolve().parents[1]
RULES = str(ROOT / "sigma/rules/c2")


def run_cli(tmp_path, *args, cwd=None):
    return subprocess.run([sys.executable, str(ROOT / "shenron.py"), *args], cwd=cwd or tmp_path, text=True,
                          capture_output=True, timeout=120,
                          env={**os.environ, "SHENRON_HOME": str(tmp_path / "home")})


def config(tmp_path, text):
    path = tmp_path / "shenron.config.yml"
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_shipped_and_missing_config_load(tmp_path):
    shipped = str(ROOT / "shenron.config.yml")
    assert BrittlenessScorer.load_weights_from_config(shipped)["case_flip"] == 1.0
    assert CorrelationBrittlenessScorer._load_time_threshold(shipped) == 6
    missing = str(tmp_path / "none.yml")
    assert BrittlenessScorer.load_weights_from_config(missing) == {}
    assert BrittlenessScorer.load_weights_from_config(config(tmp_path, "")) == {}
    assert CorrelationBrittlenessScorer._load_time_threshold(missing) == 6


@pytest.mark.parametrize("text", [
    "brittleness: [broken\n", "- a list\n", "brittleness: 3\n", "brittleness:\n  weights: 3\n",
    "brittleness:\n  weights: {case_flip: high}\n", "brittleness:\n  weights: {case_flop: 1.0}\n",
])
def test_unusable_weights_are_an_error(tmp_path, text):
    with pytest.raises(ConfigError):
        BrittlenessScorer.load_weights_from_config(config(tmp_path, text))


@pytest.mark.parametrize("value", ["soon", "-1", "true", "1.5"])
def test_unusable_time_threshold_is_an_error(tmp_path, value):
    path = config(tmp_path, f"brittleness: {{correlation_time_threshold_hours: {value}}}\n")
    with pytest.raises(ConfigError):
        CorrelationBrittlenessScorer._load_time_threshold(path)


def test_unusable_config_stops_the_command(tmp_path):
    shutil.copytree(RULES, tmp_path / "sigma/rules")
    config(tmp_path, "brittleness: [broken\n")
    result = run_cli(tmp_path, "campaign", "--scenario", "apt29-style", "--stress-test")
    assert result.returncode == 3, result.stdout + result.stderr
    assert "[ERROR] Cannot read shenron.config.yml" in result.stderr
    assert "Traceback" not in result.stderr


def test_unparsable_rule_is_named_and_the_rest_are_used(tmp_path, capsys):
    shutil.copy(next(Path(RULES).glob("*.yml")), tmp_path / "good.yml")
    (tmp_path / "bad.yml").write_text("title: [broken\n", encoding="utf-8")
    assert len(SigmaTargetExtractor().load_rules(str(tmp_path))) == 1
    err = capsys.readouterr().err
    assert "bad.yml" in err and "good.yml" not in err


@pytest.mark.parametrize("form", [("--format", "json"), ("--format=json",)])
def test_validate_json_is_the_whole_of_stdout(tmp_path, form):
    rows = json.loads(run_cli(tmp_path, "validate", "--rules", RULES, *form).stdout)
    assert rows and all("verdict" in row for row in rows)


def test_validate_markdown_is_the_whole_of_stdout(tmp_path):
    assert run_cli(tmp_path, "validate", "--rules", RULES, "--format", "markdown").stdout.startswith("#")


def test_doctor_json_is_the_whole_of_stdout(tmp_path):
    assert run_cli(tmp_path, "run", "stealth_mimic").returncode == 0
    assert "pass" in json.loads(run_cli(tmp_path, "doctor", "--json").stdout)


def test_table_output_still_shows_its_source(tmp_path):
    out = run_cli(tmp_path, "validate", "--rules", RULES, "--no-mutations").stdout
    assert "bundled demo" in out and "SHENRON" in out
