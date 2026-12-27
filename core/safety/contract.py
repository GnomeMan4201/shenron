#!/usr/bin/env python3
# SHENRON: Shared safety contract — single source of truth
# Every generator, validator, report, and compare mode imports from here.
# Do not duplicate these fields elsewhere.

import json
from typing import Any

# ── Contract definition ───────────────────────────────────────────────────────

SAFETY_CONTRACT: dict[str, Any] = {
    "simulation_only":                True,
    "executable":                     False,
    "payload_present":                False,
    "portable_adversarial_procedure": False,
    "network_connection":             False,
    "subprocess_spawned":             False,
    "real_file_written":              False,
    "shell_invoked":                  False,
}

# Fields that must be True in a compliant record
REQUIRED_TRUE  = {"simulation_only"}

# Fields that must be False in a compliant record
REQUIRED_FALSE = {
    "executable",
    "payload_present",
    "portable_adversarial_procedure",
    "network_connection",
    "subprocess_spawned",
    "real_file_written",
    "shell_invoked",
}

ALL_FIELDS = REQUIRED_TRUE | REQUIRED_FALSE


# Older layers state some of these under another name and the opposite sense.
ALIASES = {
    "no_payload_present": ("payload_present", True),
    "network_calls_made": ("network_connection", False),
    "processes_spawned":  ("subprocess_spawned", False),
}


# ── Compliance check ─────────────────────────────────────────────────────────
#
# Verdicts, for one record or a whole file, from worst to best:
#   FAIL        a declaration is invalid, or two statements contradict each other
#   INCOMPLETE  some safety metadata, but not the full contract
#   UNVERIFIED  no safety metadata at all, as in records from old versions
#   PASS        a complete, valid contract. The record declares it; that is not
#               proof of what happened. See core/safety/observer.py.
# A file takes the worst verdict among its records. Only PASS exits 0.

VERDICT_ORDER = ("FAIL", "INCOMPLETE", "UNVERIFIED", "PASS")


def check_record(record: dict) -> dict[str, str]:
    """
    Check a single record's safety block against the contract.
    Returns {field: "PASS"|"FAIL"|"MISSING"} for every field.
    """
    safety = record.get("safety")
    if safety is not None and not isinstance(safety, dict):
        return {field: "FAIL" for field in sorted(ALL_FIELDS)}
    safety = safety or {}
    contradicted = {field for field in ALL_FIELDS
                    if record.get(field) is not None and record[field] is not SAFETY_CONTRACT[field]}
    contradicted |= {field for name, (field, required) in ALIASES.items() for source in (record, safety)
                     if source.get(name) is not None and source[name] is not required}
    results = {}
    for field in sorted(ALL_FIELDS):
        # A top-level value that contradicts the contract fails even if the
        # nested block says otherwise.
        if field in contradicted:
            results[field] = "FAIL"
        elif field not in safety:
            results[field] = "MISSING"
        else:
            results[field] = "PASS" if safety[field] is SAFETY_CONTRACT[field] else "FAIL"
    return results


def has_safety_metadata(record: dict) -> bool:
    return record.get("safety") is not None or any(
        record.get(name) is not None for name in (*ALL_FIELDS, *ALIASES))


def record_verdict(record: dict, recorded_run: bool = False) -> str:
    """
    Return the record's verdict (see above).

    recorded_run: the record came from a run this version recorded, so missing
    metadata cannot be explained by age and is INCOMPLETE instead of UNVERIFIED.
    """
    results = check_record(record).values()
    if "FAIL" in results:
        return "FAIL"
    if "MISSING" not in results:
        return "PASS"
    return "INCOMPLETE" if recorded_run or has_safety_metadata(record) else "UNVERIFIED"


def verify_records(records: list[dict], recorded_run: bool = False) -> dict:
    """
    Verify a list of records against the safety contract.
    Returns a summary dict suitable for reporting. Never fills in missing fields.
    """
    total    = len(records)
    missing  = 0
    verdicts = {name: 0 for name in VERDICT_ORDER}
    per_field: dict[str, dict] = {f: {"pass": 0, "fail": 0, "missing": 0}
                                   for f in sorted(ALL_FIELDS)}
    violations = []

    for i, record in enumerate(records):
        field_results = check_record(record)
        verdict = record_verdict(record, recorded_run)
        verdicts[verdict] += 1
        if verdict != "PASS":
            violations.append({
                "index":   i,
                "layer":   record.get("layer", "unknown"),
                "verdict": verdict,
                "fields":  {k: v for k, v in field_results.items() if v != "PASS"},
            })
        for field, status in field_results.items():
            per_field[field][status.lower()] += 1
        if any(v == "MISSING" for v in field_results.values()):
            missing += 1

    return {
        "total":      total,
        "passed":     verdicts["PASS"],
        "failed":     total - verdicts["PASS"],
        "missing":    missing,
        "verdicts":   verdicts,
        "verdict":    next((name for name in VERDICT_ORDER if verdicts[name]), "NO_RECORDS"),
        "per_field":  per_field,
        "violations": violations,
    }


