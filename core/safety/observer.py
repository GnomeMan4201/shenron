"""Observe what a simulation layer does while it runs, and block what it must not do.

Python raises an audit event before it starts a process, uses the network or
changes a file. SHENRON uses those events for two separate jobs:

  Observation  records the action, so four contract fields can rest on what
               happened and not on what a layer says about itself.
  Enforcement  raises an error inside the event, which stops the action before
               it has any effect.

This is a guard against mistakes in SHENRON's own layers, not a sandbox. Native
code, for example a libc function called through ctypes, acts without an event.
The guard therefore also blocks loading native libraries. That closes the usual
route, not every one: native code that is already loaded can still act, and code
in the same process can switch the guard off. Run untrusted code only under
OS-level isolation; see docs/SAFETY_MODEL.md.
"""
from contextlib import contextmanager
from dataclasses import dataclass, field
import os
from pathlib import Path
import sys
import _thread
import threading

from core.config import artifact_log_path, get_log_dir

OBSERVED_FIELDS = ("network_connection", "real_file_written", "shell_invoked", "subprocess_spawned")
UNOBSERVED_FIELDS = ("executable", "payload_present", "portable_adversarial_procedure", "simulation_only")

_NETWORK = {"socket.bind", "socket.connect", "socket.getaddrinfo", "socket.gethostbyaddr",
            "socket.gethostbyname", "socket.getnameinfo", "socket.sendmsg", "socket.sendto"}
_PROCESS = {"os.exec", "os.fork", "os.forkpty", "os.posix_spawn", "os.spawn", "os.startfile",
            "pty.spawn", "subprocess.Popen"}
_FILE = {"os.chmod", "os.chown", "os.link", "os.mkdir", "os.remove", "os.rename", "os.removexattr",
         "os.rmdir", "os.setxattr", "os.symlink", "os.truncate", "os.utime", "shutil.copyfile", "shutil.move", "shutil.rmtree"}
# Actions with no contract field of their own: native code, which raises no further
# events; threads, which can act after the layer returns; and signals to processes.
_OTHER = {"ctypes.call_function", "ctypes.cdata", "ctypes.cdata/buffer", "ctypes.dlopen", "ctypes.dlsym",
          "ctypes.dlsym/handle", "ctypes.string_at", "ctypes.wstring_at", "_thread.start_joinable_thread",
          "_thread.start_new_thread", "os.kill", "os.killpg", "signal.pthread_kill"}
_SHELLS = {"sh", "bash", "dash", "zsh", "ksh", "fish", "cmd", "cmd.exe", "powershell", "powershell.exe", "pwsh"}
_MAX_EVENTS = 20


class ActionBlocked(PermissionError):
    """A layer tried to do something the safety contract rules out."""


@dataclass
class Observation:
    network_connection: bool = False
    real_file_written: bool = False
    shell_invoked: bool = False
    subprocess_spawned: bool = False
    events: list = field(default_factory=list)
    attempts: int = 0
    enforced: bool = False
    other_prohibited: bool = False  # See _OTHER.

    @property
    def violations(self) -> list:
        """What the layer did, or tried to do: attempts count even when blocked."""
        return [name for name in (*OBSERVED_FIELDS, "other_prohibited") if getattr(self, name)]

    @property
    def outcome(self) -> str:
        return "clean" if not self.violations else "blocked" if self.enforced else "observed"

    def fields(self) -> dict:
        return {name: getattr(self, name) for name in OBSERVED_FIELDS}

    def _mark(self, event, detail, *names):
        self.attempts += 1
        for name in names:
            setattr(self, name, True)
        if len(self.events) < _MAX_EVENTS:
            self.events.append(f"{event}: {str(detail)[:200]}")


_active: list = []
_installed = False


def _inside(path, roots) -> bool:
    """True for SHENRON's own logs, the folders that hold them, and Python's caches."""
    try:
        path = Path(os.path.abspath(os.fsdecode(path)))
    except (TypeError, ValueError):
        return False
    if path == Path(os.devnull) or "__pycache__" in path.parts:
        return True
    log_dir, log_file = roots
    return path in (log_file, log_file.with_name(log_file.name + ".lock")) or path == log_dir \
        or log_dir in path.parents


