"""core/cli/commands/doctor.py — field emission coverage diagnostics"""
import sys


KEY_FIELDS = {
    "behavior_class",
    "detection_opportunities",
    "mitre_techniques",
    "layer",
    "phase",
}

SIGMA_FIELDS = {
    "behavior_class",
    "command_sim",
    "deploy_path_sim",
    "detection_opportunities",
    "file_path_sim",
    "full_seed_path_sim",
    "layer",
    "mitre_techniques",
    "phase",
    "port_sim",
    "sandbox_path_sim",
    "simulation_only",
    "synthetic_path",
    "target_hostname",
    "target_ip_sim",
    "target_path_sim",
    "target_pid_sim",
    "token_type_sim",
}


def register(subparsers):
    p = subparsers.add_parser(
        "doctor",
        help="check field emission coverage across layers in the artifact log",
    )
    p.add_argument(
        "--events", type=str, default=None, metavar="JSONL",
        help="artifact log to inspect (default: ~/SHENRON/logs/simulation_artifacts.jsonl)",
    )
    p.add_argument(
        "--full", action="store_true",
        help="show all sigma-reachable fields, not just key fields",
    )
    p.add_argument(
        "--layer", type=str, default=None, metavar="NAME",
        help="inspect a single layer only",
    )
    p.add_argument(
        "--json", action="store_true",
        help="output results as JSON (for CI integration)",
    )
    p.add_argument(
        "--campaign", action="store_true",
        help="run brittleness check on most recent campaign artifacts",
    )
    p.set_defaults(func=lambda args: sys.exit(_handle_doctor(args)))


