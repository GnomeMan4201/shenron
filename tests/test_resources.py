"""Bundled data must resolve from a checkout and from any other directory."""
import os
import subprocess
import sys
from pathlib import Path

from core.resources import INSTALL_ROOT, resource_path, script_path

ROOT = Path(__file__).resolve().parents[1]


def test_falls_back_to_bundled_copy_outside_checkout(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert resource_path("sigma/rules") == str(INSTALL_ROOT / "sigma/rules")


def test_current_directory_copy_wins(tmp_path, monkeypatch):
    (tmp_path / "sigma" / "rules").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    assert resource_path("sigma/rules") == "sigma/rules"


def test_missing_everywhere_is_unchanged(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert resource_path("no/such/data") == "no/such/data"


def test_script_never_comes_from_current_directory(tmp_path, monkeypatch):
    (tmp_path / "shenron.py").write_text("raise SystemExit(99)\n")
    monkeypatch.chdir(tmp_path)
    assert script_path("shenron.py") == str(ROOT / "shenron.py")


def test_stress_test_scores_outside_checkout(tmp_path):
    env = {**os.environ, "SHENRON_HOME": str(tmp_path / "home")}
    result = subprocess.run(
        [sys.executable, str(ROOT / "shenron.py"), "campaign",
         "--scenario", "apt29-style", "--stress-test"],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert "Skipping" not in result.stdout
    assert list((tmp_path / "artifacts" / "brittleness").glob("*_report.json"))
