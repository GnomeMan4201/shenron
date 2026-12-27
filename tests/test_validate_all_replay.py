"""An unseeded validation run must report a seed that replays its verdict."""
import os
from pathlib import Path
import re
import subprocess
import sys
from types import SimpleNamespace

import pytest

from core.cli.commands import health
from core.cli.commands import validate_all as module

ROOT = Path(__file__).resolve().parents[1]
IDENTITY = {"identity": module.CATEGORY_ASSUMPTIONS["identity"]}
POSITIVE, NEGATIVE = 2026110500, 2026110506


def _args(tmp_path, seed=None, no_rerun=False):
    return SimpleNamespace(no_rerun=no_rerun, scope_dir=str(tmp_path / "scope"), seed=seed)


@pytest.fixture(autouse=True)
def identity_only(monkeypatch, tmp_path):
    monkeypatch.chdir(ROOT)
    monkeypatch.setenv("SHENRON_HOME", str(tmp_path / "home"))
    for name in list(module.CATEGORY_ASSUMPTIONS):
        if name != "identity":
            monkeypatch.delitem(module.CATEGORY_ASSUMPTIONS, name)


@pytest.mark.parametrize("seed,code", [(POSITIVE, 0), (NEGATIVE, 1)])
def test_unseeded_run_prints_the_seed_that_replays_it(tmp_path, monkeypatch, capsys, seed, code):
    monkeypatch.setattr(module, "choose_seed", lambda: seed)
    assert module.cmd_validate_all(_args(tmp_path / "a")) == code
    printed = int(re.search(r"seed\s+: (\d+) \(chosen at random", capsys.readouterr().out).group(1))
    assert module.cmd_validate_all(_args(tmp_path / "b", seed=printed)) == code
    out = capsys.readouterr().out
    assert f"{printed} (given" in out
    assert ("Replay:" in out) == (code == 1)


def test_unseeded_runs_are_not_pinned_to_one_seed():
    assert len({module.choose_seed() for _ in range(20)}) > 1


def test_reused_artifacts_do_not_claim_to_be_replayable(tmp_path, capsys):
    assert module.cmd_validate_all(_args(tmp_path, seed=NEGATIVE)) == 1
    capsys.readouterr()
    assert module.cmd_validate_all(_args(tmp_path, seed=POSITIVE, no_rerun=True)) == 1
    out = capsys.readouterr().out
    assert "seed not applied" in out
    assert "Replay:" not in out


@pytest.mark.parametrize("seed,passed", [(POSITIVE, True), (NEGATIVE, False)])
def test_health_reports_its_seed(monkeypatch, seed, passed):
    monkeypatch.setattr(module, "choose_seed", lambda: seed)
    ok, summary = health._run_validate_all()
    assert ok is passed
    assert summary.endswith(f"seed {seed}")


def test_printed_command_is_accepted_by_the_cli(tmp_path):
    result = subprocess.run(
        [sys.executable, "shenron.py", "--validate-all-assumptions", "--seed", str(2**32 - 1),
         "--scope-dir", str(tmp_path / "scope")],
        cwd=ROOT, env={**os.environ, "SHENRON_HOME": str(tmp_path / "home")},
        capture_output=True, text=True, timeout=120,
    )
    assert "VERDICT" in result.stdout, result.stderr
