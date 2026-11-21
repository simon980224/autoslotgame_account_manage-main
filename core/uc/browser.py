from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from core.logger import SafeLogger


class BrowserInitializationError(RuntimeError):
    def __init__(self, attempts: int, last_error: BaseException) -> None:
        super().__init__(
            f"Chrome 初始化在 {attempts} 次嘗試後失敗（{type(last_error).__name__}）"
        )
        self.attempts = attempts
        self.last_error = last_error


_CHROME_INIT_SEMAPHORE = threading.Semaphore(2)


@dataclass(frozen=True)
class BrowserOptionsProfile:
    arguments: tuple[str, ...]
    preferences: Mapping[str, Any]


_BASE_ARGUMENTS = (
    "--disable-backgrounding-occluded-windows",
    "--disable-renderer-backgrounding",
    "--disable-background-timer-throttling",
    "--disable-sync",
    "--disable-default-apps",
    "--no-first-run",
    "--disk-cache-size=209715200",
    "--media-cache-size=209715200",
    "--lang=zh-TW",
    "--accept-lang=zh-TW,zh;q=0.9,en;q=0.5",
    "--disable-gpu",
    "--mute-audio",
    "--log-level=3",
)
_BASE_PREFERENCES = {
    "credentials_enable_service": False,
    "profile.password_manager_enabled": False,
    "profile.default_content_setting_values.notifications": 2,
    "profile.content_settings.exceptions.sound": {"*": {"setting": 2}},
    "intl.accept_languages": "zh-TW,zh;q=0.9,en;q=0.5",
}
_JFW_REPORT_PREFERENCES = {
    key: value
    for key, value in _BASE_PREFERENCES.items()
    if key != "profile.content_settings.exceptions.sound"
}

COMMON_BROWSER_OPTIONS = BrowserOptionsProfile(_BASE_ARGUMENTS, _BASE_PREFERENCES)
JFW_BROWSER_OPTIONS = BrowserOptionsProfile(
    ("--disable-background-networking", *_BASE_ARGUMENTS),
    _BASE_PREFERENCES,
)
JFW_REPORT_BROWSER_OPTIONS = BrowserOptionsProfile(
    ("--disable-background-networking", *_BASE_ARGUMENTS),
    _JFW_REPORT_PREFERENCES,
)
CREATE_JZ_BROWSER_OPTIONS = BrowserOptionsProfile(
    (*_BASE_ARGUMENTS, "--window-size=1280,800"),
    _BASE_PREFERENCES,
)
REPORT_JZ_BROWSER_OPTIONS = BrowserOptionsProfile(
    ("--app=about:blank", *_BASE_ARGUMENTS),
    _BASE_PREFERENCES,
)


_ENTRY_BROWSER_OPTIONS: dict[tuple[str, str], BrowserOptionsProfile] = {
    ("create_account", "common"): COMMON_BROWSER_OPTIONS,
    ("create_account", "jfw"): JFW_BROWSER_OPTIONS,
    ("create_account", "jz"): CREATE_JZ_BROWSER_OPTIONS,
    ("create_account", "wlj"): COMMON_BROWSER_OPTIONS,
    ("get_report", "common"): COMMON_BROWSER_OPTIONS,
    ("get_report", "jfw"): JFW_REPORT_BROWSER_OPTIONS,
    ("get_report", "jz"): REPORT_JZ_BROWSER_OPTIONS,
    ("get_report", "wlj"): COMMON_BROWSER_OPTIONS,
    ("return_points", "common"): COMMON_BROWSER_OPTIONS,
    ("return_points", "fpd"): COMMON_BROWSER_OPTIONS,
    ("return_points", "jfw"): JFW_BROWSER_OPTIONS,
    ("return_points", "jz"): COMMON_BROWSER_OPTIONS,
    ("return_points", "wlj"): COMMON_BROWSER_OPTIONS,
}


def browser_options_profile_for(
    business: str,
    platform: str,
) -> BrowserOptionsProfile:
    try:
        return _ENTRY_BROWSER_OPTIONS[(business, platform)]
    except KeyError as error:
        raise ValueError(f"沒有 Chrome options 相容設定：{business}.{platform}") from error


