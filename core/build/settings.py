from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path


class BuildSettingsError(ValueError):
    pass


@dataclass(frozen=True)
class BuildSettings:
    platform: str
    development_use_proxy: bool


def effective_use_proxy(*, development_use_proxy: bool, is_frozen: bool) -> bool:
    """Release executables always require Proxy; source runs use the dev flag."""
    return True if is_frozen else development_use_proxy


def read_main_settings(
    main_file: Path,
    *,
    supported_platforms: set[str] | frozenset[str],
) -> BuildSettings:
    """Read literal settings from main.py without importing or executing it."""
    path = Path(main_file)
    tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    values: dict[str, object] = {}
    for node in tree.body:
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        for target in targets:
            if isinstance(target, ast.Name) and target.id in {"PLATFORM", "USE_PROXY"}:
                try:
                    values[target.id] = ast.literal_eval(node.value)
                except (TypeError, ValueError) as error:
                    raise BuildSettingsError(
                        f"{target.id} 必須是 main.py 頂層 literal"
                    ) from error
    platform = values.get("PLATFORM")
    use_proxy = values.get("USE_PROXY")
    if not isinstance(platform, str) or platform not in supported_platforms:
        raise BuildSettingsError("PLATFORM 缺少或不在支援清單")
    if not isinstance(use_proxy, bool):
        raise BuildSettingsError("USE_PROXY 必須是 bool literal")
    return BuildSettings(platform=platform, development_use_proxy=use_proxy)

