from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Callable

# Allow direct VS Code/script execution while keeping package imports stable.
if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.build import effective_use_proxy
from core.logger import SafeLogger
from core.proxy import LocalProxyServerManager, proxy_compatibility_for
from core.uc import ChromeInitializer, browser_options_profile_for
from core.workers import (
    AccountWorker,
    BatchThreadRunner,
    NonBatchThreadRunner,
    StartupEventBatchThreadRunner,
)
from get_report.input_schema import read_report_accounts, to_work_items
from get_report.platforms import SUPPORTED_PLATFORMS, load_platform


# Developer-facing settings: do not replace these with CLI platform arguments.
# PLATFORM = "jfw"
# PLATFORM = "jz"
# PLATFORM = "wlj"
PLATFORM = "fin"
# PLATFORM = "plus"

# 是否使用代理伺服器（開發環境用如沒有proxy可用則設為 False）
USE_PROXY = True

# 版本號
VERSION = "3.0.0"


def runtime_use_proxy(*, development_use_proxy: bool, frozen: bool | None = None) -> bool:
    is_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    return effective_use_proxy(
        development_use_proxy=development_use_proxy,
        is_frozen=is_frozen,
    )


def runner_for(kind: str) -> Any:
    if kind == "batch":
        return BatchThreadRunner(batch_size=5, start_interval=2.0, batch_interval=5.0)
    if kind == "startup_event":
        return StartupEventBatchThreadRunner(
            batch_size=5,
            startup_group_size=2,
            batch_interval=5.0,
        )
    if kind == "non_batch":
        return NonBatchThreadRunner(start_interval=2.0)
    raise ValueError(f"未知的 Worker 排程：{kind}")


def run(
    *,
    platform: str = PLATFORM,
    development_use_proxy: bool = USE_PROXY,
    base_dir: Path | None = None,
    frozen: bool | None = None,
    executable: str | None = None,
    logger: SafeLogger | None = None,
    browser_initializer_factory: Callable[..., Any] = ChromeInitializer,
    proxy_manager_factory: Callable[..., Any] = LocalProxyServerManager,
    runner_factory: Callable[[str], Any] = runner_for,
) -> list[Any]:
    platform_key = platform.strip().lower()
    if platform_key not in SUPPORTED_PLATFORMS:
        raise ValueError(f"不支援的報表平台：{platform}")

    require_proxy = runtime_use_proxy(
        development_use_proxy=development_use_proxy,
        frozen=frozen,
    )
    log = logger or SafeLogger(use_color=True)
    business_dir = Path(base_dir) if base_dir is not None else Path(__file__).resolve().parent
    records = read_report_accounts(
        platform=platform_key,
        base_dir=business_dir,
        use_proxy=require_proxy,
        frozen=frozen,
        executable=executable,
        issue_handler=lambda issue: log.warning(
            f"用戶資訊.txt 第 {issue.line_number} 行：{issue.reason}"
        ),
    )
    items = to_work_items(records)
    if not items:
        raise ValueError("帳號列表為空，請檢查 用戶資訊.txt 是否有有效資料")

    selected = load_platform(platform_key)
    browser_initializer = browser_initializer_factory(
        options_profile=browser_options_profile_for(
            "get_report",
            selected.browser_profile,
        ),
        logger=log,
    )
    proxy_compatibility = proxy_compatibility_for(
        "get_report",
        selected.proxy_profile,
    )

    def make_worker() -> AccountWorker:
        return AccountWorker(
            business="get_report",
            platform=platform_key,
            require_proxy=require_proxy,
            proxy_manager_factory=lambda: proxy_manager_factory(
                compatibility=proxy_compatibility,
                logger=log,
            ),
            browser_initializer=browser_initializer,
            workflow=selected.workflow,
            startup_probe=selected.startup_probe,
            logger=log,
        )

    results = runner_factory(selected.runner_kind).run(items, make_worker)
    selected.export_results()
    return results


def main() -> None:
    print(f"報表 v{VERSION}（平台：{PLATFORM.upper()}）")
    results = run()
    succeeded = sum(result.success for result in results)
    print(f"所有帳號流程已完成：成功 {succeeded}，失敗 {len(results) - succeeded}")
    input("\n按 Enter 結束...")


if __name__ == "__main__":
    main()
