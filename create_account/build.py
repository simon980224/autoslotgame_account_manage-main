#!/usr/bin/env python3
"""創帳專案唯一打包入口。

修改 main.py 的 PLATFORM 指定平台，再執行：python build.py
PyInstaller 不能跨平台產生 Windows EXE，正式打包請在 Windows 10/11 執行。
"""

from __future__ import annotations

import argparse
import atexit
import sys
import tempfile
from pathlib import Path
from typing import Optional

if __name__ == "__main__":
    sys.dont_write_bytecode = True

    def _pause_before_closing() -> None:
        if (
            sys.platform.startswith("win")
            and sys.stdin is not None
            and sys.stdin.isatty()
            and "--no-pause" not in sys.argv
        ):
            try:
                input("\n按 Enter 關閉打包視窗...")
            except (EOFError, KeyboardInterrupt):
                pass

    atexit.register(_pause_before_closing)

# Keep package imports stable when this file is run directly from create_account/.
if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.build import BuildSettingsError, read_main_settings
from core.build.packaging import (
    COMMON_HIDDEN_IMPORTS,
    BuildTarget,
    build_pyinstaller_command,
    clean_build_outputs,
    ensure_build_dependencies,
    finalize_build_outputs,
    run_pyinstaller_build,
    validate_build_inputs,
)
from create_account.platforms import SUPPORTED_PLATFORMS


PROJECT_ROOT = Path(__file__).resolve().parent
REPOSITORY_ROOT = PROJECT_ROOT.parent
DIST_DIR = PROJECT_ROOT / "dist"
BUILD_DIR = Path(tempfile.gettempdir()) / "autpslotgame_account_manage_build" / "create_account"
CACHE_DIR = PROJECT_ROOT / "__pycache__"
USER_INFO_FILE = PROJECT_ROOT / "用戶資訊.txt"
ICON_FILE = PROJECT_ROOT / "app.ico"

# v3 使用單一入口；平台由 main.py 的 PLATFORM literal 決定。
BUILD_FILE = "main.py"


Target = BuildTarget


TARGETS = (
    Target("fin", "main.py", "FIN創角"),
    Target("plus", "main.py", "普拉斯創角"),
    Target("jfw", "main.py", "JFW創角"),
    Target("jz", "main.py", "JZ創角"),
    Target("wlj", "main.py", "WLJ創角"),
)

HIDDEN_IMPORTS = COMMON_HIDDEN_IMPORTS + (
    "create_account",
    "create_account.actions",
    "create_account.input_schema",
    "create_account.platforms",
    "create_account.platforms.common",
    "create_account.platforms.jfw",
    "create_account.platforms.jz",
    "create_account.platforms.wlj",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="依 main.py PLATFORM 打包 v3 創帳程式")
    parser.add_argument("--skip-install", action="store_true", help="不自動安裝缺少的套件")
    parser.add_argument("--dry-run", action="store_true", help="只檢查並顯示指令，不執行打包")
    parser.add_argument("--no-pause", action="store_true", help="結束時不等待按鍵（供命令列自動化使用）")
    return parser.parse_args()


def selected_target() -> Optional[Target]:
    if BUILD_FILE != "main.py":
        print(f"✗ v3 創帳打包入口必須是 main.py，目前為: {BUILD_FILE}")
        return None
    try:
        settings = read_main_settings(
            PROJECT_ROOT / BUILD_FILE,
            supported_platforms=SUPPORTED_PLATFORMS,
        )
    except (OSError, SyntaxError, BuildSettingsError) as error:
        print(f"✗ 無法讀取 main.py 的 PLATFORM/USE_PROXY 設定: {error}")
        return None
    for target in TARGETS:
        if target.key == settings.platform:
            return target
    print(f"✗ PLATFORM 設定錯誤: {settings.platform}")
    return None


def validate_file(target: Target) -> bool:
    return validate_build_inputs(
        project_root=PROJECT_ROOT,
        target=target,
        user_info_file=USER_INFO_FILE,
    )


def ensure_dependencies(skip_install: bool) -> bool:
    return ensure_build_dependencies(
        project_root=PROJECT_ROOT,
        skip_install=skip_install,
    )


def clean_outputs() -> None:
    clean_build_outputs(BUILD_DIR, CACHE_DIR)


def clean_temporary_outputs() -> None:
    clean_build_outputs(BUILD_DIR, CACHE_DIR)


def build_command(target: Target) -> list[str]:
    return build_pyinstaller_command(
        target=target,
        repository_root=REPOSITORY_ROOT,
        project_root=PROJECT_ROOT,
        dist_dir=BUILD_DIR / "dist",
        build_dir=BUILD_DIR,
        icon_file=ICON_FILE,
        hidden_imports=HIDDEN_IMPORTS,
    )


def run_build(target: Target, dry_run: bool) -> bool:
    command = build_command(target)
    return run_pyinstaller_build(
        target=target,
        command=command,
        project_root=PROJECT_ROOT,
        build_dir=BUILD_DIR,
        dry_run=dry_run,
    )


def finalize_outputs(target: Target, dry_run: bool) -> bool:
    return finalize_build_outputs(
        target=target,
        dist_dir=DIST_DIR,
        build_dir=BUILD_DIR,
        user_info_file=USER_INFO_FILE,
        dry_run=dry_run,
    )


def main() -> int:
    args = parse_args()
    target = selected_target()
    if target is None or not validate_file(target):
        return 1
    if not args.dry_run and not sys.platform.startswith("win"):
        print("✗ 正式打包請在 Windows 10/11 上執行；本機可用 --dry-run 檢查。")
        return 1
    if not args.dry_run and not ensure_dependencies(args.skip_install):
        return 1
    if not args.dry_run:
        clean_outputs()
    if not run_build(target, args.dry_run):
        if not args.dry_run:
            clean_outputs()
        print(f"\n打包失敗: {target.app_name}")
        print("原有 dist/ 保留；請查看上方錯誤與完整打包紀錄。")
        return 1
    if not finalize_outputs(target, args.dry_run):
        clean_outputs()
        print("打包未完成；原有 dist/ 保留，已清除暫存產物。")
        return 1
    if not args.dry_run:
        clean_temporary_outputs()
    print("\n✓ 打包完成" if not args.dry_run else "\n✓ dry-run 檢查完成")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
