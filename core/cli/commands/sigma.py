"""core/cli/commands/sigma.py"""
import sys

import yaml

from core.ingest.jsonl import ArtifactInputError, load_evidence


def _evaluate_or_exit(rule, events, mode):
    from core.sigma.evaluator import evaluate_sigma_rule

    try:
        return evaluate_sigma_rule(rule, events, match_mode=mode)
    except (ArtifactInputError, OSError, ValueError, yaml.YAMLError) as exc:
        print(f"  [ERROR] {rule}: {exc}", file=sys.stderr)
        sys.exit(3)


def register(subparsers):
    p = subparsers.add_parser("sigma", help="Sigma rule evaluation")
    sub = p.add_subparsers(dest="sigma_cmd", metavar="SUBCMD", required=True)

    # sigma validate <rule> --events <jsonl>
    val = sub.add_parser("validate", help="evaluate a single Sigma rule against events")
    val.add_argument("rule", type=str, metavar="RULE_YML", help="path to Sigma rule YAML")
    val.add_argument("--events", type=str, required=True, metavar="JSONL",
                     help="JSONL events file")
    val.add_argument("--match-mode", type=str, default="tolerant",
                     choices=["tolerant", "strict", "explain"],
                     help="matching mode: tolerant (default), strict (exact only), explain (show match reasoning)")
    val.set_defaults(func=_handle_validate)

    # sigma validate-dir <dir> --events <jsonl>
    vdir = sub.add_parser("validate-dir", help="evaluate all Sigma rules in a directory")
    vdir.add_argument("dir", type=str, metavar="DIR",
                      help="directory containing .yml rule files")
    vdir.add_argument("--events", type=str, required=True, metavar="JSONL",
                      help="JSONL events file")
    vdir.add_argument("--match-mode", type=str, default="tolerant",
                     choices=["tolerant", "strict", "explain"],
                     help="matching mode: tolerant (default), strict (exact only), explain (show match reasoning)")
    vdir.set_defaults(func=_handle_validate_dir)


def _handle_validate(args):
    from core.sigma.evaluator import print_result as print_sigma_result
    from core.validation.history import record_validation

    load_evidence(args.events)
    mode = getattr(args, "match_mode", "tolerant")
    result = _evaluate_or_exit(args.rule, args.events, mode)
    print_sigma_result(result, match_mode=mode)
    record_validation(result, "sigma")
    if result.verdict.value == "ERROR":
        sys.exit(3)


def _handle_validate_dir(args):
    from pathlib import Path

    rules = sorted(Path(args.dir).rglob("*.yml"))
    if not rules:
        print(f"  [!] No .yml files in {args.dir}")
        sys.exit(1)

    load_evidence(args.events)
    print(f"\n  Evaluating {len(rules)} rule(s)\n")
    counts: dict = {}
    mode = getattr(args, "match_mode", "tolerant")
    for rp in rules:
        r = _evaluate_or_exit(str(rp), args.events, mode)
        v = r.verdict.value
        counts[v] = counts.get(v, 0) + 1
        mark = {
            "TRIGGERED": "+", "PARTIAL": "~",
            "NOT_TRIGGERED": "-", "UNSUPPORTED": "?",
        }.get(v, " ")
        print(f"  [{mark}] {v:15s}  {r.rule_title}")
    print(f"\n  Summary: {counts}\n")
    if counts.get("ERROR"):
        sys.exit(3)
