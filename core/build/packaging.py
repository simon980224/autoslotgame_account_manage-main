from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class BuildTarget:
    key: str
    entry: str
    app_name: str


# Keep one dependency definition for all three Windows builders.  Import names
# are intentionally separate from distribution names because several differ.
REQUIRED_PACKAGES = (
    ("PyInstaller", "pyinstaller==6.3.0"),
    ("selenium", "selenium==4.16.0"),
    ("webdriver_manager", "webdriver-manager==4.0.1"),
    ("undetected_chromedriver", "undetected-chromedriver==3.5.5"),
    ("openpyxl", "openpyxl==3.1.2"),
    ("bs4", "beautifulsoup4==4.12.2"),
    ("lxml", "lxml==4.9.3"),
    ("pandas", "pandas==2.1.4"),
    ("colorama", "colorama==0.4.6"),
    ("cv2", "opencv-python==4.8.1.78"),
    ("ddddocr", "ddddocr==1.4.11"),
    ("onnxruntime", "onnxruntime==1.16.3"),
    ("PIL", "Pillow==10.1.0"),
    ("numpy", "numpy==1.26.2"),
    ("requests", "requests==2.31.0"),
)

# `--collect-all` also imports each package's test and tooling modules.  In
# particular, pandas.tests and onnxruntime.tools exceeded PyInstaller 6.3's
# analysis recursion limit on Windows.  Their normal PyInstaller hooks and the
# explicit imports below cover runtime modules; only non-Python OCR assets and
# native libraries need extra collection.
COLLECT_DATA = ("ddddocr",)
COLLECT_BINARIES = ("onnxruntime", "cv2")

COPY_METADATA = (
    "selenium",
    "webdriver-manager",
    "undetected-chromedriver",
    "openpyxl",
    "beautifulsoup4",
    "lxml",
    "pandas",
    "colorama",
    "opencv-python",
    "ddddocr",
    "onnxruntime",
    "Pillow",
    "numpy",
    "requests",
    "urllib3",
    "certifi",
)

# Platform modules are imported dynamically by each business registry.  Core
# entries are explicit as a packaging audit guard even though most are also
# reachable through static imports from main.py.
COMMON_HIDDEN_IMPORTS = (
    "core",
    "core.build",
    "core.build.settings",
    "core.input",
    "core.input.reader",
    "core.input.validator",
    "core.logger",
    "core.logger.safe_logger",
    "core.proxy",
    "core.proxy.models",
    "core.proxy.providers",
    "core.proxy.server",
    "core.uc",
    "core.uc.browser",
    "core.workers",
    "core.workers.runner",
    "selenium.webdriver.chrome.options",
    "selenium.webdriver.chrome.service",
    "selenium.webdriver.common.action_chains",
    "selenium.webdriver.common.by",
    "selenium.webdriver.common.keys",
    "selenium.webdriver.support.expected_conditions",
    "selenium.webdriver.support.ui",
    "selenium.common.exceptions",
    "undetected_chromedriver.options",
    "undetected_chromedriver.patcher",
    "openpyxl.styles",
    "bs4.builder._htmlparser",
    "bs4.builder._lxml",
    "lxml.etree",
    "lxml.html",
    "PIL.Image",
    "onnxruntime.capi",
    "onnxruntime.capi._pybind_state",
    "trio",
    "trio._core",
    "wsproto",
    "h11",
    "urllib3",
    "certifi",
    "charset_normalizer",
    "idna",
)


def validate_build_inputs(
    *,
    project_root: Path,
    target: BuildTarget,
    user_info_file: Path,
) -> bool:
    entry_file = project_root / target.entry
    if not entry_file.is_file():
        print(f"✗ 找不到主程式: {entry_file}")
        return False
    if not user_info_file.is_file():
        print(f"✗ 找不到用戶資訊.txt: {user_info_file}")
        return False
    return True


def ensure_build_dependencies(
    *,
    project_root: Path,
    skip_install: bool,
) -> bool:
    missing = []
    for import_name, package in REQUIRED_PACKAGES:
        distribution, separator, expected_version = package.partition("==")
        try:
            installed_version = version(distribution)
        except PackageNotFoundError:
            installed_version = None
        if (
            importlib.util.find_spec(import_name) is None
            or not separator
            or installed_version != expected_version
        ):
            missing.append((import_name, package))
    if not missing:
        print("✓ 所有打包套件已安裝")
        return True
    print("缺少套件或版本不符: " + ", ".join(package for _, package in missing))
    if skip_install:
        return False
    try:
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", *[package for _, package in missing]],
            cwd=str(project_root),
        )
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"✗ 套件安裝失敗: {error}")
        return False
    return True