def _handle_doctor(args) -> int:
    """Return 0 only when every layer's latest execution emits every field."""
    import json
    from pathlib import Path
    if getattr(args, "campaign", False):
        from core.brittleness.scorer import BrittlenessScorer
        from core.campaign.builder import Campaign, CampaignEvent, CampaignStage
        from pathlib import Path as _Path
        import os as _os, json as _json
        campaigns_dir = _Path("artifacts/campaigns")
        if not campaigns_dir.exists():
            print("  [!] No campaigns found in artifacts/campaigns/")
            return 1
        files = sorted(campaigns_dir.glob("*.jsonl"), key=_os.path.getmtime, reverse=True)
        if not files:
            print("  [!] No campaign JSONL files found.")
            return 1
        latest_file = files[0]
        print(f"\n  [DOCTOR] Loading latest campaign: {latest_file}")
        events = []
        campaign_id = ""
        r = {}
        with open(latest_file) as f:
            for line in f:
                r = _json.loads(line)
                campaign_id = r.get("campaign_id", "")
                event = CampaignEvent(
                    stage=CampaignStage(r.get("stage", "EXECUTION")),
                    layer_name=r.get("layer", ""),
                    artifact=r,
                    timestamp=r.get("timestamp", ""),
                    parent_event_id=r.get("parent_event_id"),
                    event_id=r.get("event_id", ""),
                    session_id=r.get("session_id", ""),
                    actor_id=r.get("actor_id", ""),
                    campaign_id=campaign_id,
                    causal_chain_index=r.get("causal_chain_index", 0),
                )
                events.append(event)
        c = Campaign(
            campaign_id=campaign_id,
            scenario_name=r.get("scenario_name", "unknown"),
            actor_id=events[0].actor_id if events else "",
            session_id=events[0].session_id if events else "",
            start_timestamp=events[0].timestamp if events else "",
            duration_hours=0,
            events=events,
        )
        from core.resources import resource_path
        sigma_dir = resource_path("sigma/rules")
        if not _os.path.exists(sigma_dir):
            print("  [!] Sigma rules dir not found. Cannot score.")
            return 1
        scorer = BrittlenessScorer(sigma_dir)
        report = scorer.score_campaign(c)
        print(f"  [STRESS] Campaign ID: {c.campaign_id}")
        for ab in report.per_artifact:
            most_evaded = ab.variants_that_evade[0] if ab.variants_that_evade else "none"
            print(f"    [{ab.stage}] 1 artifact | brittleness: {ab.evasion_rate:.2f} | most evaded by: {most_evaded}")
        md_path = _Path("artifacts/brittleness") / f"{c.campaign_id}_doctor_report.md"
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(report.report_to_markdown())
        print("\n  [MD]       " + str(md_path))
        return 0

    from core.config import artifact_log_path

    # Resolve events path
    events_path = getattr(args, "events", None)
    if not events_path:
        events_path = str(artifact_log_path())
    p = Path(events_path)
    if not p.exists():
        print(f"\n  [!] Artifact log not found: {events_path}")
        print(f"  Run: python3 shenron.py run all\n")
        return 1

    check_fields = SIGMA_FIELDS if getattr(args, "full", False) else KEY_FIELDS
    filter_layer = getattr(args, "layer", None)

    # Build per-layer field inventory
    layer_fields: dict[str, set] = {}
    layer_counts: dict[str, int] = {}
    # The log accumulates, so judge each layer on its latest execution only.
    # Otherwise fields from an old run would hide a gap in the current one.
    execution: dict[str, object] = {}
    unreadable: list[int] = []
    previous = None
    with open(p, encoding="utf-8", errors="replace") as f:
        for number, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                r = None
            if not isinstance(r, dict):
                unreadable.append(number)
                continue
            layer = r.get("layer", "unknown")
            # Layers without a session ID write one uninterrupted block per execution.
            session = r.get("session_id") or (execution.get(layer) if layer == previous else number)
            if execution.get(layer) != session:
                execution[layer] = session
                layer_fields.pop(layer, None)
            previous = layer
            if filter_layer and layer != filter_layer:
                continue
            if layer not in layer_fields:
                layer_fields[layer] = set()
                layer_counts[layer] = 0
            layer_counts[layer] += 1
            layer_fields[layer].update(
                k for k, v in r.items()
                if v not in (None, [], "", False)
            )

    if not layer_fields:
        if filter_layer:
            print(f"\n  [!] No records found for layer: {filter_layer}\n")
        else:
            print(f"\n  [!] No records in: {events_path}\n")
        return 1

    # Compute results
    ok_layers = []
    gap_layers = []
    for layer, fields in sorted(layer_fields.items()):
        missing = check_fields - fields
        if missing:
            gap_layers.append((layer, sorted(missing), layer_counts[layer]))
        else:
            ok_layers.append((layer, layer_counts[layer]))

    total = len(layer_fields)
    n_ok  = len(ok_layers)
    n_gap = len(gap_layers)
    mode  = "full sigma" if getattr(args, "full", False) else "key"

    # With --json, stdout holds the JSON document alone.
    say = (lambda *_: None) if getattr(args, "json", False) else print
    say()
    say(f"  SHENRON Doctor — field emission coverage ({mode} fields)")
    say(f"  Source  : {events_path}")
    say(f"  Layers  : {total}  |  OK: {n_ok}  |  Gaps: {n_gap}")
    say()

    if gap_layers:
        say(f"  {'LAYER':<45} {'EVENTS':>6}  MISSING FIELDS")
        say(f"  {'-'*44} {'------':>6}  {'-'*30}")
        for layer, missing, count in gap_layers:
            say(f"  {layer:<45} {count:>6}  {', '.join(missing)}")
        say()

    if ok_layers and (filter_layer or not gap_layers):
        say(f"  {'LAYER':<45} {'EVENTS':>6}  STATUS")
        say(f"  {'-'*44} {'------':>6}  {'-'*10}")
        for layer, count in ok_layers:
            say(f"  {layer:<45} {count:>6}  OK")
        say()

    # Summary verdict
    if unreadable:
        shown = ", ".join(map(str, unreadable[:5]))
        say(f"  [FAIL] {len(unreadable)} unreadable line(s): {shown}")
    elif n_gap == 0:
        say(f"  [PASS] All {total} layers emit all {mode} fields.")
    if n_gap:
        pct = round(n_ok / total * 100, 1)
        say(f"  [GAPS] {n_gap}/{total} layers missing fields ({pct}% coverage).")
        say()
        say(f"  Fix: add 'behavior_class' and 'detection_opportunities' to each")
        say(f"  layer's event records. See beacon_emitter_cloak.py for reference.")
    say()

    # JSON output for CI
    if getattr(args, "json", False):
        import json as _json
        result = {
            "total": total,
            "ok": n_ok,
            "gaps": n_gap,
            "coverage_pct": round(n_ok / total * 100, 1) if total else 0,
            "pass": n_gap == 0 and not unreadable,
            "unreadable_lines": unreadable,
            "gap_layers": [
                {"layer": layer, "events": count, "missing": missing}
                for layer, missing, count in gap_layers
            ],
        }
        print(_json.dumps(result, indent=2))

    if n_gap or unreadable:
        return 1
    return 0
