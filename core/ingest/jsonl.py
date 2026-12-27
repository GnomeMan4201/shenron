"""Strict JSONL evidence ingestion shared by assumption and Sigma validators."""
import json
from pathlib import Path


class ArtifactInputError(ValueError):
    """Evidence could not be read as a complete stream of JSON objects."""


class DuplicateKeyError(Exception):
    pass


def reject_duplicate_keys(pairs):
    # json.loads keeps the last value of a repeated key silently, which can
    # erase evidence (e.g. a technique list) that is visible in the file.
    # The hook runs for every object, so nested duplicates are rejected too.
    record = {}
    for key, value in pairs:
        if key in record:
            raise DuplicateKeyError(key)
        record[key] = value
    return record


def load_evidence(path) -> list:
    """Load every record, rejecting missing, malformed and empty evidence."""
    if not Path(path).is_file():
        raise ArtifactInputError(f"Evidence file not found: {path}")
    records = load_jsonl_objects(path)
    if not records:
        raise ArtifactInputError(f"No events in {path}: nothing was evaluated")
    return records


def load_jsonl_objects(path, *, record_validator=None) -> list:
    source = Path(path)
    records = []
    # Decode physical lines separately: text buffering can encounter invalid
    # bytes from later lines before yielding the current one. Preserve the
    # universal LF/CRLF/CR line boundaries accepted by the original text reader.
    with source.open("rb") as stream:
        line_number = 0
        for chunk in stream:
            for raw_line in chunk.splitlines(keepends=True):
                line_number += 1
                try:
                    line = raw_line.decode("utf-8")
                except UnicodeDecodeError as exc:
                    raise ArtifactInputError(
                        f"Invalid UTF-8 in {source} at line {line_number}: {exc}"
                    ) from exc
                if not line.strip():
                    continue
                try:
                    record = json.loads(line, object_pairs_hook=reject_duplicate_keys)
                except DuplicateKeyError as exc:
                    raise ArtifactInputError(
                        f"Malformed JSONL: duplicate key {exc.args[0]!r} "
                        f"in {source} at line {line_number}"
                    ) from None
                except json.JSONDecodeError as exc:
                    raise ArtifactInputError(
                        f"Malformed JSONL in {source} at line {line_number}: {exc}"
                    ) from exc
                if not isinstance(record, dict):
                    raise ArtifactInputError(
                        f"Expected an object in {source} at line {line_number}"
                    )
                if record_validator is not None:
                    record_validator(record, line_number, source)
                records.append(record)
    return records