def clean_build_outputs(*paths: Path) -> None:
    for path in paths:
        if path.exists():
            shutil.rmtree(path)
            print(f"✓ 已清除 {path}/")


def build_pyinstaller_command(
    *,
    target: BuildTarget,
    repository_root: Path,
    project_root: Path,
    dist_dir: Path,
    build_dir: Path,
    icon_file: Path,
    hidden_imports: Iterable[str],
) -> list[str]:
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        str((project_root / target.entry).resolve()),
        f"--name={target.app_name}",
        "--onefile",
        "--console",
        "--clean",
        "--noconfirm",
        "--noupx",
        f"--paths={repository_root.resolve()}",
        f"--distpath={dist_dir.resolve()}",
        f"--workpath={(build_dir / target.key).resolve()}",
        f"--specpath={(build_dir / 'spec').resolve()}",
    ]
    if icon_file.is_file():
        command.append(f"--icon={icon_file.resolve()}")
    command.extend(f"--collect-data={module}" for module in COLLECT_DATA)
    command.extend(f"--collect-binaries={module}" for module in COLLECT_BINARIES)
    command.extend(f"--copy-metadata={distribution}" for distribution in COPY_METADATA)
    command.extend(f"--hidden-import={module}" for module in hidden_imports)
    return command


def run_pyinstaller_build(
    *,
    target: BuildTarget,
    command: list[str],
    project_root: Path,
    build_dir: Path,
    dry_run: bool,
) -> bool:
    print(f"\n=== {target.app_name} ({target.entry}) ===")
    print(subprocess.list2cmdline(command))
    if dry_run:
        return True
    (build_dir / "spec").mkdir(parents=True, exist_ok=True)
    log_file = Path(tempfile.gettempdir()) / "autpslotgame_account_manage_build_logs" / f"{project_root.name}.txt"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    try:
        with log_file.open("w", encoding="utf-8") as log:
            process = subprocess.Popen(
                command,
                cwd=str(project_root),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="replace",
            )
            assert process.stdout is not None
            with process.stdout:
                for line in process.stdout:
                    print(line, end="", flush=True)
                    log.write(line)
            return_code = process.wait()
    except OSError as error:
        print(f"✗ {target.app_name} 打包失敗: {error}")
        print(f"完整紀錄: {log_file}")
        return False
    if return_code:
        print(f"✗ {target.app_name} 打包失敗，PyInstaller 結束碼: {return_code}")
        print(f"完整紀錄: {log_file}")
        return False
    print(f"✓ {target.app_name} 打包完成")
    print(f"完整打包紀錄: {log_file}")
    return True


def finalize_build_outputs(
    *,
    target: BuildTarget,
    dist_dir: Path,
    build_dir: Path,
    user_info_file: Path,
    dry_run: bool,
) -> bool:
    if dry_run:
        return True
    staged_dist = build_dir / "dist"
    exe_file = staged_dist / f"{target.app_name}.exe"
    if not exe_file.is_file():
        print(f"✗ 找不到打包完成的執行檔: {exe_file}")
        print(
            "✗ 如果上方顯示 PyInstaller 已成功，請檢查 Windows 安全性／防毒的保護歷程；"
            "EXE 可能在產生後立即被隔離。"
        )
        return False

    pending_dist = dist_dir.with_name(f".{dist_dir.name}-pending")
    backup_dist = dist_dir.with_name(f".{dist_dir.name}-backup")
    try:
        if backup_dist.exists() and not dist_dir.exists():
            os.replace(backup_dist, dist_dir)
        clean_build_outputs(pending_dist, backup_dist)
        pending_dist.mkdir(parents=True)
        shutil.copy2(exe_file, pending_dist / exe_file.name)
        shutil.copy2(user_info_file, pending_dist / "用戶資訊.txt")
        if dist_dir.exists():
            os.replace(dist_dir, backup_dist)
        try:
            os.replace(pending_dist, dist_dir)
        except OSError:
            if backup_dist.exists():
                os.replace(backup_dist, dist_dir)
            raise
        clean_build_outputs(backup_dist)
    except OSError as error:
        clean_build_outputs(pending_dist)
        print(f"✗ 無法交付打包結果: {error}")
        return False

    print(f"✓ EXE 已產生: {(dist_dir / exe_file.name).resolve()}")
    print(f"✓ 用戶資訊已複製: {(dist_dir / '用戶資訊.txt').resolve()}")
    print(f"✓ dist/ 僅保留 {exe_file.name} 與 用戶資訊.txt")
    return True
