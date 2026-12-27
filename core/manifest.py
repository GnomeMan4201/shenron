"""Read shenron_manifest.json with every layer in one shape.

Six entries use a compact form: "mitre" and "detection" are lists and
"simulation" is a flag. Reading them as objects crashed reports and validation.
"""
import json
from pathlib import Path


def normalize_layer(layer: dict) -> dict:
    layer = dict(layer)
    if isinstance(layer.get("mitre"), list):
        layer["mitre"] = {"techniques": layer["mitre"], "tactic": layer.get("tactic", "")}
    if isinstance(layer.get("detection"), list):
        layer["detection"] = {"expected_events": layer["detection"]}
    for key in ("mitre", "detection", "simulation"):
        if not isinstance(layer.get(key), dict):
            layer[key] = {}
    return layer


def load_manifest_index(path) -> dict:
    """Return {layer name: normalized entry}, or {} when there is no manifest."""
    path = Path(path)
    if not path.exists():
        return {}
    manifest = json.loads(path.read_text(encoding="utf-8"))
    return {layer["name"]: normalize_layer(layer) for layer in manifest.get("layers", [])}
