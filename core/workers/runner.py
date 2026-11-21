from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from core.logger import SafeLogger, redact
from core.proxy import ProxyInfo


class ProxyManager(Protocol):
    def start_proxy_server(self, upstream: ProxyInfo) -> int: ...

    def raise_if_failed(self) -> None: ...

    def stop_proxy_server(self, port: int) -> None: ...

    def stop_all_servers(self) -> None: ...


class BrowserInitializer(Protocol):
    def initialize(
        self,
        account_key: str,
        *,
        proxy_url: str | None,
        abort_check: Callable[[], None] | None = None,
    ): ...


@dataclass(frozen=True)
class WorkItem:
    account_key: str
    payload: Mapping[str, Any] = field(default_factory=dict)
    proxy_info: ProxyInfo | None = None


@dataclass(frozen=True)
class WorkerResult:
    account_key: str
    success: bool
    error_type: str | None = None
    error_message: str | None = None


class AccountWorker:
    """Own and clean one account's proxy/browser resources."""

    def __init__(
        self,
        *,
        business: str,
        platform: str,
        require_proxy: bool,
        proxy_manager_factory: Callable[[], ProxyManager],
        browser_initializer: BrowserInitializer,
        workflow: Callable[[Any, WorkItem], None],
        startup_probe: Callable[[Any, WorkItem], None] | None = None,
        proxy_bind_host: str = "127.0.0.1",
        logger: SafeLogger | None = None,
    ) -> None:
        self.business = business
        self.platform = platform
        self.require_proxy = require_proxy
        self.proxy_manager_factory = proxy_manager_factory
        self.browser_initializer = browser_initializer
        self.workflow = workflow
        self.startup_probe = startup_probe
        self.proxy_bind_host = proxy_bind_host
        self.logger = logger or SafeLogger()

    def run(
        self,
        item: WorkItem,
        *,
        startup_ready_event: threading.Event | None = None,
    ) -> WorkerResult:
        secrets = ()
        if item.proxy_info is not None:
            secrets = (item.proxy_info.username, item.proxy_info.password)
        log = self.logger.with_secrets(*secrets).bind(
            business=self.business,
            platform=self.platform,
            account=item.account_key,
            thread=threading.current_thread().name,
        )
        proxy_manager: ProxyManager | None = None
        proxy_port: int | None = None
        browser_session = None

        def check_proxy() -> None:
            if proxy_manager is not None:
                checker = getattr(proxy_manager, "raise_if_failed", None)
                if callable(checker):
                    checker()

        try:
            if self.require_proxy:
                if item.proxy_info is None:
                    raise ValueError("此執行模式要求有效 Proxy")
                proxy_manager = self.proxy_manager_factory()
                # Any start/authentication exception stops this worker. There is no
                # branch that retries browser initialization without the proxy.
                proxy_port = proxy_manager.start_proxy_server(item.proxy_info)
                proxy_url = f"{self.proxy_bind_host}:{proxy_port}"
            else:
                # Development direct mode deliberately ignores a TXT proxy value.
                proxy_url = None

            browser_session = self.browser_initializer.initialize(
                item.account_key,
                proxy_url=proxy_url,
                abort_check=check_proxy if self.require_proxy else None,
            )
            check_proxy()
            if self.startup_probe is not None:
                # JFW report can place its login-page readiness check here.
                try:
                    self.startup_probe(browser_session.driver, item)
                except Exception:
                    check_proxy()
                    raise
                check_proxy()
            if startup_ready_event is not None:
                startup_ready_event.set()
            self.workflow(browser_session.driver, item)
            check_proxy()
            return WorkerResult(account_key=item.account_key, success=True)
        except Exception as error:
            if proxy_manager is not None:
                try:
                    check_proxy()
                except Exception as proxy_error:
                    error = proxy_error
            log.exception(error, "Worker 失敗")
            return WorkerResult(
                account_key=item.account_key,
                success=False,
                error_type=type(error).__name__,
                error_message=redact(error, secrets),
            )
        finally:
            # A startup failure must never leave a JFW scheduling group waiting.
            if startup_ready_event is not None:
                startup_ready_event.set()
            if browser_session is not None:
                try:
                    browser_session.close()
                except Exception as error:
                    log.exception(error, "瀏覽器清理失敗")
            if proxy_manager is not None and proxy_port is not None:
                try:
                    proxy_manager.stop_proxy_server(proxy_port)
                except Exception as error:
                    log.exception(error, "Proxy 清理失敗")
            if proxy_manager is not None:
                stop_all = getattr(proxy_manager, "stop_all_servers", None)
                if callable(stop_all):
                    try:
                        stop_all()
                    except Exception as error:
                        log.exception(error, "Proxy 完整清理失敗")


