"""core/cli/commands/report.py"""


def register(subparsers):
    p = subparsers.add_parser("report", help="report generation")
    sub = p.add_subparsers(dest="report_cmd", metavar="SUBCMD", required=True)

    # report html [--events <jsonl>]
    html = sub.add_parser("html", help="generate standalone HTML report from an events file or the artifact log")
    html.add_argument("--events", type=str, default=None, metavar="JSONL",
                      help="JSONL events file (default: the artifact log, all runs)")
    html.set_defaults(func=_handle_html)


def _handle_html(args):
    from pathlib import Path
    from datetime import datetime, timezone
    from collections import Counter

    from core.reports.html_report import assess_safety, generate_html_report
    from core.sigma.evaluator import evaluate_sigma_rule
    from core.assumptions.validator import validate_assumption
    from core.assumptions.legacy import documented_builtin_legacy_exclusion
    from core.assumptions.loader import load_artifacts
    from core.config import artifact_log_path

    events_path = getattr(args, "events", None) or str(artifact_log_path())

    # A file or the log can hold many runs, so do not label it as the latest one.
    given    = bool(getattr(args, "events", None))
    run_id   = "events-file" if given else "artifact-log"
    campaign = Path(events_path).name if given else "all runs in the artifact log"
    ts       = datetime.now(timezone.utc).isoformat()

    report_data = {
        "run_id":         run_id,
        "campaign_name":  campaign,
        "timestamp":      ts,
        "coverage":       {"score": 0.0, "verdict": "UNKNOWN"},
        "findings":       [],
        "mitre_coverage": {},
    }

    from core.ingest.jsonl import load_evidence
    load_evidence(events_path)
    arts    = load_artifacts(events_path)
    report_data["safety"] = assess_safety(arts)
    mitre   = Counter()
    findings = []
    for a in arts:
        techs = a.get("mitre_techniques", [])
        if isinstance(techs, str):
            techs = [techs]
        for t in techs:
            mitre[t] += 1
        if a.get("detection_opportunities"):
            findings.append(a)
    report_data["mitre_coverage"] = {t: {"count": n} for t, n in mitre.items()}
    report_data["findings"]       = findings[:50]

    sigma_results = []
    from core.resources import resource_path
    sigma_dir = Path(resource_path("sigma/rules"))
    if sigma_dir.exists() and Path(events_path).exists():
        for rp in sorted(sigma_dir.rglob("*.yml")):
            r = evaluate_sigma_rule(str(rp), events_path)
            sigma_results.append(r.to_dict())

    assumption_results = []
    assumption_exclusions = []
    assumption_dir = Path(resource_path("assumptions/examples"))
    if assumption_dir.exists() and Path(events_path).exists():
        for ap in sorted(assumption_dir.glob("*.yaml")):
            exclusion = documented_builtin_legacy_exclusion(ap, assumption_dir)
            if exclusion:
                assumption_exclusions.append(exclusion)
                continue
            r = validate_assumption(str(ap), events_path)
            assumption_results.append(r.to_dict())

    out = generate_html_report(
        report_data,
        sigma_results=sigma_results,
        assumption_results=assumption_results,
        assumption_exclusions=assumption_exclusions,
    )
    print(f"  [+] Safety: {report_data['safety']['verdict']} ({len(arts)} records)")
    print(f"  [+] HTML report: {out}")
