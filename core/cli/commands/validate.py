#!/usr/bin/env python3
"""
core/cli/commands/validate.py

shenron validate -- Score your Sigma rules against synthetic campaigns.

The primary detection engineer workflow:
  shenron validate --rules /path/to/your/sigma/rules/

What it does:
  1. Loads all Sigma rules from the specified directory
  2. Evaluates each rule against SHENRON synthetic campaign artifacts
  3. Scores brittleness: which rules break under adversarial mutations
  4. Reports which rules are robust, brittle, or have no coverage

Exit codes:
  0  All triggered rules are robust (brittleness below threshold)
  1  No rules triggered (coverage gap)
  2  One or more brittle rules detected
  3  Evaluation failure (verdict unqualified)
"""

import sys
import json
import tempfile
import os
from pathlib import Path
from typing import List


def register(subparsers):
    p = subparsers.add_parser(
        "validate",
        help="score your Sigma rules against synthetic adversary campaigns",
        description="Score detection rules for coverage and brittleness.",
    )
    p.add_argument("--rules", required=True, metavar="DIR_OR_FILE",
                   help="Sigma rules directory or single .yml file")
    source = p.add_mutually_exclusive_group()
    source.add_argument("--artifact", default=None, metavar="JSONL",
                        help="evaluate against a specific SHENRON JSONL artifact")
    source.add_argument("--scenario", default=None, metavar="NAME",
                        help="generate this campaign and evaluate against it "
                             "(default: the bundled demo evidence)")
    p.add_argument("--no-mutations", action="store_false", dest="mutations",
                   help="skip brittleness scoring, check coverage only")
    p.add_argument("--out", default=None, metavar="PATH",
                   help="write markdown report to this path")
    p.add_argument("--format", choices=["table", "json", "markdown"], default="table",
                   help="output format (default: table)")
    p.add_argument("--threshold", type=float, default=0.5, metavar="FLOAT",
                   help="brittleness threshold for warnings (default: 0.5)")
    p.set_defaults(func=run, mutations=True)
    return p


def _load_rule_paths(rules_arg):
    p = Path(rules_arg)
    if p.is_file():
        return [p]
    if p.is_dir():
        paths = sorted(p.rglob("*.yml")) + sorted(p.rglob("*.yaml"))
        return [x for x in paths if not x.name.startswith(".")]
    print(f"  [ERROR] Rules path not found: {rules_arg}")
    sys.exit(1)


def _evaluate_rules(rule_paths, artifact_path):
    from core.sigma.evaluator import evaluate_sigma_rule
    from core.sigma.model import RuleVerdict
    results = {}
    for rp in rule_paths:
        try:
            r = evaluate_sigma_rule(str(rp), artifact_path, match_mode="tolerant")
            results[str(rp)] = {
                "rule_id":        r.rule_id,
                "rule_title":     r.rule_title,
                "verdict":        r.verdict.value,
                "triggered":      r.verdict == RuleVerdict.TRIGGERED,
                "triggered_count": r.triggered_count,
            }
        except Exception as e:
            results[str(rp)] = {
                "rule_id":        Path(rp).stem,
                "rule_title":     Path(rp).stem,
                "verdict":        "ERROR",
                "triggered":      False,
                "triggered_count": 0,
                "error":          str(e),
            }
    return results


def _score_brittleness(rule_path, artifact_path):
    from core.sigma.evaluator import evaluate_sigma_rule
    from core.sigma.model import RuleVerdict
    from core.mutation.engine import (
        mutate_field_drop, mutate_timing_jitter,
        mutate_label_ambiguity, mutate_signal_density_low,
    )
    from core.mutation.sigma_aware import SigmaAwareMutator

    with open(artifact_path, encoding="utf-8") as f:
        events = [json.loads(line) for line in f if line.strip()]
    if not events:
        raise RuntimeError(f"No events available for brittleness scoring: {artifact_path}")
    baseline = evaluate_sigma_rule(rule_path, artifact_path, match_mode="tolerant")
    if baseline.verdict != RuleVerdict.TRIGGERED:
        raise RuntimeError(f"Cannot score non-triggered baseline: {baseline.verdict.value}")

    try:
        # Target only the rule being scored, so its score doesn't depend on
        # which other rules happen to share its folder.
        mutator = SigmaAwareMutator(str(rule_path))
    except Exception as exc:
        raise RuntimeError(f"Sigma-aware mutator initialization failed: {exc}") from exc

    strategies = [
        lambda e: mutate_field_drop(e, run_id="v", seed=42).records,
        lambda e: mutate_timing_jitter(e, run_id="v", seed=42).records,
        lambda e: mutate_label_ambiguity(e, run_id="v", seed=42).records,
        lambda e: mutate_signal_density_low(e, run_id="v", seed=42).records,
    ]
    for name in ("case_flip", "value_swap", "field_omit"):
        strategies.append(
            lambda e, name=name: [mutator.mutate_targeted(ev, name, seed=42) for ev in e]
        )

    evaded = 0
    completed = 0
    for index, strategy in enumerate(strategies, 1):
        temp_path = None
        try:
            mutated = strategy(events)
            with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False) as temp:
                temp_path = temp.name
                for event in mutated:
                    temp.write(json.dumps(event) + "\n")
            result = evaluate_sigma_rule(rule_path, temp_path, match_mode="tolerant")
            if result.verdict in (RuleVerdict.UNSUPPORTED, RuleVerdict.ERROR):
                raise RuntimeError(f"Evaluator returned {result.verdict.value}")
            completed += 1
            if result.verdict != RuleVerdict.TRIGGERED:
                evaded += 1
        except Exception as exc:
            raise RuntimeError(f"Mutation strategy {index} failed: {exc}") from exc
        finally:
            if temp_path:
                Path(temp_path).unlink(missing_ok=True)
    if completed == 0:
        raise RuntimeError("No mutation strategies completed")
    return round(evaded / completed, 3)


