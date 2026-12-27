"""Observe what a simulation layer does while it runs.

Python reports process, shell, network and file operations as audit events. The
observer records them, so four contract fields can rest on what happened and not
on what a layer says about itself.

Limits: native code called through ctypes or an extension module can act without
an audit event, and nothing here blocks an action. This is observation, not
isolation. The other contract fields cannot be observed this way at all.
"""
from contextlib import contextmanager
from dataclasses import dataclass, field
import os
from pathlib import Path
import sys

from core.config import artifact_log_path, get_log_dir

OBSERVED_FIELDS = ("network_connection", "real_file_written", "shell_invoked", "subprocess_spawned")
UNOBSERVED_FIELDS = ("executable", "payload_present", "portable_adversarial_procedure", "simulation_only")

_NETWORK = {"socket.bind", "socket.connect", "socket.getaddrinfo", "socket.gethostbyaddr",
            "socket.gethostbyname", "socket.getnameinfo", "socket.sendmsg", "socket.sendto"}
_PROCESS = {"os.exec", "os.fork", "os.forkpty", "os.posix_spawn", "os.spawn", "os.startfile",
            "pty.spawn", "subprocess.Popen"}
_FILE = {"os.chmod", "os.chown", "os.link", "os.mkdir", "os.remove", "os.rename", "os.rmdir",
         "os.symlink", "os.truncate", "os.utime", "shutil.copyfile", "shutil.move", "shutil.rmtree"}
_SHELLS = {"sh", "bash", "dash", "zsh", "ksh", "fish", "cmd", "cmd.exe", "powershell", "powershell.exe", "pwsh"}
_MAX_EVENTS = 20


@dataclass
class Observation:
    network_connection: bool = False
    real_file_written: bool = False
    shell_invoked: bool = False
    subprocess_spawned: bool = False
    events: list = field(default_factory=list)

    @property
    def violations(self) -> list:
        return [name for name in OBSERVED_FIELDS if getattr(self, name)]

    def fields(self) -> dict:
        return {name: getattr(self, name) for name in OBSERVED_FIELDS}

    def _mark(self, event, detail, *names):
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
    elif event == "os.system":
        observation._mark(event, args[0], "subprocess_spawned", "shell_invoked")
    elif event in _PROCESS:
        command = next((a for a in args if isinstance(a, (list, tuple)) and a), [args[0]] if args else [])
        program = os.path.basename(os.fsdecode(command[0])).lower() if command and \
            isinstance(command[0], (str, bytes, os.PathLike)) else ""
        names = ["subprocess_spawned"] + (["shell_invoked"] if program in _SHELLS else [])
        observation._mark(event, command, *names)


def _hook(event, args):
    for observation, roots in list(_active):
        try:
            _classify(event, args, observation, roots)
        except Exception as exc:  # An event that cannot be read is not evidence of safety.
            observation._mark(event, f"could not be classified: {exc!r}", *OBSERVED_FIELDS)


@contextmanager
def observe():
    """Yield an Observation that records everything the block does."""
    global _installed
    if not _installed:
        sys.addaudithook(_hook)  # Audit hooks cannot be removed; this one idles when unused.
        _installed = True
    observation = Observation()
    entry = (observation, (Path(os.path.abspath(get_log_dir())), Path(os.path.abspath(artifact_log_path()))))
    _active.append(entry)
    try:
        yield observation
    finally:
        _active.remove(entry)
