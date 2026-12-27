"""A layer that fails must never be reported, counted or replaced as a success."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
LAYER = "beacon_emitter_cloak"
CRASH = f'''
from core.engine.payload_registry import register_payload

@register_payload(name="{LAYER}")
def main(**kwargs):
    raise RuntimeError("injected crash")
'''


def with_path(first):
    """Add to PYTHONPATH without dropping entries: an RPM build supplies pySigma there."""
    return os.pathsep.join(filter(None, [str(first), os.environ.get("PYTHONPATH")]))


@pytest.fixture(params=[CRASH, "def broken(:\n"], ids=["raises", "does-not-load"])
def broken(request, tmp_path):
    """A SHENRON copy in which one real layer fails."""
    app = tmp_path / "app"
    ignore = shutil.ignore_patterns("__pycache__")
    for name in ("core", "schemas", "sigma", "assumptions", "taxonomy"):
        shutil.copytree(ROOT / name, app / name, ignore=ignore)
    for name in ("shenron.py", "shenron_manifest.json", "shenron.config.yml", "pyproject.toml"):
        shutil.copy2(ROOT / name, app / name)
    (app / "core" / "layers" / f"{LAYER}.py").write_text(request.param)

    def run(*args):
        env = {**os.environ, "SHENRON_HOME": str(tmp_path / "home"), "PYTHONPATH": with_path(app)}
        env.pop("SHENRON_SCOPED_LOG", None)
        return subprocess.run([sys.executable, *args], cwd=app, env=env,
                              capture_output=True, text=True, timeout=120)
    run.app, run.home = app, tmp_path / "home"
    return run


@pytest.mark.parametrize("args", [
    ("run", LAYER), ("--run", LAYER), ("--layer", LAYER),
    ("run", "c2"), ("--run", "c2"), ("--categories", "c2"),
    ("--scenario", "recon_to_exfil"), ("--scenario", "no_such_scenario"),
], ids=" ".join)
def test_failed_layer_exits_nonzero(broken, args):
    result = broken("shenron.py", *args)
    assert result.returncode == 1, result.stdout + result.stderr


def test_scenario_timeline_records_the_failure(broken):
    broken("shenron.py", "--scenario", "recon_to_exfil")
    end = json.loads((broken.home / "logs" / "scenario_timelines.jsonl").read_text().splitlines()[-1])
    assert (end["stages_ok"], end["stages_failed"]) == (2, 2)


def test_campaign_does_not_invent_evidence_for_a_failed_layer(broken):
    code = (
        "from core.campaign.builder import CampaignBuilder, CampaignStage\n"
        f"CampaignBuilder.from_custom_sequence([(CampaignStage.EXECUTION, '{LAYER}')]).build()\n"
    )
    result = broken("-c", code)
    assert result.returncode != 0
    assert "LayerExecutionError" in result.stderr


def test_bananatree_excludes_failed_layers(broken):
    scenario = broken.app / "cycle.json"
    scenario.write_text(json.dumps({"name": "c", "phases": {"SIMULATE": {"layers": [LAYER]}}}))
    code = (
        "from core.scenarios.runner import run_scenario\n"
        f"c = run_scenario({str(scenario)!r}, dry_run=False, verbose=False)\n"
        "p = list(c.phases.values())[0] if isinstance(c.phases, dict) else c.phases[0]\n"
        "assert p.layers_run == [] and p.errors, (p.layers_run, p.errors)\n"
    )
    result = broken("-c", code)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("args", [("run", "c2"), ("--run", "c2"), ("--scenario", "recon_to_exfil"),
                                  ("campaign", "--scenario", "apt29-style")], ids=" ".join)
def test_healthy_layers_still_exit_zero(tmp_path, args):
    result = subprocess.run([sys.executable, str(ROOT / "shenron.py"), *args], cwd=tmp_path,
                            env={**os.environ, "SHENRON_HOME": str(tmp_path / "home")},
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
