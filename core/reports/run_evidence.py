"""Tie each run to exactly the artifact-log bytes written while it ran.

The artifact log accumulates across runs and its records carry no run ID. Layer
names repeat between runs, and some layers write no timestamp or one without a
timezone, so neither identifies a run. Runs instead record the byte range they
appended and its hash.

Limit: two runs writing to the same log at the same time are not separated.
"""
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path

from core.config import artifact_log_path, get_log_dir

RECORDED = "recorded log range"
NOT_RECORDED = "unavailable: this run predates evidence ranges; run it again"
MISSING = "unavailable: the artifact log is missing or shorter than when this run ended"
CHANGED = "unavailable: this run's part of the artifact log has changed"


@dataclass
class RunEvidence:
    artifacts: list = field(default_factory=list)
    basis: str = NOT_RECORDED

    @property
    def available(self) -> bool:
        return self.basis == RECORDED


def log_position() -> tuple:
    """Return the artifact log's path and current size. Call before a run starts."""
    path = artifact_log_path()
    return path, path.stat().st_size if path.exists() else 0


def _read(path: Path, start: int, end: int) -> bytes:
    with open(path, "rb") as f:
        f.seek(start)
        return f.read(end - start)


def _parse(data: bytes) -> list:
    records = []
    for line in data.decode("utf-8", errors="replace").splitlines():
        if line.strip():
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(record, dict):
                records.append(record)
    return records


def artifacts_since(position: tuple) -> list:
    """Return the records appended to the log since log_position()."""
    path, start = position
    return _parse(_read(path, start, path.stat().st_size)) if path.exists() else []


def evidence_range(position: tuple) -> dict:
    """Describe what was appended since log_position(), for the run's timeline record."""
    path, start = position
    end = path.stat().st_size if path.exists() else start
    data = _read(path, start, end) if end > start else b""
    name = path.name if path.parent == get_log_dir() else str(path)
    return {"log": name, "start": start, "end": end, "sha256": hashlib.sha256(data).hexdigest()}


def load_run_evidence(run: dict) -> RunEvidence:
    """Load only the records a run wrote. Never substitutes records from other runs."""
    span = run.get("artifact_evidence")
    if not isinstance(span, dict):
        return RunEvidence()
    if span["end"] <= span["start"]:
        return RunEvidence([], RECORDED)
    path = get_log_dir() / span["log"]
    if not path.exists() or path.stat().st_size < span["end"]:
        return RunEvidence([], MISSING)
    data = _read(path, span["start"], span["end"])
    if hashlib.sha256(data).hexdigest() != span["sha256"]:
        return RunEvidence([], CHANGED)
    return RunEvidence(_parse(data), RECORDED)
