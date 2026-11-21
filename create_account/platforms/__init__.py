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
    normalized = platform.strip().lower()
    try:
        module_name = _MODULES[normalized]
    except KeyError as error:
        raise ValueError(f"不支援的建立帳號平台：{platform}") from error
    module = import_module(f"create_account.platforms.{module_name}")
    return module.create_platform(normalized)


__all__ = ["SUPPORTED_PLATFORMS", "load_platform"]
