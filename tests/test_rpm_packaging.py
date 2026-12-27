"""The RPM must ship its user guide, and the guide must stay true."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUIDE = (ROOT / "packaging" / "RPM.md").read_text(encoding="utf-8")
SPEC = (ROOT / "packaging" / "shenron.spec").read_text(encoding="utf-8")
DEMO = ROOT / "artifacts" / "demo" / "shenron_demo_run.jsonl"


def _audit(events, tmp_path, *flags):
    return subprocess.run(
        [sys.executable, str(ROOT / "shenron.py"), "audit", "bundle",
         "--events", str(events), "--out", str(tmp_path / "audit"), *flags],
        cwd=tmp_path, env={**os.environ, "SHENRON_HOME": str(tmp_path / "home")},
        capture_output=True, text=True, timeout=120,
    )


def test_spec_installs_guide_and_verifies_it_during_the_build():
    install = SPEC.split("%install", 1)[1].split("%check", 1)[0]
    check = SPEC.split("%check", 1)[1].split("%files", 1)[0]
    files = SPEC.split("%files", 1)[1].split("%changelog", 1)[0]
    assert "packaging/RPM.md" in install
    assert "%{_docdir}/%{name}/RPM.md" in check
    assert "%doc %{_docdir}/%{name}/" in files


def test_guide_names_every_command_whose_script_is_not_packaged():
    install = SPEC.split("%install", 1)[1].split("%check", 1)[0]
    assert "scripts" not in install, "scripts are packaged now: update the guide"
    section = GUIDE.split("## Commands that need a source checkout", 1)[1].split("\n## ", 1)[0]
    for command in ("--demo", "--release-demo", "health", "app.py"):
        assert f"`{command}`" in section


def test_documented_demo_audit_failure_is_real(tmp_path):
    records = [json.loads(line) for line in DEMO.read_text(encoding="utf-8").splitlines() if line]
    assert f"of its {len(records)} events" in GUIDE
    result = _audit(DEMO, tmp_path)
    assert result.returncode != 0
    assert "Safety: INCOMPLETE (10 of 50 records do not pass)" in result.stdout
    assert "Safety: INCOMPLETE (10 of 50 records do not pass)" in GUIDE


@pytest.mark.parametrize("seed,code,wording", [
    (2026110500, 0, "Seed `2026110500`\nalways passes"),
    (2026110506, 1, "--seed 2026110506"),
])
def test_documented_seeds_behave_as_described(tmp_path, seed, code, wording):
    assert wording in GUIDE
    result = subprocess.run(
        [sys.executable, str(ROOT / "shenron.py"), "--validate-all-assumptions",
         "--seed", str(seed), "--scope-dir", str(tmp_path / "scope")],
        cwd=tmp_path, env={**os.environ, "SHENRON_HOME": str(tmp_path / "home")},
        capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == code, result.stdout + result.stderr


def test_documented_campaign_audit_is_real(tmp_path):
    events = tmp_path / "campaign.jsonl"
    subprocess.run(
        [sys.executable, str(ROOT / "shenron.py"), "campaign",
         "--scenario", "apt29-style", "--output", str(events)],
        cwd=tmp_path, env={**os.environ, "SHENRON_HOME": str(tmp_path / "home")},
        check=True, capture_output=True, timeout=120,
    )
    assert "--allow-incomplete" in GUIDE
    assert _audit(events, tmp_path).returncode == 1
    result = _audit(events, tmp_path, "--allow-incomplete")
    assert result.returncode == 0, result.stdout + result.stderr
