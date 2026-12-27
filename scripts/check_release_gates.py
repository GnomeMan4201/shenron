#!/usr/bin/env python3
"""Run the tests behind every release gate.

A gate fails if one of its tests fails, is skipped, is an expected failure, or
no longer exists, so a gate cannot be passed by removing or disabling a test.
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
GATES = ROOT / "docs" / "assurance" / "release_gates.json"


def outcomes(node_ids: list) -> dict:
    """Return {node id without parameters: [problems]}, with one entry per test that ran."""
    with tempfile.TemporaryDirectory() as folder:
        xml = Path(folder) / "gates.xml"
        subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                        f"--junitxml={xml}", *node_ids], cwd=ROOT, stdout=subprocess.DEVNULL)
        cases = ET.parse(xml).iter("testcase") if xml.exists() else []
        found = {}
        for case in cases:
            name = f"{case.get('classname').replace('.', '/')}.py::{case.get('name').split('[')[0]}"
            found.setdefault(name, []).extend(
                f"{case.get('name')}: {child.tag}" for child in case if child.tag in ("failure", "error", "skipped"))
        return found


def main() -> int:
    gates = json.loads(GATES.read_text(encoding="utf-8"))["gates"]
    found = outcomes(sorted({test for gate in gates.values() for test in gate["tests"]}))
    failed = False
    for name, gate in gates.items():
        problems = [f"{t}: did not run" for t in gate["tests"] if t not in found]
        problems += [f"{t}: {p}" for t in gate["tests"] for p in found.get(t, [])]
        print(f"  [{'FAIL' if problems else 'PASS'}] {name}: {gate['requirement']}")
        for problem in problems:
            print(f"         {problem}")
        failed |= bool(problems)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
