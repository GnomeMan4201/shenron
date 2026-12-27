"""Every shipped example scenario must run, and name only layers that exist."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from core.engine.layer_loader import discover_canonical

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = sorted((ROOT / "scenarios" / "examples").glob("*.json"))


def cli(tmp_path, *args):
    return subprocess.run([sys.executable, str(ROOT / "shenron.py"), *map(str, args)], cwd=tmp_path,
                          env={**os.environ, "SHENRON_HOME": str(tmp_path / "home")},
                          capture_output=True, text=True, timeout=120)


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.stem)
def test_layers_exist_and_unimplemented_ones_are_labelled_correctly(path):
    canonical = discover_canonical()
    for phase in json.loads(path.read_text())["phases"].values():
        assert not [name for name in phase["layers"] if name not in canonical]
        # When one of these is implemented, move it back into "layers".
        assert not [name for name in phase.get("unimplemented_layers", []) if name in canonical]


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.stem)
def test_example_runs_from_the_cli(tmp_path, path):
    result = cli(tmp_path, "--scenario", path)
    assert result.returncode == 0, result.stdout + result.stderr
    declared = sum(len(p["layers"]) for p in json.loads(path.read_text())["phases"].values())
    records = (tmp_path / "home" / "logs" / "scenario_timelines.jsonl").read_text().splitlines()
    ran = [json.loads(line) for line in records if "bananatree_phase_end" in line]
    assert sum(len(r["layers_run"]) for r in ran) == declared
    assert not [r["errors"] for r in ran if r["errors"]]


@pytest.mark.parametrize("content,message", [
    ('{"name": "x", "phases": {"OBSERVE": {"layers": ["nope"]}}}', "Unknown layers"),
    ('{"name": "x"}', "is missing"),
    ("{", "not valid JSON"),
])
def test_bad_scenario_files_are_explained(tmp_path, content, message):
    path = tmp_path / "s.json"
    path.write_text(content)
    result = cli(tmp_path, "--scenario", path)
    assert message in result.stdout
    assert "Traceback" not in result.stderr
