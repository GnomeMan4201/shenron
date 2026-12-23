"""core/cli/commands/sigma.py"""
import sys


def _evaluate_or_exit(rule, events, mode):
    import yaml
    from core.sigma.evaluator import evaluate_sigma_rule

    try:
        return evaluate_sigma_rule(rule, events, match_mode=mode)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        # Includes ArtifactInputError (a ValueError) and invalid YAML inputs.
        print(f"  [ERROR] {rule}: {exc}", file=sys.stderr)
        raise SystemExit(3) from None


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


def _report_rule_error(rule_path, result):
    print(f"  [ERROR] {rule_path}: {result.coverage_note or 'Rule evaluation failed'}",
          file=sys.stderr)


def validate_rule(rule, events, match_mode):
    """Display and record the verdict; an evaluator ERROR is not CLI success."""
    from core.sigma.evaluator import print_result as print_sigma_result
    from core.sigma.model import RuleVerdict
    from core.validation.history import record_validation

    result = _evaluate_or_exit(rule, events, match_mode)
    print_sigma_result(result, match_mode=match_mode)
    # Preserve the structured error verdict in history, rather than presenting
    # it as qualified evidence or dropping the diagnostic.
    record_validation(result, "sigma")
    if result.verdict == RuleVerdict.ERROR:
        _report_rule_error(rule, result)
        raise SystemExit(3)


def _handle_validate(args):
    validate_rule(args.rule, args.events, getattr(args, "match_mode", "tolerant"))


def validate_directory(directory, events, match_mode):
    """Evaluate all returned verdicts; any ERROR makes the batch unsuccessful."""
    from pathlib import Path
    from core.sigma.model import RuleVerdict

    rules = sorted(Path(directory).rglob("*.yml"))
    if not rules:
        print(f"  [!] No .yml files in {directory}")
        raise SystemExit(1)

    print(f"\n  Evaluating {len(rules)} rule(s)\n")
    counts: dict = {}
    for rp in rules:
        r = _evaluate_or_exit(str(rp), events, match_mode)
        v = r.verdict.value
        counts[v] = counts.get(v, 0) + 1
        mark = {
            "TRIGGERED": "+", "PARTIAL": "~",
            "NOT_TRIGGERED": "-", "UNSUPPORTED": "?", "ERROR": "!",
        }.get(v, " ")
        print(f"  [{mark}] {v:15s}  {r.rule_title}")
        if r.verdict == RuleVerdict.ERROR:
            _report_rule_error(rp, r)
    print(f"\n  Summary: {counts}\n")
    if counts.get(RuleVerdict.ERROR.value, 0):
        raise SystemExit(3)


def _handle_validate_dir(args):
    validate_directory(args.dir, args.events, getattr(args, "match_mode", "tolerant"))
