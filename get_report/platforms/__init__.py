from __future__ import annotations

from importlib import import_module
from typing import Any


SUPPORTED_PLATFORMS = frozenset({"fin", "plus", "jfw", "jz", "wlj"})
_MODULES = {
    "fin": "common",
    "plus": "common",
    "jfw": "jfw",
    "jz": "jz",
    "wlj": "wlj",
}


def load_platform(platform: str) -> Any:
    """Load only the selected platform; importing the registry has no I/O."""
    normalized = platform.strip().lower()
    try:
        module_name = _MODULES[normalized]
    except KeyError as error:
        raise ValueError(f"不支援的報表平台：{platform}") from error
    module = import_module(f"get_report.platforms.{module_name}")
    return module.create_platform(normalized)


__all__ = ["SUPPORTED_PLATFORMS", "load_platform"]

