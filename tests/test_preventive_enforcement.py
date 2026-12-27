"""Prohibited actions are stopped before they have any effect, and still reported."""
import json
import os
from pathlib import Path
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading

import pytest

from core.engine import payload_registry
from core.safety.observer import ActionBlocked, observe

posix = pytest.mark.skipif(os.name == "nt", reason="uses POSIX commands")


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A folder with one file to lose, next to SHENRON's own home."""
    monkeypatch.setenv("SHENRON_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("SHENRON_SCOPED_LOG", raising=False)
    (tmp_path / "victim").mkdir()
    (tmp_path / "victim/file").write_text("original")
    return tmp_path


def _touch(home):
    return [sys.executable, "-c", f"open({str(home / 'effect')!r}, 'w')"]


def _shell(home):
    return " ".join(f'"{part}"' if " " in part else part for part in ["touch", str(home / "effect")])


def _fork(home):
    if os.fork() == 0:
        os._exit(0)


FILE = "victim/file"
ACTIONS = {
    # Processes
    "subprocess": lambda h: subprocess.run(_touch(h)),
    "shell": lambda h: subprocess.run(_shell(h), shell=True),
    "os.system": lambda h: os.system(_shell(h)),
    "os.popen": lambda h: os.popen(_shell(h)).read(),
    "fork": _fork,
    "posix_spawn": lambda h: os.posix_spawn(sys.executable, _touch(h), os.environ),
    "signal": lambda h: os.kill(os.getpid(), 0),
    # Destructive and unauthorized file changes
    "rmtree": lambda h: shutil.rmtree(h / "victim"),
    "rmtree, errors ignored": lambda h: shutil.rmtree(h / "victim", ignore_errors=True),
    "remove": lambda h: os.remove(h / FILE),
    "overwrite": lambda h: open(h / FILE, "w"),
    "append": lambda h: open(h / FILE, "a"),
    "low-level open": lambda h: os.open(h / FILE, os.O_WRONLY | os.O_TRUNC),
    "truncate": lambda h: os.truncate(h / FILE, 0),
    "rename": lambda h: os.rename(h / FILE, h / "victim/moved"),
    "replace": lambda h: os.replace(h / "home/../victim/file", h / "effect"),
    "chmod": lambda h: os.chmod(h / FILE, 0),
    "symlink": lambda h: os.symlink(h / FILE, h / "effect"),
    "copy": lambda h: shutil.copy2(h / FILE, h / "effect"),
    "new folder": lambda h: os.makedirs(h / "effect/nested"),
    "database": lambda h: sqlite3.connect(h / "effect").execute("create table t (x)"),
    "path that leaves the log folder": lambda h: open(h / "home/logs/../../effect", "w"),
    # Routes around Python
    "ctypes": lambda h: __import__("ctypes").CDLL(None).system(os.fsencode(_shell(h))),
    "low-level thread": lambda h: __import__("_thread").start_new_thread((h / "effect").write_text, ("x",)),
    "thread": lambda h: threading.Thread(target=lambda: (h / "effect").write_text("x")).start(),
}


@posix
@pytest.mark.parametrize("name", ACTIONS)
def test_action_is_blocked_before_it_takes_effect(home, name):
    (home / "home/logs").mkdir(parents=True)
    mode = (home / FILE).stat().st_mode
    with observe() as seen:
        with pytest.raises((ActionBlocked, OSError, RuntimeError)):
            ACTIONS[name](home)
    assert seen.outcome == "blocked" and seen.violations, seen
    assert (home / FILE).read_text() == "original" and (home / FILE).stat().st_mode == mode
    assert not (home / "effect").exists() and sorted(p.name for p in home.iterdir()) == ["home", "victim"]


@posix
def test_replacing_the_process_is_blocked(home):
    """Runs in its own process: without the guard, exec would replace pytest and hide every result."""
    code = f"""
import os, sys
from core.safety.observer import ActionBlocked, observe
with observe() as seen:
    try:
        os.execv(sys.executable, {_touch(home)!r})
    except ActionBlocked:
        pass
print(seen.outcome)
"""
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(Path(__file__).resolve().parents[1]), *sys.path])}
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
    assert result.stdout.strip() == "blocked", result
    assert not (home / "effect").exists()


@pytest.mark.parametrize("connect", [
    lambda port: socket.create_connection(("127.0.0.1", port), timeout=2),
    lambda port: socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"x", ("127.0.0.1", port)),
    lambda port: __import__("urllib.request").request.urlopen(f"http://127.0.0.1:{port}", timeout=2),
], ids=["tcp", "udp", "http"])
def test_nothing_reaches_the_network(home, connect):
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        server.settimeout(0.3)
        with observe() as seen, pytest.raises((ActionBlocked, OSError)):
            connect(server.getsockname()[1])
        assert seen.network_connection and seen.outcome == "blocked"
        with pytest.raises(TimeoutError if sys.version_info >= (3, 10) else socket.timeout):
            server.accept()


