#!/usr/bin/env python3
from typing import Callable, Dict, Optional
_REGISTRY: Dict[str, Callable] = {}

def register_payload(name: str, **kwargs):
    def decorator(fn: Callable) -> Callable:
        _REGISTRY[name] = fn
        return fn
    return decorator

def get(name): return _REGISTRY.get(name)
def list_registered(): return sorted(_REGISTRY.keys())
def get_layer_names() -> list: return sorted(_REGISTRY.keys())
def get_registered_layers() -> dict: return dict(_REGISTRY)
def _log_execution(name, status, notes="", artifacts=()):
    try:
        import importlib.util, os
        spec = importlib.util.spec_from_file_location(
            "mutation_history",
            os.path.join(os.path.dirname(__file__), "../layers/mutation_history.py")
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        if status == "executed":
            try:
                from core.validation.stealth_scorer import score_layer
                score = str(score_layer(name, list(artifacts)))
            except Exception:
                score = "0"
        else:
            score = "0"
        mod.log_mutation(name, status, score, notes)
    except Exception:
        pass

# What the most recent run() observed; see core/safety/observer.py.
last_observation = None


def _record_observation(name, start, observation, error):
    """Append what a layer did to layer_executions.jsonl, tied to the records it wrote."""
    import json
    from datetime import datetime, timezone
    from core.reports.run_evidence import evidence_range
    from core.safety.observer import UNOBSERVED_FIELDS
    entry = {"record_type": "layer_execution", "layer": name,
             "timestamp": datetime.now(timezone.utc).isoformat(),
             "completed": error is None, "error": error,
             "artifact_evidence": evidence_range(start),
             # "attempted" includes blocked actions; "outcome" says whether they took effect.
             "attempted": observation.fields(), "outcome": observation.outcome,
             "enforced": observation.enforced, "other_prohibited": observation.other_prohibited,
             "events": observation.events,
             "not_observable": list(UNOBSERVED_FIELDS)}
    path = start[0].with_name("layer_executions.jsonl")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def run(name, **kwargs):
    fn = get(name)
    if fn is None: return None
    from core.reports.run_evidence import artifacts_since, exclusive_run, log_position
    from core.safety.observer import observe
    global last_observation
    with exclusive_run():
        start = log_position()
        error = None
        with observe() as last_observation:
            try:
                fn(**kwargs)
            except Exception as e:
                error = str(e)
        observation = last_observation
        if observation.violations:
            # The layer did something the contract rules out, whatever its records say.
            error = f"UNSAFE: {observation.outcome} {', '.join(observation.violations)}: {observation.events}"
        _record_observation(name, start, observation, error)
        if error is not None:
            _log_execution(name, "exec_failed", error)
            print(f"[!] {name}: {error}")
            return False
        _log_execution(name, "executed", artifacts=artifacts_since(start))
        return True
def clear(): _REGISTRY.clear()
