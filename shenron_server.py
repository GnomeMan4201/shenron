#!/usr/bin/env python3
"""
shenron_server.py — local dashboard server for SHENRON
Reads manifest, mutation history, and runs health/sigma/assumption
validation to serve a JSON payload to the operator dashboard.

Usage:
    cd ~/research_hub/repos/shenron
    python3 shenron_server.py
    # then open http://localhost:7331
"""
import json
import os
import re
import sys
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler

PORT        = 7331
REPO_ROOT   = Path(__file__).parent.resolve()
MANIFEST    = REPO_ROOT / "shenron_manifest.json"
sys.path.insert(0, str(REPO_ROOT))
from core.config import get_log_dir

ARTIFACTS   = REPO_ROOT / "artifacts" / "demo" / "shenron_demo_run.jsonl"
SIGMA_DIR   = REPO_ROOT / "sigma" / "rules"
ASSUMPTIONS = REPO_ROOT / "assumptions" / "examples"
DASHBOARD   = Path(__file__).parent / "shenron_dashboard.html"

_cache      = {}
_cache_lock = threading.Lock()
_cache_ts   = 0
CACHE_TTL   = 30  # seconds


def run_health() -> list:
    """Run `python3 shenron.py health` and parse output."""
    checks = []
    try:
        result = subprocess.run(
            [sys.executable, "shenron.py", "health", "--skip-tests"],
            capture_output=True, text=True, timeout=300,
            cwd=REPO_ROOT
        )
        for line in result.stdout.splitlines():
            line = line.strip()
            if line.startswith("[✓]") or line.startswith("[✗]"):
                passed = line.startswith("[✓]")
                rest   = line[3:].strip()
                parts  = rest.split(None, 1)
                name   = parts[0] if parts else rest
                summary= parts[1].strip() if len(parts) > 1 else ""
                checks.append({"name": name, "pass": passed, "summary": summary})
    except Exception as e:
        checks.append({"name": "health", "pass": False, "summary": str(e)})
    return checks


def load_manifest() -> dict:
    if not MANIFEST.exists():
        return {}
    with open(MANIFEST) as f:
        return json.load(f)


def load_mutation_log() -> list:
    """Read the JSONL history that the layers write, honouring SHENRON_HOME."""
    path = get_log_dir() / "mutation_history.jsonl"
    if not path.exists():
        return []
    entries = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            entries.append(entry)
    return entries


def parse_layers(manifest: dict, log: list) -> list:
    """Build per-layer stats from manifest + mutation log."""
    log_by_layer: dict = {}
    for entry in log:
        name = entry.get("payload") or entry.get("layer") or ""
        log_by_layer.setdefault(name, []).append(entry)

    layers = []
    for layer in manifest.get("layers", []):
        name     = layer.get("name", "")
        entries  = log_by_layer.get(name, [])
        runs     = len([e for e in entries if e.get("mutation") in ("loaded","executed")])
        # Some manifest entries store these as a flag or a list, not an object.
        simulation, mitre = (value if isinstance(value, dict) else {}
                             for value in (layer.get("simulation"), layer.get("mitre")))
        stealth  = layer.get("stealth_score") or layer.get("stealth") or simulation.get("fidelity_score") or 0
        # variant_count exists in manifest — expose it
        variants = layer.get("variant_count", 0)
        category = layer.get("category", "meta")
        phase    = layer.get("phase", "")
        desc     = layer.get("description", "")
        layers.append({
            "name":     name,
            "category": category,
            "phase":    phase,
            "stealth":  stealth,
            "runs":     runs,
            "variants": variants,
            "tactic":   mitre.get("tactic", ""),
            "fidelity": simulation.get("fidelity", ""),
            "description": desc[:80] if desc else "",
        })
    return layers


def run_sigma() -> list:
    """Evaluate every shipped rule against the demo artifact.

    Calls the evaluator directly: the previous version searched command output
    for "TRIGGERED", which also matches "NOT_TRIGGERED".
    """
    from core.sigma.evaluator import evaluate_sigma_rule

    results = []
    for path in sorted(SIGMA_DIR.rglob("*.yml")):
        entry = {"rule": path.stem, "verdict": "ERROR", "category": path.parent.name}
        try:
            entry["verdict"] = evaluate_sigma_rule(str(path), str(ARTIFACTS)).verdict.value
        except Exception as exc:
            entry["error"] = str(exc)
        results.append(entry)
    return results


_ASSUMPTION_ROW = re.compile(
    r"^\s*\[.\]\s+(?P<id>\w+)\s+(?P<status>[A-Z][A-Z_ -]*[A-Z])\s+\d+\s+\d+\s+\S+\.yaml\s*$"
)


def parse_assumptions(output: str) -> list:
    """Read the results table by its exact columns, never by substring."""
    rows = filter(None, map(_ASSUMPTION_ROW.match, output.splitlines()))
    return [{"id": row["id"], "status": row["status"].replace(" ", "_"), "description": ""}
            for row in rows]


