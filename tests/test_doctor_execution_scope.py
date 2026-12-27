"""doctor must judge the latest execution and fail when it cannot confirm a pass."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from core.cli.commands.doctor import KEY_FIELDS

ROOT = Path(__file__).resolve().parents[1]


def rec(layer="a", session=None, *missing):
    record = {field: "x" for field in KEY_FIELDS if field not in missing}
    record["layer"] = layer
    if session:
        record["session_id"] = session
    return record


def doctor(tmp_path, records, *args, raw=""):
    path = tmp_path / "events.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in records) + raw)
    return subprocess.run([sys.executable, str(ROOT / "shenron.py"), "doctor", "--events", str(path), *args],
                          cwd=tmp_path, env={**os.environ, "SHENRON_HOME": str(tmp_path / "home")},
                          capture_output=True, text=True, timeout=60)


@pytest.mark.parametrize("old,new", [
    ([rec("a", "1")], [rec("a", "2", "phase")]),
    ([rec("a"), rec("b")], [rec("a", None, "phase")]),
], ids=["session-ids", "no-session-ids"])
def test_older_execution_does_not_hide_a_gap(tmp_path, old, new):
    result = doctor(tmp_path, old + new)
    assert result.returncode == 1
    assert "[GAPS]" in result.stdout and "[PASS]" not in result.stdout


def test_older_gap_does_not_fail_a_fixed_layer(tmp_path):
    assert doctor(tmp_path, [rec("a", "1", "phase"), rec("a", "2")]).returncode == 0


def test_fields_are_still_combined_within_one_execution(tmp_path):
    assert doctor(tmp_path, [rec("a", "1", "phase"), rec("a", "1", "mitre_techniques")]).returncode == 0


@pytest.mark.parametrize("raw", ["{truncated\n", "[]\n"])
def test_unreadable_lines_are_not_a_pass(tmp_path, raw):
    result = doctor(tmp_path, [rec("a", "1")], "--json", raw=raw)
    assert result.returncode == 1
    assert "[PASS]" not in result.stdout
    assert json.loads(result.stdout[result.stdout.index("\n{"):])["pass"] is False


def test_no_evidence_is_not_a_pass(tmp_path):
    assert doctor(tmp_path, []).returncode == 1
    assert doctor(tmp_path, [rec()], "--layer", "absent").returncode == 1


def test_two_full_runs_still_pass(tmp_path):
    env = {**os.environ, "SHENRON_HOME": str(tmp_path / "home")}
    for args in (("run", "all"), ("run", "all"), ("doctor",)):
        result = subprocess.run([sys.executable, str(ROOT / "shenron.py"), *args], cwd=tmp_path,
                                env=env, capture_output=True, text=True, timeout=120)
        assert result.returncode == 0, result.stdout[-800:]
