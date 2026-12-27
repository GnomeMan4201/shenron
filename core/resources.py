"""Locate bundled SHENRON data from a checkout or an installed copy."""
from pathlib import Path

INSTALL_ROOT = Path(__file__).resolve().parents[1]


def resource_path(relative: str) -> str:
    """Resolve bundled data named by a repository-relative path.

    A copy under the current directory wins, which keeps checkout behaviour and
    lets a project override bundled rules or config. Otherwise the copy shipped
    with SHENRON is used. If neither exists the input is returned unchanged, so
    callers keep reporting the path they were given.
    """
    if Path(relative).exists():
        return relative
    bundled = INSTALL_ROOT / relative
    return str(bundled) if bundled.exists() else relative


def script_path(relative: str) -> str:
    """Return SHENRON's own copy of a script; never one from the current directory."""
    return str(INSTALL_ROOT / relative)
