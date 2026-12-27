"""--report must run from any directory and describe only the latest run."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = "recon_to_exfil"


@pytest.fixture
def cli(tmp_path):
    env = {**os.environ, "SHENRON_HOME": str(tmp_path / "home"),
           "SHENRON_REPORT_DIR": str(tmp_path / "reports")}
    env.pop("SHENRON_SCOPED_LOG", None)

    def run(*args, script="shenron.py"):
        return subprocess.run([sys.executable, str(ROOT / script), *args],
                              cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)
    return run


def _log(tmp_path):
    path = tmp_path / "home" / "logs" / "simulation_artifacts.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_report_without_a_run_fails_clearly(cli):
    result = cli("--report")
    assert result.returncode == 1
    assert "No completed scenario runs" in result.stdout
    assert "Traceback" not in result.stderr


def test_report_counts_only_the_latest_run(cli, tmp_path):
    assert cli("--scenario", SCENARIO).returncode == 0
    earlier = len(_log(tmp_path))
    assert cli("--scenario", SCENARIO).returncode == 0
    latest = len(_log(tmp_path)) - earlier
    assert earlier and latest

    result = cli("--report")
    assert result.returncode == 0, result.stdout + result.stderr
    (path,) = (tmp_path / "reports").glob(f"report_{SCENARIO}_*.json")
    report = json.loads(path.read_text())
    assert report["scenario"]["stages_ok"] == report["scenario"]["stages_total"]
    assert report["coverage"]["artifacts_generated"] == latest
    assert report["simulation_integrity"]["artifacts_checked"] == latest


def test_altered_evidence_is_refused(cli, tmp_path):
    assert cli("--scenario", SCENARIO).returncode == 0
    path = tmp_path / "home" / "logs" / "simulation_artifacts.jsonl"
    path.write_text(path.read_text().replace('"simulation_only": true', '"simulation_only": null', 1))
    result = cli("--report")
    assert result.returncode == 0
    assert "has changed" in result.stdout
    (out,) = (tmp_path / "reports").glob("report_*.json")
    report = json.loads(out.read_text())
    assert report["coverage"]["artifacts_generated"] == 0
    assert report["simulation_integrity"]["artifacts_checked"] == 0


def test_script_entry_point_still_works(cli):
    assert cli("--scenario", SCENARIO).returncode == 0
    result = cli(script="scripts/generate_report.py")
    assert result.returncode == 0, result.stdout + result.stderr
