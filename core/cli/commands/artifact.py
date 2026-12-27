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
        help="path to JSONL file, or 'latest'",
    )
    ver.set_defaults(func=_handle_verify)


def _handle_verify(args):
    """Exit 0 only when every line meets the contract."""
    from pathlib import Path
    from core.safety.contract import (
        verify_jsonl, print_verification, verification_to_markdown,
    )
    from core.config import artifact_log_path

    jsonl_path = str(artifact_log_path()) if args.jsonl == "latest" else args.jsonl

    if not Path(jsonl_path).exists():
        print(f"  [!] File not found: {jsonl_path}")
        sys.exit(1)

    result = verify_jsonl(jsonl_path)
    print_verification(result, source=jsonl_path)

    reports_dir = Path("reports")
    reports_dir.mkdir(exist_ok=True)
    out_md = reports_dir / f"safety_verification_{Path(jsonl_path).stem}.md"
    out_md.write_text(verification_to_markdown(result, source=jsonl_path))
    print(f"  [REPORT]      {out_md}")
    if result["verdict"] != "PASS":
        sys.exit(1)
