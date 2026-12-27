"""Read shenron.config.yml. Without one, the copy shipped with SHENRON applies; a broken one is an error."""
from pathlib import Path

import yaml

from core.ingest.jsonl import ArtifactInputError
from core.resources import resource_path


class ConfigError(ArtifactInputError):
    """The configuration file exists but cannot be used."""


def load_brittleness_settings(path="shenron.config.yml") -> dict:
    """Return the "brittleness" section, or {} if the file does not exist or omits it."""
    path = Path(resource_path(str(path)))
    if not path.exists():
        return {}
    try:
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise ConfigError(f"Cannot read {path}: {exc}") from exc
    config = {} if config is None else config
    section = config.get("brittleness") if isinstance(config, dict) else config
    section = {} if section is None and isinstance(config, dict) else section
    if not isinstance(section, dict):
        raise ConfigError(f"Cannot use {path}: 'brittleness' must be a mapping")
    return section
