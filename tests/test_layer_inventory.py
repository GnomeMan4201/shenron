"""Layers that other files name must exist, and git must not ignore them."""
import json
from pathlib import Path
import shutil
import subprocess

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
