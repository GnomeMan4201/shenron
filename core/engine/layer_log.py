"""Write a layer's events to the artifact log."""
import json
import uuid

from core.config import artifact_log_path


def write_events(events: list) -> list:
    """Append events, adding the record and session IDs that every record carries."""
    session_id = str(uuid.uuid4())
    events = [{"artifact_id": str(uuid.uuid4()), "session_id": session_id, **event} for event in events]
    path = artifact_log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.writelines(json.dumps(event) + "\n" for event in events)
    return events