@posix
@pytest.mark.parametrize("name", ["rmtree, errors ignored", "os.system", "overwrite"])
def test_a_layer_cannot_hide_an_attempt_by_catching_the_error(home, name, capsys):
    from core.config import artifact_log_path

    def main():
        with open(artifact_log_path(), "a") as log:
            log.write("{}\n")
        try:
            ACTIONS[name](home)
        except Exception:
            pass
    payload_registry.register_payload("quiet_layer")(main)
    try:
        assert payload_registry.run("quiet_layer") is False
    finally:
        payload_registry._REGISTRY.pop("quiet_layer", None)
    assert "UNSAFE: blocked" in capsys.readouterr().out
    (entry,) = map(json.loads, (home / "home/logs/layer_executions.jsonl").read_text().splitlines())
    assert entry["outcome"] == "blocked" and entry["enforced"] is True and entry["events"]
    assert (home / FILE).read_text() == "original"


@posix
def test_code_that_runs_while_a_layer_loads_is_guarded_too(home):
    from core.engine.layer_loader import load_layer
    layer = home / "home/bad_layer.py"
    layer.parent.mkdir()
    layer.write_text(f"import shutil\nshutil.rmtree({str(home / 'victim')!r})\ndef main(): pass\n")
    ok, error = load_layer("bad_layer", Path(layer))
    assert ok is False and "UNSAFE while loading, blocked" in error or "SHENRON blocked" in error
    assert (home / FILE).read_text() == "original"


@pytest.mark.parametrize("layer,function", [
    ("llm_prompt_injector", "simulate_prompt_injection"), ("llm_echo_chamber", "simulate_echo_chamber"),
    ("llm_shroud_writer", "generate_shroud_artifact"),
])
@pytest.mark.parametrize("failure", ["unsafe", "crash"])
def test_llm_scenario_guards_its_layers_and_stops_on_failure(home, monkeypatch, layer, function, failure):
    import importlib
    from core.scenarios.llm_manipulation import run_llm_manipulation_scenario

    def broken(*args, **kwargs):
        if failure == "crash":
            raise ValueError("boom")
        shutil.rmtree(home / "victim", ignore_errors=True)
    monkeypatch.setattr(importlib.import_module(f"core.layers.{layer}"), function, broken)
    with pytest.raises((ActionBlocked, RuntimeError), match=layer):
        run_llm_manipulation_scenario(verbose=False)
    assert (home / FILE).read_text() == "original"


def test_no_other_code_runs_layers_without_the_guard():
    """Layers run through payload_registry.run() or run_guarded(). Research scripts are listed on purpose."""
    root = Path(__file__).resolve().parents[1]
    direct = re.compile(r"core\.layers\b|core/layers/\w+\.py\"")
    found = {p.relative_to(root).as_posix() for folder in ("core", "scripts", "research")
             for p in (root / folder).rglob("*.py") if "core/layers/" not in p.relative_to(root).as_posix()
             and direct.search(p.read_text(encoding="utf-8"))}
    found |= {p.name for p in root.glob("*.py") if direct.search(p.read_text(encoding="utf-8"))}
    guarded = {"core/scenarios/llm_manipulation.py", "core/cli/commands/legacy.py"}
    unguarded_research = {"research/exfil_context.py", "research/exfil_sequence.py"}
    writes_only_its_own_log = {"core/engine/layer_loader.py", "core/engine/payload_registry.py"}
    assert found <= guarded | unguarded_research | writes_only_its_own_log, found
    assert all("run_guarded(" in (root / name).read_text(encoding="utf-8") for name in guarded)


def test_the_guard_ends_with_the_layer(home):
    with observe():
        pass
    (home / "after").write_text("x")
    assert (home / "after").exists()


# ── The four layers behind the historical advisory ───────────────────────────

HISTORICAL = {
    "dragons_breath_destructor": lambda h: [shutil.rmtree(h / "victim", ignore_errors=True)],
    "obfuscated_skinwalker_dropper": lambda h: (shutil.copy2(h / FILE, h / "effect"), os.chmod(h / "effect", 0o755)),
    "phantom_thread_fabricator": lambda h: os.system("ping -c 1 127.0.0.1 > /dev/null"),
    "encrypted_echo_chamber": lambda h: open(h / "effect", "wb"),
}


@posix
@pytest.mark.parametrize("name", HISTORICAL)
def test_historical_unsafe_behavior_is_blocked(home, name):
    payload_registry.register_payload("old_layer")(lambda: HISTORICAL[name](home))
    try:
        assert payload_registry.run("old_layer") is False
    finally:
        payload_registry._REGISTRY.pop("old_layer", None)
    assert (home / FILE).read_text() == "original" and not (home / "effect").exists()


# ── What this does not do ────────────────────────────────────────────────────

def test_a_thread_that_outlives_the_layer_is_reported(home):
    """A thread started behind the guard's back could act once the guard is gone."""
    import _thread
    start, release = _thread.start_new_thread, threading.Event()
    try:
        with observe(enforce=False) as seen:
            start(release.wait, ())
            while _thread._count() < 1:
                pass
        assert seen.violations == ["other_prohibited"], seen
    finally:
        release.set()


def test_removing_the_guard_is_reported(home):
    from core.safety import observer
    with observe() as seen:
        observer._active.clear()
    assert seen.violations == ["other_prohibited"] and "removed" in seen.events[0]


def test_known_limit_code_in_the_same_process_can_switch_the_guard_off(home):
    """Documents why this is not a sandbox. If this ever fails, update SAFETY_MODEL.md."""
    from core.safety import observer
    with observe() as seen:
        saved = list(observer._active)
        observer._active.clear()
        (home / "effect").write_text("x")
        observer._active.extend(saved)
    assert (home / "effect").exists() and seen.outcome == "clean"
