#!/usr/bin/env python3
"""Recount the immutable demonstration fixture; never generate or edit events."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.safety.contract import SAFETY_CONTRACT, verify_records

DEMO_DIR = ROOT / "artifacts" / "demo"
SOURCE = DEMO_DIR / "shenron_demo_run.jsonl"
SOURCE_REL = "artifacts/demo/shenron_demo_run.jsonl"


def render_reports(records: list[dict], digest: str) -> dict[str, str]:
    result = verify_records(records)
    phases = Counter(r["phase"] for r in records)
    layers = {r["layer"] for r in records}
    techniques = {t for r in records for t in r["mitre_techniques"]}
    signals = {r["signal"] for r in records if isinstance(r.get("signal"), str)}
    explicit = sum(
        r.get("simulation_only") is True and r.get("executable") is False
        for r in records
    )
    wrong = sum(f["fail"] for f in result["per_field"].values())
    run_ids = {r["run_id"] for r in records if r.get("run_id")}
    run_missing = sum(not r.get("run_id") for r in records)

    shared = [
        f"**Source:** `{SOURCE_REL}`  ",
        f"**SHA-256:** `{digest}`  ",
        "",
        "This is a recount of the committed, hash-locked synthetic fixture, not a new",
        "simulation run. The records include generator output and supplemental layer",
        "records. A declared flag is not independently observed runtime behavior.",
        "",
    ]
    demo = [
        "# SHENRON Committed Demo Evidence",
        "",
        *shared,
        "| Metric | Value |",
        "|---|---:|",
        f"| Total records | {len(records)} |",
        f"| Distinct layer names | {len(layers)} |",
        f"| Distinct declared MITRE technique IDs | {len(techniques)} |",
        f"| Distinct explicit signal labels | {len(signals)} |",
        f"| Records declaring synthetic and non-executable | {explicit} |",
        f"| Records satisfying the complete nested safety contract | {result['passed']} |",
        f"| Records missing at least one required nested field | {result['missing']} |",
        f"| Incorrect nested field values recorded | {wrong} |",
        f"| Strict nested contract verdict | {result['verdict']} |",
        "",
        f"Explicit run IDs: {len(run_ids)}. Records without a run ID: {run_missing}.",
        "Do not interpret the mixed fixture as a single complete campaign.",
        "",
        "## Declared phase labels",
        "",
        "| Phase | Records |",
        "|---|---:|",
        *[f"| {phase} | {count} |" for phase, count in sorted(phases.items())],
        "",
        "## Scope",
        "",
        "The strict nested contract does not pass for the complete mixed fixture:",
        f"{result['missing']} records have incomplete nested safety metadata. The basic",
        "top-level flags are not a substitute for the complete contract. See",
        "[Safety contract recount](safety_verification.md).",
        "",
        "The technique IDs describe recorded synthetic labels, not confirmed detector",
        "coverage. No claim about real-world validation, runtime safety, or detection",
        "effectiveness follows from these counts.",
        "",
        "Recompute both reports from the repository root with",
        "`python scripts/verify_committed_demo.py --write`; check them without writing",
        "with `python scripts/verify_committed_demo.py`.",
        "",
    ]
    safety = [
        "# SHENRON Committed Demo Safety Contract Recount",
        "",
        *shared,
        f"**Records checked:** {result['total']}  ",
        f"**Strict nested contract verdict:** {result['verdict']}  ",
        f"**Complete records:** {result['passed']}  ",
        f"**Records missing required nested fields:** {result['missing']}  ",
        f"**Incorrect nested field values recorded:** {wrong}",
        "",
        "| Nested field | Required | Pass | Incorrect | Missing |",
        "|---|---|---:|---:|---:|",
    ]
    for field, value in sorted(SAFETY_CONTRACT.items()):
        f = result["per_field"][field]
        safety.append(f"| `{field}` | `{value}` | {f['pass']} | {f['fail']} | {f['missing']} |")
    safety += [
        "",
        "Missing metadata is not evidence of an unsafe action, but cannot be counted as",
        "passing verification. The strict verifier fails closed. Top-level",
        "synthetic/non-executable declarations do not fill missing nested fields.",
        "Neither this recount nor the safety metadata proves runtime isolation.",
        "",
        "The CI safety job separately generates and validates fresh evidence; its PASS",
        "is not a PASS of this mixed committed fixture.",
        "",
    ]
    return {
        "shenron_demo_report.md": "\n".join(demo),
        "safety_verification.md": "\n".join(safety),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="rewrite only the two Markdown summaries")
    args = parser.parse_args()
    data = SOURCE.read_bytes()
    records = [json.loads(line) for line in data.splitlines() if line.strip()]
    reports = render_reports(records, hashlib.sha256(data).hexdigest())
    stale = []
    for name, expected in reports.items():
        path = DEMO_DIR / name
        if args.write:
            path.write_text(expected, encoding="utf-8")
        elif not path.exists() or path.read_text(encoding="utf-8") != expected:
            stale.append(name)
    result = verify_records(records)
    print(f"Committed fixture: {result['total']} records; {result['passed']} complete; "
          f"{result['missing']} missing nested metadata; strict verdict {result['verdict']}")
    if stale:
        print("Stale reports: " + ", ".join(stale), file=sys.stderr)
        return 1
    print("Reports written." if args.write else "Committed reports match the fixture.")
    # This is a report-consistency check, not an assertion that the fixture passes safety.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