def _format_table(results, threshold):
    lines = ["", "  SHENRON Rule Validation Results", "  " + "=" * 72]
    lines.append(f"  {'Rule':<44} {'Coverage':<11} {'Brittleness':<13} Status")
    lines.append("  " + "-" * 72)
    for r in sorted(results, key=lambda x: x["brittleness"], reverse=True):
        title = r["rule_title"][:42]
        cov = "TRIGGERED" if r["triggered"] else "no coverage"
        brit = f"{r['brittleness']:.2f}" if r["triggered"] else "  --"
        if r["verdict"] == "ERROR":
            status = "EVALUATION ERROR"
            cov = "ERROR"
            brit = "  --"
        elif not r["triggered"]:
            status = "no coverage"
        elif r["brittleness"] >= threshold:
            status = "!! BRITTLE"
        elif r["brittleness"] >= 0.3:
            status = "moderate"
        else:
            status = "robust"
        lines.append(f"  {title:<44} {cov:<11} {brit:<13} {status}")
    lines.append("  " + "-" * 72)
    triggered = sum(1 for r in results if r["triggered"])
    brittle   = sum(1 for r in results if r["triggered"] and r["brittleness"] >= threshold)
    no_cov    = sum(1 for r in results if not r["triggered"] and r["verdict"] != "ERROR")
    errors    = sum(1 for r in results if r["verdict"] == "ERROR")
    lines += [
        f"",
        f"  Rules evaluated : {len(results)}",
        f"  Coverage        : {triggered}/{len(results)} rules triggered",
        f"  Brittle rules   : {brittle} (brittleness >= {threshold})",
        f"  No coverage     : {no_cov} rules never fired on this scenario",
        f"  Evaluation errors: {errors} (unqualified)",
    ]
    if brittle > 0:
        lines.append(f"")
        lines.append(f"  WARNING: {brittle} rule(s) are brittle.")
        lines.append(f"  Trivial adversarial mutations cause these rules to stop firing.")
        lines.append(f"  Broaden detection logic beyond exact field value matching.")
    if no_cov > 0:
        lines.append(f"")
        lines.append(f"  INFO: {no_cov} rule(s) had no coverage on this scenario.")
        lines.append(f"  These rules may target techniques not present in this campaign.")
    lines.append("")
    return "\n".join(lines)


def _format_markdown(results, threshold, scenario, artifact):
    triggered = sum(1 for r in results if r["triggered"])
    brittle   = [r for r in results if r["triggered"] and r["brittleness"] >= threshold]
    robust    = [r for r in results if r["triggered"] and r["brittleness"] < threshold]
    no_cov    = [r for r in results if not r["triggered"] and r["verdict"] != "ERROR"]
    errors    = [r for r in results if r["verdict"] == "ERROR"]
    lines = [
        "# SHENRON Rule Validation Report", "",
        f"**Scenario:** {scenario}  ",
        f"**Artifact:** {artifact}  ",
        f"**Rules evaluated:** {len(results)}  ",
        f"**Coverage:** {triggered}/{len(results)} triggered  ",
        f"**Brittleness threshold:** {threshold}  ", "",
        "## Summary", "",
        "| Category | Count |", "|---|---|",
        f"| Triggered | {triggered} |",
        f"| Brittle (>= {threshold}) | {len(brittle)} |",
        f"| Robust (< {threshold}) | {len(robust)} |",
        f"| No coverage | {len(no_cov)} |",
        f"| Evaluation errors (unqualified) | {len(errors)} |", "",
        "## Brittle Rules (fix these first)", "",
    ]
    if brittle:
        lines += ["| Rule | Brittleness |", "|---|---|"]
        for r in sorted(brittle, key=lambda x: x["brittleness"], reverse=True):
            lines.append(f"| {r['rule_title']} | {r['brittleness']:.2f} |")
    else:
        lines.append("*No brittle rules detected.*")
    lines += ["", "## Robust Rules", ""]
    for r in robust:
        lines.append(f"- **{r['rule_title']}** ({r['brittleness']:.2f})")
    if not robust:
        lines.append("*No robust rules.*")
    lines += ["", "## No Coverage", ""]
    for r in no_cov:
        lines.append(f"- {r['rule_title']}")
    if not no_cov:
        lines.append("*No additional no-coverage rules.*")
    if errors:
        lines += ["", "## Evaluation errors (unqualified)", ""]
        for item in errors:
            lines.append(f"- **{item['rule_title']}**: {item.get('error', 'evaluation failed')}")
    return "\n".join(lines)


