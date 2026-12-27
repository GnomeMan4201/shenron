"""core/cli/commands/artifact.py"""
import sys


def register(subparsers):
    p = subparsers.add_parser("artifact", help="artifact operations")
    sub = p.add_subparsers(dest="artifact_cmd", metavar="SUBCMD", required=True)

    # artifact verify <jsonl>
    ver = sub.add_parser("verify", help="verify safety contract on a JSONL artifact")
    ver.add_argument(
        "jsonl",
        type=str,
        metavar="JSONL_PATH",
        help="path to JSONL file, or 'latest' for the latest scenario run",
    )
    ver.set_defaults(func=_handle_verify)


def _apply_observations(result, run):
    """Fail the run if any of its layers was seen doing what the contract rules out."""
    from core.reports.run_evidence import run_observations
    from core.safety.contract import DECLARED
    executions = run_observations(run)
    unsafe = [e for e in executions if e["outcome"] != "clean"]
    if unsafe:
        result["verdict"] = "FAIL"
        result["basis"] = "prohibited actions, " + ", ".join(sorted({f"{e['outcome']} in {e['layer']}" for e in unsafe}))
    elif executions:
        result["basis"] = (f"{DECLARED}; {len(executions)} layer execution(s) were also observed "
                           "without network, process, shell or outside file activity")


def _handle_verify(args):
    """Exit 0 only when every line meets the contract."""
    from pathlib import Path
    from core.safety.contract import (
        verify_jsonl, verify_lines, print_verification, verification_to_markdown,
    )

    if args.jsonl == "latest":
        from core.reports.evidence import get_campaign_runs, load_timeline
        from core.reports.run_evidence import load_run_evidence, run_evidence_bytes
        runs = get_campaign_runs(load_timeline())
        if not runs:
            print("  [!] No scenario run recorded. Run a scenario, or name a JSONL file.")
            sys.exit(1)
        data = run_evidence_bytes(runs[-1])
        if data is None:
            print(f"  [!] Evidence {load_run_evidence(runs[-1]).basis}")
            sys.exit(1)
        jsonl_path = f"latest run {runs[-1]['run_id']}"
        result = verify_lines(data.decode("utf-8", errors="replace").splitlines(), recorded_run=True)
        _apply_observations(result, runs[-1])
    else:
        jsonl_path = args.jsonl
        if not Path(jsonl_path).exists():
            print(f"  [!] File not found: {jsonl_path}")
            sys.exit(1)
        result = verify_jsonl(jsonl_path)
    print_verification(result, source=jsonl_path)

    reports_dir = Path("reports")
    reports_dir.mkdir(exist_ok=True)
    stem = Path(jsonl_path).stem.replace(" ", "_")
    out_md = reports_dir / f"safety_verification_{stem}.md"
    out_md.write_text(verification_to_markdown(result, source=jsonl_path))
    print(f"  [REPORT]      {out_md}")
    if result["verdict"] != "PASS":
        sys.exit(1)