def get_chrome_major_version(
    run_command: Callable[..., Any] = subprocess.run,
) -> int | None:
    """Detect Chrome on macOS/Linux/Windows; return None for UC auto-detect."""
    candidates = (
        ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "--version"),
        ("google-chrome", "--version"),
        ("google-chrome-stable", "--version"),
        ("chromium-browser", "--version"),
        ("chromium", "--version"),
    )
    for command in candidates:
        try:
            result = run_command(command, capture_output=True, text=True, timeout=5)
            output = (result.stdout or "").strip() or (result.stderr or "").strip()
            match = re.search(r"(\d+)\.\d+\.\d+\.\d+", output)
            if match:
                return int(match.group(1))
        except Exception:
            continue
    try:
        import winreg

        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                key = winreg.OpenKey(hive, r"SOFTWARE\Google\Chrome\BLBeacon")
                version, _ = winreg.QueryValueEx(key, "version")
                match = re.search(r"(\d+)", version)
                if match:
                    return int(match.group(1))
            except Exception:
                continue
    except ImportError:
        pass
    return None


@dataclass
class BrowserSession:
    driver: Any
    profile_dir: Path
    _closed: bool = False

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            if self.driver is not None:
                self.driver.quit()
        finally:
            shutil.rmtree(self.profile_dir, ignore_errors=True)

    def __enter__(self) -> "BrowserSession":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        self.close()
        return False


class ChromeInitializer:
    """Create isolated UC sessions with exactly one bounded retry layer."""

    def __init__(
        self,
        *,
        chrome_factory: Callable[[Any, int | None], Any] | None = None,
        options_factory: Callable[[Path, str | None], Any] | None = None,
        version_detector: Callable[[], int | None] = get_chrome_major_version,
        semaphore: threading.Semaphore = _CHROME_INIT_SEMAPHORE,
        max_attempts: int = 5,
        retry_delay: float = 3.0,
        success_delay: float = 1.0,
        sleep: Callable[[float], None] = time.sleep,
        temp_root: Path | None = None,
        logger: SafeLogger | None = None,
        options_profile: BrowserOptionsProfile = COMMON_BROWSER_OPTIONS,
    ) -> None:
        if max_attempts != 5:
            raise ValueError("v3 Chrome 初始化必須恰好允許 5 次嘗試")
        self.chrome_factory = chrome_factory or self._default_chrome_factory
        self.options_factory = options_factory or self._default_options_factory
        self.version_detector = version_detector
        self.semaphore = semaphore
        self.max_attempts = max_attempts
        self.retry_delay = retry_delay
        self.success_delay = success_delay
        self.sleep = sleep
        self.temp_root = temp_root
        self.logger = logger or SafeLogger()
        self.options_profile = options_profile

    @staticmethod
    def _default_chrome_factory(options: Any, version_main: int | None) -> Any:
        import undetected_chromedriver as uc

        return uc.Chrome(options=options, version_main=version_main)

    def _default_options_factory(self, profile_dir: Path, proxy_url: str | None) -> Any:
        import undetected_chromedriver as uc

        options = uc.ChromeOptions()
        options.add_argument(f"--user-data-dir={profile_dir}")
        if proxy_url is not None:
            options.add_argument(f"--proxy-server=http://{proxy_url}")
        for argument in self.options_profile.arguments:
            options.add_argument(argument)
        options.add_experimental_option(
            "prefs",
            dict(self.options_profile.preferences),
        )
        return options

    def initialize(
        self,
        account_key: str,
        *,
        proxy_url: str | None,
        abort_check: Callable[[], None] | None = None,
    ) -> BrowserSession:
        safe_key = re.sub(r"[^A-Za-z0-9._-]", "_", account_key) or "account"
        last_error: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            if abort_check is not None:
                abort_check()
            profile_dir = Path(
                tempfile.mkdtemp(
                    prefix=f"v3_{safe_key}_{attempt}_{uuid.uuid4().hex}_",
                    dir=str(self.temp_root) if self.temp_root else None,
                )
            )
            driver = None
            try:
                # Options, version detection and profile creation stay outside the lock.
                options = self.options_factory(profile_dir, proxy_url)
                version_main = self.version_detector()
                with self.semaphore:
                    # Only the uc.Chrome/factory call is concurrency-limited.
                    driver = self.chrome_factory(options, version_main)
                if abort_check is not None:
                    abort_check()
                if self.success_delay:
                    self.sleep(self.success_delay)
                return BrowserSession(driver=driver, profile_dir=profile_dir)
            except Exception as error:
                last_error = error
                if driver is not None:
                    with suppress(Exception):
                        driver.quit()
                shutil.rmtree(profile_dir, ignore_errors=True)
                self.logger.error(
                    f"Chrome 初始化失敗 ({attempt}/{self.max_attempts}, {type(error).__name__})"
                )
                if abort_check is not None:
                    # A Proxy handler runs on another thread. Surface its original,
                    # stage-aware error instead of spending the remaining Chrome
                    # attempts or replacing it with a generic startup failure.
                    abort_check()
                if attempt < self.max_attempts:
                    self.sleep(self.retry_delay)
        assert last_error is not None
        raise BrowserInitializationError(self.max_attempts, last_error) from last_error