def run_assumptions() -> list:
    """Run --validate-all-assumptions. A failure is reported, never shown as SUPPORTED."""
    try:
        result = subprocess.run(
            [sys.executable, "shenron.py", "--validate-all-assumptions"],
            capture_output=True, text=True, timeout=120, cwd=REPO_ROOT,
        )
        rows = parse_assumptions(result.stdout)
        reason = "no results were produced"
    except (OSError, subprocess.SubprocessError) as exc:
        rows, reason = [], str(exc)
    return rows or [{"id": "validate-all", "status": "ERROR", "description": reason}]


def parse_techniques(manifest: dict) -> list:
    """Extract MITRE technique IDs from manifest."""
    techs = []
    seen  = set()
    for layer in manifest.get("layers", []):
        mitre = layer.get("mitre")
        if not isinstance(mitre, dict):
            mitre = {"techniques": mitre if isinstance(mitre, list) else []}
        tactic = mitre.get("tactic", layer.get("category", ""))
        for tid in mitre.get("techniques", []):
            if tid not in seen:
                seen.add(tid)
                techs.append({"id": tid, "name": tactic, "category": layer.get("category","")})
    return sorted(techs, key=lambda x: x["id"])


def build_dashboard_data() -> dict:
    manifest = load_manifest()
    log      = load_mutation_log()
    health   = run_health()
    layers   = parse_layers(manifest, log)
    sigma    = run_sigma()
    assump   = run_assumptions()
    techs    = parse_techniques(manifest)

    # Compute mutation stats directly from live log
    total_mutations  = len(log)
    total_executions = sum(1 for e in log if e.get("mutation") == "executed")
    total_loads      = sum(1 for e in log if e.get("mutation") == "loaded")
    sim_artifacts    = sum(1 for e in log if e.get("mutation") in ("executed","loaded"))
    unique_payloads  = len(set(e.get("payload","") for e in log if e.get("payload")))
    fired            = sum(1 for r in sigma if r["verdict"] == "TRIGGERED")
    detection_cov    = f"{fired / len(sigma):.1%}" if sigma else ""
    mitre_status     = "unknown"
    mitre_version    = ""

    # Parse mitre version from health
    for h in health:
        if "mitre" in h.get("name","").lower() or "drift" in h.get("name","").lower():
            s = h.get("summary","")
            if "v" in s:
                m = re.search(r'v[\d.]+', s)
                if m: mitre_version = m.group(0)
            mitre_status = "current" if h["pass"] else "stale"

    return {
        "checked_at":       datetime.now(timezone.utc).isoformat(),
        "health":           health,
        "layers":           layers,
        "sigma_results":    sigma,
        "assumptions":      assump,
        "techniques":       techs,
        "mutation_log":     log[-200:],  # last 200 entries
        "total_mutations":  total_mutations,
        "total_executions": total_executions,
        "total_loads":      total_loads,
        "sim_artifacts":    sim_artifacts,
        "unique_payloads":  unique_payloads,
        "detection_coverage": str(detection_cov) if detection_cov else "—",
        "mitre_count":      len(techs),
        "mitre_status":     mitre_status,
        "mitre_version":    mitre_version,
        "assumption_count": len(assump),
        "assumption_files": len(assump),
    }


def get_cached_data() -> dict:
    global _cache_ts
    now = time.time()
    with _cache_lock:
        if now - _cache_ts > CACHE_TTL or not _cache:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] refreshing dashboard data...")
            data = build_dashboard_data()
            _cache.clear()
            _cache.update(data)
            _cache_ts = now
            print(f"[{datetime.now().strftime('%H:%M:%S')}] done — {len(data.get('layers',[]))} layers, "
                  f"{len(data.get('sigma_results',[]))} sigma rules, "
                  f"{len(data.get('techniques',[]))} techniques")
        return dict(_cache)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # suppress default logging

    def do_GET(self):
        if self.path == "/" or self.path == "/index.html":
            self._serve_file(DASHBOARD, "text/html")
        elif self.path == "/api/dashboard":
            self._serve_json(get_cached_data())
        elif self.path == "/api/refresh":
            global _cache_ts
            _cache_ts = 0
            self._serve_json(get_cached_data())
        else:
            self.send_response(404)
            self.end_headers()

    def _serve_file(self, path: Path, content_type: str):
        if not path.exists():
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"file not found")
            return
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def _serve_json(self, obj: dict):
        data = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)


def warm_cache():
    """Pre-warm cache in background thread on startup."""
    get_cached_data()


if __name__ == "__main__":
    print(f"SHENRON operator dashboard")
    print(f"  repo:   {REPO_ROOT}")
    print(f"  port:   {PORT}")
    print(f"  url:    http://localhost:{PORT}")
    print(f"  cache:  {CACHE_TTL}s TTL, auto-refreshes every 30s in browser")
    print()

    if not MANIFEST.exists():
        print(f"  [warn] manifest not found at {MANIFEST}")
        print(f"         run: python3 shenron.py --run all --dry-run")
        print()

    if not LOG_PATH.exists():
        print(f"  [warn] mutation log not found at {LOG_PATH}")
        print(f"         run: python3 shenron.py --run all")
        print()

    print("  warming cache (running health + sigma + assumptions)...")
    t = threading.Thread(target=warm_cache, daemon=True)
    t.start()

    httpd = HTTPServer(("", PORT), Handler)
    print(f"  serving at http://localhost:{PORT}")
    print(f"  ctrl+c to stop\n")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n  stopped")