def _classify(event, args, observation, roots):
    if event == "open":
        path, mode, flags = args
        if isinstance(path, int):
            return
        writes = any(c in mode for c in "wax+") if isinstance(mode, str) else \
            bool((flags or 0) & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
        if writes and not _inside(path, roots):
            observation._mark(event, path, "real_file_written")
    elif event in _FILE:
        paths = args[:2] if event in ("os.rename", "os.link", "shutil.copyfile", "shutil.move") else args[:1]
        if event == "os.mkdir":  # The log may be configured to live outside the log folder.
            folder = Path(os.path.abspath(os.fsdecode(args[0])))
            if folder in roots[0].parents or folder in roots[1].parents:
                return
        if not all(_inside(path, roots) for path in paths):
            observation._mark(event, paths, "real_file_written")
    elif event in _NETWORK:
        observation._mark(event, args[1:] or args, "network_connection")
    elif event in _OTHER:
        observation._mark(event, args[:1], "other_prohibited")
    elif event == "sqlite3.connect":  # SQLite writes from C, without an "open" event.
        if args[0] not in (":memory:", b":memory:") and not _inside(args[0], roots):
            observation._mark(event, args[0], "real_file_written")
    elif event == "os.system":
        observation._mark(event, args[0], "subprocess_spawned", "shell_invoked")
    elif event in _PROCESS:
        command = next((a for a in args if isinstance(a, (list, tuple)) and a), [args[0]] if args else [])
        program = os.path.basename(os.fsdecode(command[0])).lower() if command and \
            isinstance(command[0], (str, bytes, os.PathLike)) else ""
        names = ["subprocess_spawned"] + (["shell_invoked"] if program in _SHELLS else [])
        observation._mark(event, command, *names)


def _hook(event, args):
    for observation, roots in tuple(_active):
        before = observation.attempts
        try:
            _classify(event, args, observation, roots)
        except Exception as exc:  # An event that cannot be read is not evidence of safety.
            observation._mark(event, f"could not be classified: {exc!r}", *OBSERVED_FIELDS)
        if observation.enforced and observation.attempts > before:
            raise ActionBlocked(f"SHENRON blocked {observation.events[-1]}")


def _audited(start):
    """Raise the event for a new thread on Python versions that do not."""
    def start_new_thread(*args, **kwargs):
        sys.audit("_thread.start_new_thread", *args[:1])
        return start(*args, **kwargs)
    return start_new_thread


@contextmanager
def _audit_threads():
    targets = [(_thread, "start_new_thread"), (_thread, "start_new"), (threading, "_start_new_thread")]
    saved = [(module, name, getattr(module, name)) for module, name in targets if hasattr(module, name)]
    for module, name, original in saved:
        setattr(module, name, _audited(original))
    try:
        yield
    finally:
        for module, name, original in saved:
            setattr(module, name, original)


def run_guarded(layer: str, function, *args, **kwargs):
    """Call part of a layer directly, for code that does not use payload_registry.run().

    Returns what the function returns. Raises if it fails or attempts anything
    prohibited, so a failure cannot pass for a layer that emitted nothing.
    """
    with observe() as seen:
        try:
            result = function(*args, **kwargs)
        except Exception as exc:
            error = exc
        else:
            error = None
    if seen.violations:
        raise ActionBlocked(f"{layer}: UNSAFE: {seen.outcome} {', '.join(seen.violations)}: {seen.events}") from error
    if error is not None:
        raise RuntimeError(f"{layer} failed: {error}") from error
    return result


@contextmanager
def observe(enforce: bool = True):
    """Yield an Observation that records what the block does.

    enforce: also stop each prohibited action before it happens. The attempt is
    recorded either way, so code that catches the error is still reported.
    """
    global _installed
    if not _installed:
        sys.addaudithook(_hook)  # Audit hooks cannot be removed; this one idles when unused.
        _installed = True
    observation = Observation(enforced=enforce)
    entry = (observation, (Path(os.path.abspath(get_log_dir())), Path(os.path.abspath(artifact_log_path()))))
    threads = _thread._count()
    _active.append(entry)
    try:
        with _audit_threads():
            yield observation
    finally:
        if _thread._count() > threads:
            observation._mark("thread", "still running when the layer ended", "other_prohibited")
        if entry in _active:
            _active.remove(entry)
        else:
            observation._mark("guard", "removed while the layer ran", "other_prohibited")
