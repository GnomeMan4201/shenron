"""Safety verification must fail the process whenever it cannot confirm PASS."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from core.safety.contract import SAFETY_CONTRACT, make_safe_record_fields

ROOT = Path(__file__).resolve().parents[1]
SAFE = json.dumps({"layer": "x", "safety": make_safe_record_fields()})
MISSING = json.dumps({"layer": "x"})


def _wrong(field):
    fields = make_safe_record_fields()
    fields[field] = not fields[field]
    return json.dumps({"layer": "x", "safety": fields})


@pytest.fixture(params=[("--verify-safety",), ("artifact", "verify")], ids=["legacy", "subcommand"])
def verify(request, tmp_path):
    def run(text=None):
        path = tmp_path / "events.jsonl"
        if text is not None:
            path.write_text(text, encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(ROOT / "shenron.py"), *request.param, str(path)],
            cwd=tmp_path, env={**os.environ, "SHENRON_HOME": str(tmp_path / "home")},
            capture_output=True, text=True, timeout=60,
        )
    return run


def test_safe_records_exit_zero(verify):
    result = verify(f"{SAFE}\n\n{SAFE}\n")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASS" in result.stdout


@pytest.mark.parametrize("field", sorted(SAFETY_CONTRACT))
def test_each_wrong_field_exits_nonzero(verify, field):
    assert verify(f"{SAFE}\n{_wrong(field)}\n").returncode == 1


@pytest.mark.parametrize("text", [
    f"{SAFE}\n{MISSING}\n",
    f'{SAFE}\n{{"layer": "x", "safety": null}}\n',
    f"{SAFE}\n{{truncated\n",
    f"{SAFE}\n[]\n",
    "",
    "not json\n",
], ids=["missing", "null-safety", "corrupt-line", "non-object", "empty", "only-junk"])
def test_unverifiable_input_exits_nonzero_without_traceback(verify, text):
    result = verify(text)
    assert result.returncode == 1
    assert "Traceback" not in result.stderr


def test_corrupt_line_is_reported(verify, tmp_path):
    result = verify(f"{SAFE}\n{{truncated\n")
    assert "1 line(s) are not JSON objects: 2" in result.stdout
    report = (tmp_path / "reports" / "safety_verification_events.md").read_text(encoding="utf-8")
    assert "Line 2: not a JSON object" in report
    assert "All records passed" not in report


def test_missing_file_exits_nonzero(verify):
    assert verify().returncode == 1