def _generate_scenario(name: str) -> str:
    """Run a campaign, keep its evidence, and return the path."""
    from core.campaign.builder import CampaignBuilder, SCENARIOS

    if name not in SCENARIOS:
        print(f"  [ERROR] Unknown scenario: {name}. Available: {', '.join(SCENARIOS)}", file=sys.stderr)
        sys.exit(3)
    builder = CampaignBuilder.from_scenario(name)
    try:
        campaign = builder.build()
    except RuntimeError as exc:
        print(f"  [ERROR] {exc}", file=sys.stderr)
        sys.exit(3)
    path = Path("artifacts/campaigns") / f"{campaign.campaign_id}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(a) + "\n" for a in builder.to_jsonl()), encoding="utf-8")
    return str(path)


def run(args):
    rule_paths = _load_rule_paths(args.rules)
    if not rule_paths:
        print(f"  [ERROR] No .yml rules found in: {args.rules}")
        sys.exit(1)

    def status(line=""):
        # JSON and Markdown go to stdout alone, so that other tools can read them.
        if args.format == "table":
            print(line)

    status(f"\n  [VALIDATE] Rules        : {len(rule_paths)}")

    if args.artifact:
        artifact_path = args.artifact
        # Missing or malformed files become structured ERROR rows below. An empty
        # file would otherwise look like rules that failed to detect anything.
        if Path(artifact_path).is_file() and not Path(artifact_path).read_bytes().strip():
            print(f"  [ERROR] No events in {artifact_path}: nothing was evaluated", file=sys.stderr)
            sys.exit(3)
        scenario_name = "custom"
    elif args.scenario:
        artifact_path = _generate_scenario(args.scenario)
        scenario_name = args.scenario
    else:
        artifact_path = str(
            Path(__file__).parent.parent.parent.parent
            / "artifacts" / "demo" / "shenron_demo_run.jsonl"
        )
        scenario_name = "bundled demo"

    status(f"  [VALIDATE] Scenario     : {scenario_name}")
    status(f"  [VALIDATE] Artifact     : {artifact_path}")
    status(f"  [VALIDATE] Brittleness  : {'on' if args.mutations else 'off'}")
    status()

    eval_results = _evaluate_rules(rule_paths, artifact_path)

    final = []
    for rp, er in eval_results.items():
        if er["verdict"] == "ERROR":
            print(f"  [ERROR] {Path(rp).name}: {er.get('error', 'evaluation failed')}", file=sys.stderr)
        brit = 0.0
        if args.mutations and er["triggered"]:
            status(f"  [SCORING] {Path(rp).name}...")
            try:
                brit = _score_brittleness(rp, artifact_path)
            except Exception as exc:
                er = {**er, "verdict": "ERROR", "triggered": False, "error": str(exc)}
                print(f"  [ERROR] {Path(rp).name}: {exc}", file=sys.stderr)
        final.append({
            "rule_path":       rp,
            "rule_id":         er["rule_id"],
            "rule_title":      er["rule_title"],
            "triggered":       er["triggered"],
            "triggered_count": er["triggered_count"],
            "brittleness":     brit,
            "verdict":         er["verdict"],
            "error":           er.get("error"),
        })

    if args.format == "json":
        print(json.dumps(final, indent=2))
    elif args.format == "markdown":
        print(_format_markdown(final, args.threshold, scenario_name, artifact_path))
    else:
        print(_format_table(final, args.threshold))

    if args.out:
        md = _format_markdown(final, args.threshold, scenario_name, artifact_path)
        Path(args.out).write_text(md, encoding="utf-8")
        status(f"  [VALIDATE] Report       : {args.out}")

    brittle_count = sum(1 for r in final if r["triggered"] and r["brittleness"] >= args.threshold)
    no_cov_count  = sum(1 for r in final if not r["triggered"] and r["verdict"] != "ERROR")
    error_count = sum(1 for r in final if r["verdict"] == "ERROR")
    if error_count:
        print(f"  [ERROR] {error_count} rule evaluation(s) unqualified.", file=sys.stderr)
        sys.exit(3)
    if brittle_count > 0:
        sys.exit(2)
    elif no_cov_count == len(final):
        sys.exit(1)
    sys.exit(0)
