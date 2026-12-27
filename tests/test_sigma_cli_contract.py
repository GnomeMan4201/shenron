"""Regression coverage for the modern and legacy Sigma CLI status contract."""
import json
import re

import pytest

from tests.test_sigma_ingestion import backend, cli


ROUTES = ("single", "dir", "legacy-single", "legacy-dir")
RULE = """title: Neutral inventory control
status: test
logsource:
  category: process_creation
  product: windows
detection:
  selection:
    CommandLine: inventory
  condition: selection
"""


@pytest.fixture
def neutral_inputs(tmp_path):
    rules = tmp_path / "rules"
    rules.mkdir()
    rule = rules / "a_rule.yml"
    rule.write_text(RULE, encoding="utf-8")
    evidence = tmp_path / "events.jsonl"
    evidence.write_text(json.dumps({"command_sim": "inventory"}) + "\n", encoding="utf-8")
    return rule, evidence


def args_for(route, rule, evidence):
    target = str(rule.parent if route.endswith("dir") else rule)
    if route == "single":
        args = ["sigma", "validate", target]
    elif route == "dir":
        args = ["sigma", "validate-dir", target]
    elif route == "legacy-single":
        args = ["--validate-sigma", target]
    else:
        args = ["--validate-sigma-dir", target]
    return args + (["--events", str(evidence)] if evidence is not None else [])


@pytest.mark.parametrize("route", ROUTES)
def test_invalid_condition_exit(neutral_inputs, backend, route, tmp_path):
    rule, evidence = neutral_inputs
    rule.write_text(RULE.replace("Neutral inventory control", "Invalid condition control")
                    .replace("condition: selection", "condition: unknown_block"),
                    encoding="utf-8")
    if route.endswith("dir"):
        (rule.parent / "z_valid.yml").write_text(RULE, encoding="utf-8")
    completed = cli(args_for(route, rule, evidence), backend, tmp_path)
    assert completed.returncode == 3, completed.stdout + completed.stderr
    assert "[ERROR]" in completed.stderr
    assert str(rule) in completed.stderr
    assert "Traceback" not in completed.stderr
    assert "ERROR" in completed.stdout
    if route.endswith("dir"):
        # A returned rule ERROR does not prevent independent verdicts for
        # later rules, but the batch is unsuccessful overall.
        assert "Neutral inventory control" in completed.stdout
        assert "Summary: {'ERROR': 1, 'TRIGGERED': 1}" in completed.stdout
    else:
        history = tmp_path / "home" / "validation_history.jsonl"
        rows = [json.loads(line) for line in history.read_text().splitlines()]
        assert len(rows) == 1 and rows[0]["data"]["verdict"] == "ERROR"
        assert rows[0]["data"]["triggered_count"] == 0


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("matched", [True, False])
def test_valid_outcomes_are_success(neutral_inputs, backend, route, matched, tmp_path):
    rule, evidence = neutral_inputs
    if not matched:
        evidence.write_text(json.dumps({"command_sim": "catalog"}) + "\n", encoding="utf-8")
    completed = cli(args_for(route, rule, evidence), backend, tmp_path)
    assert completed.returncode == 0, completed.stdout + completed.stderr
    # The limited fallback evaluator may announce itself; nothing else is expected.
    assert not [line for line in completed.stderr.splitlines() if "pySigma is unavailable" not in line]
    if route.endswith("dir"):
        expected = "TRIGGERED" if matched else "NOT_TRIGGERED"
        assert re.search(r"^\s+\[[+-]\]\s+" + expected + r"\s+", completed.stdout, re.M)
    else:
        expected = "TRIGGERED" if matched else "NOT TRIGGERED"
        assert re.search(r"^\s+STATUS:\s+" + expected + r"\s*$", completed.stdout, re.M)


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("bad_input", ["yaml_syntax", "yaml_scalar", "corrupt_jsonl", "missing_evidence"])
def test_known_input_errors_exit_three(neutral_inputs, backend, route, bad_input, tmp_path):
    rule, evidence = neutral_inputs
    if bad_input == "yaml_syntax":
        rule.write_text("title: [unterminated\n", encoding="utf-8")
    elif bad_input == "yaml_scalar":
        rule.write_text("not-a-mapping\n", encoding="utf-8")
    elif bad_input == "corrupt_jsonl":
        with evidence.open("a", encoding="utf-8") as stream:
            stream.write("{broken\n")
    else:
        evidence.unlink()
    completed = cli(args_for(route, rule, evidence), backend, tmp_path)
    assert completed.returncode == 3, completed.stdout + completed.stderr
    assert "[ERROR]" in completed.stderr and "Traceback" not in completed.stderr
    assert str(rule) in completed.stderr
    if bad_input in ("corrupt_jsonl", "missing_evidence"):
        assert str(evidence) in completed.stderr
    assert not (tmp_path / "home" / "validation_history.jsonl").exists()


@pytest.mark.parametrize("route", ROUTES)
def test_missing_events_is_usage_error(neutral_inputs, backend, route, tmp_path):
    rule, _ = neutral_inputs
    completed = cli(args_for(route, rule, None), backend, tmp_path)
    assert completed.returncode == 2, completed.stdout + completed.stderr
    assert "--events" in completed.stderr


@pytest.mark.parametrize("route", ["dir", "legacy-dir"])
def test_empty_rule_directory_is_not_success(neutral_inputs, backend, route, tmp_path):
    rule, evidence = neutral_inputs
    rule.unlink()
    completed = cli(args_for(route, rule, evidence), backend, tmp_path)
    assert completed.returncode == 1, completed.stdout + completed.stderr
    assert "No .yml files" in completed.stdout