def _run_one(
    item: WorkItem,
    worker_factory: Callable[[], AccountWorker],
    *,
    startup_ready_event: threading.Event | None = None,
) -> WorkerResult:
    try:
        return worker_factory().run(
            item,
            startup_ready_event=startup_ready_event,
        )
    except Exception as error:
        return WorkerResult(
            account_key=item.account_key,
            success=False,
            error_type=type(error).__name__,
            error_message=redact(error),
        )
    finally:
        if startup_ready_event is not None:
            startup_ready_event.set()


class BatchThreadRunner:
    """Preserve v2 Thread batching without introducing an executor/asyncio."""

    def __init__(
        self,
        *,
        batch_size: int = 5,
        start_interval: float = 2.0,
        batch_interval: float = 5.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if batch_size < 1:
            raise ValueError("batch_size 必須大於 0")
        self.batch_size = batch_size
        self.start_interval = start_interval
        self.batch_interval = batch_interval
        self.sleep = sleep

    def run(
        self,
        items: Iterable[WorkItem],
        worker_factory: Callable[[], AccountWorker],
    ) -> list[WorkerResult]:
        pending = list(items)
        indexed_results: dict[int, WorkerResult] = {}
        results_lock = threading.Lock()

        def execute(index: int, item: WorkItem) -> None:
            result = _run_one(item, worker_factory)
            with results_lock:
                indexed_results[index] = result

        for batch_start in range(0, len(pending), self.batch_size):
            batch = pending[batch_start : batch_start + self.batch_size]
            threads: list[threading.Thread] = []
            for offset, item in enumerate(batch):
                index = batch_start + offset
                thread = threading.Thread(
                    target=execute,
                    args=(index, item),
                    name=f"account-{index + 1}",
                )
                threads.append(thread)
                thread.start()
                if offset < len(batch) - 1:
                    self.sleep(self.start_interval)
            for thread in threads:
                thread.join()
            if batch_start + self.batch_size < len(pending):
                self.sleep(self.batch_interval)
        return [indexed_results[index] for index in range(len(pending))]


class NonBatchThreadRunner:
    """JZ report mode: start every account without five-account batches."""

    def __init__(
        self,
        *,
        start_interval: float = 2.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.start_interval = start_interval
        self.sleep = sleep

    def run(
        self,
        items: Iterable[WorkItem],
        worker_factory: Callable[[], AccountWorker],
    ) -> list[WorkerResult]:
        pending = list(items)
        indexed_results: dict[int, WorkerResult] = {}
        results_lock = threading.Lock()

        def execute(index: int, item: WorkItem) -> None:
            result = _run_one(item, worker_factory)
            with results_lock:
                indexed_results[index] = result

        threads: list[threading.Thread] = []
        for index, item in enumerate(pending):
            thread = threading.Thread(
                target=execute,
                args=(index, item),
                name=f"account-{index + 1}",
            )
            threads.append(thread)
            thread.start()
            if index < len(pending) - 1:
                self.sleep(self.start_interval)
        for thread in threads:
            thread.join()
        return [indexed_results[index] for index in range(len(pending))]


class StartupEventBatchThreadRunner:
    """JFW report mode: batches of five, startup groups of two."""

    def __init__(
        self,
        *,
        batch_size: int = 5,
        startup_group_size: int = 2,
        batch_interval: float = 5.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if batch_size < 1 or startup_group_size < 1:
            raise ValueError("batch_size 與 startup_group_size 必須大於 0")
        self.batch_size = batch_size
        self.startup_group_size = startup_group_size
        self.batch_interval = batch_interval
        self.sleep = sleep

    def run(
        self,
        items: Iterable[WorkItem],
        worker_factory: Callable[[], AccountWorker],
    ) -> list[WorkerResult]:
        pending = list(items)
        indexed_results: dict[int, WorkerResult] = {}
        results_lock = threading.Lock()

        def execute(
            index: int,
            item: WorkItem,
            startup_event: threading.Event,
        ) -> None:
            result = _run_one(
                item,
                worker_factory,
                startup_ready_event=startup_event,
            )
            with results_lock:
                indexed_results[index] = result

        for batch_start in range(0, len(pending), self.batch_size):
            batch = pending[batch_start : batch_start + self.batch_size]
            threads: list[threading.Thread] = []
            for group_start in range(0, len(batch), self.startup_group_size):
                group = batch[group_start : group_start + self.startup_group_size]
                startup_events: list[threading.Event] = []
                for offset, item in enumerate(group):
                    index = batch_start + group_start + offset
                    startup_event = threading.Event()
                    thread = threading.Thread(
                        target=execute,
                        args=(index, item, startup_event),
                        name=f"account-{index + 1}",
                    )
                    threads.append(thread)
                    startup_events.append(startup_event)
                    thread.start()
                for startup_event in startup_events:
                    startup_event.wait()
            for thread in threads:
                thread.join()
            if batch_start + self.batch_size < len(pending):
                self.sleep(self.batch_interval)
        return [indexed_results[index] for index in range(len(pending))]

