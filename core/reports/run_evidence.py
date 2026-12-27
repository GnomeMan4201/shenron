"""Tie each run to exactly the artifact-log bytes written while it ran.

The artifact log accumulates across runs and its records carry no run ID. Layer
names repeat between runs, and some layers write no timestamp or one without a
timezone, so neither identifies a run. Runs instead record the byte range they
appended and its hash.

A lock makes runs that share a log take turns, so their ranges never overlap.

Limit: Windows has no such lock here, so do not run two at once there.
"""
from contextlib import contextmanager
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path

from core.config import artifact_log_path, get_log_dir

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None

RECORDED = "recorded log range"
NOT_RECORDED = "unavailable: this run predates evidence ranges; run it again"
MISSING = "unavailable: the artifact log is missing or shorter than when this run ended"
UNREADABLE = "unavailable: this run's evidence contains lines that cannot be read"
CHANGED = "unavailable: this run's part of the artifact log has changed"


@dataclass
class RunEvidence:
    artifacts: list = field(default_factory=list)
    basis: str = NOT_RECORDED

    @property
    def available(self) -> bool:
        return self.basis == RECORDED


_lock_depth = 0


@contextmanager
def exclusive_run():
    """Hold the artifact log for one run. Nested use in the same process is allowed."""
    global _lock_depth
    if fcntl is None or _lock_depth:
        _lock_depth += 1
        try:
            yield
        finally:
            _lock_depth -= 1
        return
    path = artifact_log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_name(path.name + ".lock"), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("  [WAIT]        another run is writing to this log; waiting for it to finish")
            fcntl.flock(lock, fcntl.LOCK_EX)
        _lock_depth = 1
        try:
            yield
        finally:
            _lock_depth = 0


def log_position() -> tuple:
    """Return the artifact log's path and current size. Call before a run starts."""
    path = artifact_log_path()
    return path, path.stat().st_size if path.exists() else 0


def _read(path: Path, start: int, end: int) -> bytes:
    with open(path, "rb") as f:
        f.seek(start)
        return f.read(end - start)


def _parse(data: bytes) -> tuple:
    """Return the records and how many lines could not be read."""
    records, unreadable = [], 0
    for line in data.decode("utf-8", errors="replace").splitlines():
        if line.strip():
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                record = None
            if isinstance(record, dict):
                records.append(record)
            else:
                unreadable += 1
    return records, unreadable


def artifacts_since(position: tuple) -> list:
    """Return the records appended to the log since log_position()."""
    path, start = position
    return _parse(_read(path, start, path.stat().st_size))[0] if path.exists() else []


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
    records, unreadable = _parse(data)
    return RunEvidence([], UNREADABLE) if unreadable else RunEvidence(records, RECORDED)


def run_evidence_bytes(run: dict) -> bytes:
    """Return exactly what a run wrote, unreadable lines included. None if unavailable."""
    span = run.get("artifact_evidence")
    if load_run_evidence(run).basis not in (RECORDED, UNREADABLE):
        return None
    if span["end"] <= span["start"]:
        return b""
    return _read(get_log_dir() / span["log"], span["start"], span["end"])


def run_observations(run: dict) -> list:
    """Return the layer_execution entries recorded while this run held the log."""
    span = run.get("artifact_evidence")
    path = get_log_dir() / "layer_executions.jsonl"
    if not isinstance(span, dict) or not path.exists():
        return []
    entries = []
    for line in path.read_text(encoding="utf-8").splitlines():
        entry = json.loads(line)
        inner = entry["artifact_evidence"]
        if inner["log"] == span["log"] and span["start"] <= inner["start"] and inner["end"] <= span["end"] \
                and (inner["end"] > inner["start"] or any(entry["observed"].values())):
            entries.append(entry)
    return entries
