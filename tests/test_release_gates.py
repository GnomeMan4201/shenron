"""Release gates: failure classes found in the December 2026 audit must stay fixed.

docs/assurance/release_gates.json maps each gate to its tests, here and in other
files. scripts/check_release_gates.py enforces them before a release.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
ASSURANCE = ROOT / "docs" / "assurance"
GATES = json.loads((ASSURANCE / "release_gates.json").read_text(encoding="utf-8"))
CLAIMS = json.loads((ASSURANCE / "claims.json").read_text(encoding="utf-8"))


def cli(home, *args):
    return subprocess.run([sys.executable, str(ROOT / "shenron.py"), *map(str, args)], cwd=home, text=True,
                          env={**os.environ, "SHENRON_HOME": str(home), "SHENRON_REPORT_DIR": str(home / "out")},
                          capture_output=True, timeout=180)


REQUIRED_GATES = {"zero-evidence", "manifest-self-matching", "layer-inventory", "concurrent-execution",
                  "corrupt-evidence", "safety-contracts", "preventive-enforcement", "public-claims"}


def test_every_gate_is_defined():
    assert set(GATES["gates"]) == REQUIRED_GATES
    assert set(GATES["ci_gates"]) == {"package-installation", "python-compatibility"}


@pytest.mark.parametrize("node", sorted({t for g in GATES["gates"].values() for t in g["tests"]}))
def test_gate_tests_exist(node):
    path, name = node.split("::")
    assert re.search(rf"^def {name}\(", (ROOT / path).read_text(encoding="utf-8"), re.M)


def test_ci_covers_every_supported_python():
    declared = set(re.findall(r"Python :: (3\.\d+)", (ROOT / "pyproject.toml").read_text(encoding="utf-8")))
    matrix = re.search(r"python-version: \[(.*)\]", (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
    assert declared and declared == set(re.findall(r"3\.\d+", matrix.group(1)))


@pytest.mark.parametrize("args", [
    ("--validate",), ("doctor",), ("artifact", "verify", "latest"),
    ("artifact", "verify", "empty.jsonl"), ("audit", "bundle", "--events", "empty.jsonl", "--out", "audit"),
    ("audit", "bundle", "--events", "empty.jsonl", "--out", "audit", "--allow-incomplete"),
    ("sigma", "validate-dir", ROOT / "sigma/rules", "--events", "empty.jsonl"),
    ("validate", "--rules", ROOT / "sigma/rules", "--artifact", "empty.jsonl"),
], ids=lambda a: " ".join(map(str, a)).replace(str(ROOT), "."))
def test_no_command_passes_without_evidence(tmp_path, args):
    (tmp_path / "empty.jsonl").write_text("")
    assert cli(tmp_path, "--scenario", "apt_kill_chain", "--dry-run").returncode == 0
    result = cli(tmp_path, *args)
    assert result.returncode != 0, result.stdout
    assert not re.search(r"\[VERDICT\]\s+PASS|\[PASS\]|Safety: PASS", result.stdout), result.stdout


def test_editing_the_manifest_cannot_raise_a_score(monkeypatch):
    """Whatever the manifest claims, a run scores only on its telemetry."""
    from core.validation import scorer
    run = {"phases": [{"layers_run": ["a"]}]}
    telemetry = [{"artifact_id": "1", "layer": "a", "simulation_only": True, "behavior_class": "seen"}]

    def score(**extra):
        detection = {"expected_events": ["seen", "absent"], "alert_signatures": [], **extra}
        monkeypatch.setattr(scorer, "_load_manifest_index", lambda: {"a": {"name": "a", "detection": detection}})
        return scorer.score_run(run, telemetry).coverage_percent
    assert score() == score(alert_signatures=["absent"]) == 50.0


def test_layers_do_nothing_unsafe_when_observed(tmp_path):
    from core.engine.layer_loader import discover_canonical
    result = cli(tmp_path, "run", "all")
    assert result.returncode == 0, result.stdout[-2000:]
    entries = [json.loads(line) for line in
               (tmp_path / "logs/layer_executions.jsonl").read_text(encoding="utf-8").splitlines()]
    assert {e["layer"] for e in entries} == set(discover_canonical())
    assert not [(e["layer"], e["events"]) for e in entries if e["outcome"] != "clean" or not e["enforced"]]


def test_a_full_run_writes_only_to_its_own_home(tmp_path):
    """Compares the file system itself, so it does not depend on the observer."""
    user_home, home, cwd = tmp_path / "user", tmp_path / "shenron", tmp_path / "cwd"
    user_home.mkdir(), cwd.mkdir()
    result = subprocess.run([sys.executable, str(ROOT / "shenron.py"), "run", "all"], cwd=cwd, text=True,
                            env={**os.environ, "HOME": str(user_home), "USERPROFILE": str(user_home),
                                 "SHENRON_HOME": str(home), "TMPDIR": str(user_home)},
                            capture_output=True, timeout=180)
    assert result.returncode == 0, result.stdout[-2000:]
    assert not list(user_home.rglob("*")) and not list(cwd.rglob("*"))
    assert [p.name for p in home.iterdir()] == ["logs"]


# ── Public claims ────────────────────────────────────────────────────────────

ARTICLES = {entry["file"]: entry for entry in CLAIMS["articles"]}


def test_every_article_is_registered():
    found = {p.relative_to(ROOT).as_posix() for p in (ROOT / "docs").rglob("*.md")
             if "devto" in p.name or p.parent.name == "articles"}
    assert found == set(ARTICLES)


@pytest.mark.parametrize("name", ARTICLES)
def test_registered_articles_are_unchanged_since_review(name):
    """An edited article needs its claims reviewed again, then a new hash."""
    text = (ROOT / name).read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(text).hexdigest() == ARTICLES[name]["sha256"]


def test_claims_point_to_existing_evidence():
    for name, entry in ARTICLES.items():
        for claim in entry["claims"]:
            assert claim["status"] in CLAIMS["status_values"], (name, claim)
            assert claim["evidence"], (name, claim)
            assert not [e for e in claim["evidence"] if not (ROOT / e).is_file()], (name, claim)
