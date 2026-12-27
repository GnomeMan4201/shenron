"""Layers that other files name must exist, and git must not ignore them."""
from collections import Counter
import json
from pathlib import Path
import os
import re
import shutil
import subprocess
import sys

import pytest

from core.engine.layer_loader import CATEGORIES, discover_canonical
from core.taxonomy import get_all_mappings

ROOT = Path(__file__).resolve().parents[1]
NAMED = {
    "categories": {layer for layers in CATEGORIES.values() for layer in layers},
    "taxonomy": set(get_all_mappings()),
    "manifest": {entry["name"] for entry in
                 json.loads((ROOT / "shenron_manifest.json").read_text(encoding="utf-8"))["layers"]},
}


@pytest.mark.parametrize("source", NAMED)
def test_every_named_layer_exists(source):
    assert not sorted(NAMED[source] - set(discover_canonical()))


def test_manifest_lists_every_layer():
    assert not sorted(set(discover_canonical()) - NAMED["manifest"])


def test_manifest_summary_matches_its_entries():
    manifest = json.loads((ROOT / "shenron_manifest.json").read_text(encoding="utf-8"))
    categories = Counter(entry["category"] for entry in manifest["layers"])
    assert manifest["summary"]["total_canonical"] == len(manifest["layers"])
    assert manifest["summary"]["by_category"] == dict(categories)


@pytest.mark.parametrize("name", ["ARCHITECTURE.md", "ARCHITECTURE_OVERVIEW.md", "EXAMPLE_WORKFLOW.md", "LIMITATIONS.md"])
def test_current_docs_state_the_real_layer_count(name):
    text = (ROOT / "docs" / name).read_text(encoding="utf-8")
    # Lines about a named release are history and keep their numbers.
    lines = [line for line in text.splitlines() if not re.search(r"v\d+\.\d+\.\d+", line)]
    counts = re.findall(r"\b(\d+)(?:-layer|(?: canonical)?(?: simulation)? layers)\b", "\n".join(lines), re.I)
    assert counts and set(counts) == {str(len(discover_canonical()))}


def test_demo_generator_marks_names_that_are_not_layers(tmp_path):
    subprocess.run([sys.executable, str(ROOT / "scripts/generate_demo_artifacts.py"), "--out-dir", str(tmp_path)],
                   check=True, capture_output=True, timeout=60)
    records = [json.loads(line) for line in
               (tmp_path / "shenron_demo_run.jsonl").read_text(encoding="utf-8").splitlines()]
    canonical = discover_canonical()
    assert records and all(r["layer_implemented"] is (r["layer"] in canonical) for r in records)
    illustrative = sum(not r["layer_implemented"] for r in records)
    report = (tmp_path / "shenron_demo_report.md").read_text(encoding="utf-8")
    assert f"| Illustrative names, not SHENRON layers | {illustrative} |" in report


def ignored(*names):
    """Return which layer files .gitignore excludes, whether or not they are tracked."""
    if not shutil.which("git") or not (ROOT / ".git").exists():
        pytest.skip("needs a git checkout")
    result = subprocess.run(["git", "check-ignore", "--no-index", *(f"core/layers/{n}.py" for n in names)],
                            cwd=ROOT, capture_output=True, text=True)
    return [Path(line).stem for line in result.stdout.splitlines()]


def test_git_does_not_ignore_layers():
    assert not ignored(*set().union(*NAMED.values()), *discover_canonical())


def test_git_still_ignores_generated_variants():
    variants = ["beacon_emitter_cloak_6Ng0b1_iE3GB2", "stealth_mimic_abcdE1_XYZabc"]
    assert ignored(*variants) == variants


# These report on SHENRON itself or supply data to other layers.
WITHOUT_TELEMETRY = {"mutation_history", "polymorph_chain_stats", "social_botnet_corpus"}


@pytest.fixture(scope="module")
def recorded_layers(tmp_path_factory):
    home = tmp_path_factory.mktemp("home")
    result = subprocess.run([sys.executable, str(ROOT / "shenron.py"), "run", "all"], cwd=home, text=True,
                            env={**os.environ, "SHENRON_HOME": str(home)}, capture_output=True, timeout=180)
    assert result.returncode == 0, result.stdout[-2000:]
    return [json.loads(line) for line in
            (home / "logs/simulation_artifacts.jsonl").read_text(encoding="utf-8").splitlines()]


def test_every_layer_records_its_telemetry(recorded_layers):
    assert {r["layer"] for r in recorded_layers} == set(discover_canonical()) - WITHOUT_TELEMETRY


def test_every_record_can_be_identified(recorded_layers):
    assert not [r["layer"] for r in recorded_layers if not r.get("artifact_id")]
    assert len({r["artifact_id"] for r in recorded_layers}) == len(recorded_layers)
