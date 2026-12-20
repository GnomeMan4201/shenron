#!/usr/bin/env python3
"""Smoke-test the built dashboard and its read-only local evidence endpoints."""
import json
from html.parser import HTMLParser
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import app


class AssetLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script" and attrs.get("src"):
            self.paths.append(attrs["src"])
        if tag == "link" and attrs.get("rel") in ("stylesheet", "modulepreload"):
            self.paths.append(attrs["href"])


def main():
    client = app.test_client()
    home = client.get("/")
    assert home.status_code == 200
    parser = AssetLinks()
    parser.feed(home.get_data(as_text=True))
    assert any(p.endswith(".js") for p in parser.paths), "compiled JavaScript missing"
    assert any(p.endswith(".css") for p in parser.paths), "compiled stylesheet missing"
    for path in parser.paths:
        assert path.startswith("/") and not path.startswith("//"), path
        response = client.get(path)
        assert response.status_code == 200 and response.data, path
        assert response.mimetype != "text/html", f"unexpected HTML fallback for {path}"

    health = client.get("/api/health")
    assert health.status_code == 200
    h = health.get_json()
    assert h["ok"] and h["frontend_dist"] and h["demo_artifact"] and h["rules_count"] > 0
    rules = client.get("/api/rules")
    assert rules.status_code == 200
    assert len(rules.get_json()["rules"]) == h["rules_count"]

    fixture = ROOT / "artifacts" / "demo" / "shenron_demo_run.jsonl"
    records = [json.loads(line) for line in fixture.read_text().splitlines() if line.strip()]
    response = client.get("/api/artifact")
    assert response.status_code == 200
    artifact = response.get_json()
    assert not artifact["errors"] and artifact["count"] == len(records)
    assert [
        {k: v for k, v in e.items() if k != "_matched_rules"} for e in artifact["events"]
    ] == records
    print(f"Dashboard smoke passed: {len(parser.paths)} built assets, "
          f"{h['rules_count']} rules, {len(records)} unchanged synthetic records.")


if __name__ == "__main__":
    main()