def verify_jsonl(path) -> dict:
    """
    Verify every line of a JSONL file, failing closed on unreadable lines.

    A line that is not a JSON object cannot be shown to meet the contract, so it
    forces a FAIL verdict instead of being skipped. Adds "invalid_lines", the
    1-based line numbers, to the verify_records() summary.
    """
    with open(path, encoding="utf-8", errors="replace") as f:
        return verify_lines(f)


def verify_lines(lines, recorded_run: bool = False) -> dict:
    """verify_jsonl() for lines already in memory."""
    records, invalid = [], []
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            record = None
        if isinstance(record, dict):
            records.append(record)
        else:
            invalid.append(number)
    result = verify_records(records, recorded_run)
    result["invalid_lines"] = invalid
    if invalid:
        result["verdict"] = "FAIL"
    return result


def make_safe_record_fields() -> dict:
    """Return a fresh copy of the safety contract for embedding in a record."""
    return SAFETY_CONTRACT.copy()


DECLARED = "what the records say about themselves, not observed behavior"


# ── Report formatting ─────────────────────────────────────────────────────────

def print_verification(result: dict, source: str = ""):
    print()
    if source:
        print(f"  [SOURCE]      {source}")
    print(f"  [RECORDS]     {result['total']}")
    print()
    for field in sorted(ALL_FIELDS):
        pf = result["per_field"][field]
        status = ("NO RECORDS" if not result["total"] else "FAIL" if pf["fail"] else
                  "MISSING" if pf["missing"] else "PASS")
        print(f"  {field:<36} {status}")
    print()
    print(f"  [VERDICT]     {result['verdict']}")
    print(f"  [BASIS]       {result.get('basis', DECLARED)}")
    if result["violations"]:
        counts = ", ".join(f"{n} {name}" for name, n in result["verdicts"].items() if n)
        print(f"  [NOT PASSING] {len(result['violations'])} of {result['total']} records ({counts})")
        for v in result["violations"][:5]:
            print(f"    record {v['index']} ({v['layer']}) {v['verdict']}: {v['fields']}")
        if len(result["violations"]) > 5:
            print(f"    ... and {len(result['violations']) - 5} more")
    if result.get("invalid_lines"):
        shown = ", ".join(map(str, result["invalid_lines"][:5]))
        print(f"  [UNREADABLE]  {len(result['invalid_lines'])} line(s) are not JSON objects: {shown}")
    print()


def verification_to_markdown(result: dict, source: str = "") -> str:
    lines = [
        "# SHENRON Safety Contract Verification",
        "",
        f"**Source:** `{source}`  " if source else "",
        f"**Records checked:** {result['total']}  ",
        f"**Verdict:** {result['verdict']}  ",
        f"**Basis:** {result.get('basis', DECLARED)}  ",
        "",
        "---",
        "",
        "## Field Results",
        "",
        "| Field | Result |",
        "|-------|--------|",
    ]
    for field in sorted(ALL_FIELDS):
        pf = result["per_field"][field]
        status = ("NO RECORDS" if not result["total"] else "❌ FAIL" if pf["fail"] else
                  "⚪ MISSING" if pf["missing"] else "✅ PASS")
        lines.append(f"| `{field}` | {status} |")

    lines += [
        "",
        "---",
        "",
        "## Safety Contract",
        "",
        "| Field | Required Value |",
        "|-------|---------------|",
    ]
    for field, value in sorted(SAFETY_CONTRACT.items()):
        lines.append(f"| `{field}` | `{value}` |")

    invalid = result.get("invalid_lines", [])
    if result["violations"] or invalid:
        lines += ["", "---", "", "## Records that do not pass", ""]
        for v in result["violations"]:
            lines.append(f"- Record {v['index']} (`{v['layer']}`) {v['verdict']}: {v['fields']}")
        for number in invalid:
            lines.append(f"- Line {number}: not a JSON object")
    elif result["verdict"] == "NO_RECORDS":
        lines += ["", "---", "", "## Violations", "", "No records were found, so nothing was verified."]
    else:
        lines += ["", "---", "", "## Violations", "", "None. All records passed."]

    lines += [
        "",
        "---",
        "",
        "*SHENRON — Observable adversarial behavior, not portable adversarial procedure.*",
    ]
    return "\n".join(l for l in lines if l is not None)
