from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


_OUTPUT_LOCK = threading.Lock()


@dataclass
class CreationSummary:
    login_account: str
    requested: int
    created: list[dict[str, str]] = field(default_factory=list)
    failed: int = 0
    workflow_error: str | None = None


@dataclass
class CreationResultCollector:
    """Thread-safe child-account statistics without changing v2 text output."""

    _items: list[CreationSummary] = field(default_factory=list)
    _active: dict[tuple[int, str], CreationSummary] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    @staticmethod
    def _key(login_account: str) -> tuple[int, str]:
        return (threading.get_ident(), login_account)

    def start(self, login_account: str, requested: int) -> None:
        with self._lock:
            item = CreationSummary(login_account, requested)
            self._items.append(item)
            # Duplicate agent rows still receive independent summaries. The
            # output writer separately serializes their shared destination.
            self._active[self._key(login_account)] = item

    def success(self, login_account: str, account_info: dict[str, Any]) -> None:
        account = str(account_info["account"])
        password = str(account_info["password"])
        with self._lock:
            self._active[self._key(login_account)].created.append(
                {"account": account, "password": password}
            )

    def failure(self, login_account: str) -> None:
        with self._lock:
            self._active[self._key(login_account)].failed += 1

    def workflow_failed(self, login_account: str, error: BaseException) -> None:
        with self._lock:
            item = self._active[self._key(login_account)]
            item.workflow_error = f"{type(error).__name__}: {error}"

    def snapshot(self) -> list[CreationSummary]:
        with self._lock:
            return [
                CreationSummary(
                    login_account=item.login_account,
                    requested=item.requested,
                    created=list(item.created),
                    failed=item.failed,
                    workflow_error=item.workflow_error,
                )
                for item in self._items
            ]


class AccountTextWriter:
    """Write the customer-facing v2 CSV-like text format safely."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def initialize(self, agent_account: str, agent_password: str) -> None:
        with _OUTPUT_LOCK:
            if self.path.exists():
                return
            with self.path.open("w", encoding="utf-8") as output:
                output.write("代理帳號,代理密碼\n")
                output.write(f"{agent_account},{agent_password}\n")
                output.write("遊戲帳號,遊戲密碼\n")

    def append(self, account_info: dict[str, Any]) -> None:
        with _OUTPUT_LOCK:
            with self.path.open("a", encoding="utf-8") as output:
                output.write(f"{account_info['account']},{account_info['password']}\n")


def account_password(item: Any) -> str:
    password = item.payload.get("password")
    if not isinstance(password, str) or not password:
        raise ValueError("帳號工作缺少密碼")
    return password


def creation_count(item: Any) -> int:
    count = item.payload.get("create_count")
    if not isinstance(count, int):
        raise ValueError("帳號工作缺少有效建立數量")
    return count


def desktop_output_path(login_account: str) -> Path:
    return Path.home() / "Desktop" / f"{login_account}.txt"
