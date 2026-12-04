"""Small, closed configuration schema: no endpoints, commands or credentials."""
from dataclasses import dataclass
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10; installed only in the independent env.
    import tomli as tomllib

from .errors import ConfigError


@dataclass(frozen=True)
class AdapterConfig:
    transport: str = "stdio"
    read_only: bool = True
    log_level: str = "INFO"
    bridge_enabled: bool = False

    def __post_init__(self):
        if (self.transport != "stdio" or self.read_only is not True
                or type(self.log_level) is not str
                or self.log_level not in ("DEBUG", "INFO", "WARNING", "ERROR")
                or type(self.bridge_enabled) is not bool):
            raise ConfigError()


def parse_config(value: object) -> AdapterConfig:
    if type(value) is not dict or set(value) - {"adapter", "bridge"}:
        raise ConfigError()
    adapter = value.get("adapter", {})
    if type(adapter) is not dict or set(adapter) - {"transport", "read_only", "log_level"}:
        raise ConfigError()
    bridge = value.get("bridge", {})
    if type(bridge) is not dict or set(bridge) - {"enabled"}:
        raise ConfigError()
    return AdapterConfig(**adapter, bridge_enabled=bridge.get("enabled", False))


def load_config(path: Path | None = None) -> AdapterConfig:
    if path is None:
        return AdapterConfig()
    try:
        with path.open("rb") as stream:
            return parse_config(tomllib.load(stream))
    except (OSError, ValueError, TypeError):
        raise ConfigError() from None
