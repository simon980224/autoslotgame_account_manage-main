from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ReportCollector:
    """Thread-safe owner of successful per-account report payloads."""

    _items: list[dict[str, Any]] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def add_account_report(
        self,
        *,
        login_account: str,
        report_data: dict[str, list[dict[str, Any]]],
    ) -> None:
        with self._lock:
            self._items.append(
                {
                    "login_account": login_account,
                    "report_data": report_data,
                }
            )

    def extend_rows(self, rows: list[dict[str, Any]]) -> None:
        """JFW stores already flattened period rows in v2 order."""
        with self._lock:
            self._items.extend(rows)

    def snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._items)

    def __bool__(self) -> bool:
        with self._lock:
            return bool(self._items)


def account_password(item: Any) -> str:
    """Read the password from a WorkItem without logging the payload."""
    password = item.payload.get("password")
    if not isinstance(password, str) or not password:
        raise ValueError("帳號工作缺少密碼")
    return password

