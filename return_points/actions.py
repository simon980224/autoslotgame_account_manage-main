from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any, Literal


class AdjustmentFailed(RuntimeError):
    """A platform positively identified that a point adjustment failed."""


class PartialAdjustmentError(AdjustmentFailed):
    """Some members completed but at least one member could not be confirmed."""


@dataclass(frozen=True)
class AdjustmentPlan:
    current_balance: int
    requested_target: int
    lower_bound: int
    upper_bound: int
    actual_target: int
    adjustment: int
    in_range: bool


def standard_adjustment_plan(current_balance: float, requested_target: int) -> AdjustmentPlan:
    """FIN/FPD/JZ/WLJ v2 tail-preserving target calculation."""
    current = round(current_balance)
    lower = requested_target - 50
    upper = requested_target + 49
    suffix = current % 100
    hundreds = requested_target // 100
    actual = hundreds * 100 + suffix if suffix <= 50 else (hundreds - 1) * 100 + suffix
    return AdjustmentPlan(
        current_balance=current,
        requested_target=requested_target,
        lower_bound=lower,
        upper_bound=upper,
        actual_target=actual,
        adjustment=actual - current,
        in_range=lower <= current <= upper,
    )


def jfw_adjustment_plan(current_balance: float, requested_target: int) -> AdjustmentPlan:
    """JFW v2 target calculation based on the lower edge of the allowed range."""
    current = int(float(current_balance))
    lower = requested_target - 50
    upper = requested_target + 49
    suffix = current % 100
    actual = (lower // 100) * 100 + suffix
    if actual < lower:
        actual += 100
    return AdjustmentPlan(
        current_balance=current,
        requested_target=requested_target,
        lower_bound=lower,
        upper_bound=upper,
        actual_target=actual,
        adjustment=actual - current,
        in_range=lower <= current <= upper,
    )


AdjustmentStatus = Literal["pending", "completed", "no_data", "partial", "failed"]


@dataclass
class AdjustmentSummary:
    login_account: str
    requested_target: int
    status: AdjustmentStatus = "pending"
    error: str | None = None


@dataclass
class ReturnPointsCollector:
    """Thread-safe account-level completion and partial-failure summary."""

    _items: list[AdjustmentSummary] = field(default_factory=list)
    _active: dict[tuple[int, str], AdjustmentSummary] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    @staticmethod
    def _key(login_account: str) -> tuple[int, str]:
        return (threading.get_ident(), login_account)

    def start(self, login_account: str, requested_target: int) -> None:
        with self._lock:
            summary = AdjustmentSummary(login_account, requested_target)
            self._items.append(summary)
            self._active[self._key(login_account)] = summary

    def finish(self, login_account: str, status: AdjustmentStatus = "completed") -> None:
        with self._lock:
            self._active[self._key(login_account)].status = status

    def fail(
        self,
        login_account: str,
        error: BaseException,
        *,
        partial: bool = False,
    ) -> None:
        with self._lock:
            summary = self._active[self._key(login_account)]
            summary.status = "partial" if partial else "failed"
            summary.error = f"{type(error).__name__}: {error}"

    def snapshot(self) -> list[AdjustmentSummary]:
        with self._lock:
            return [
                AdjustmentSummary(
                    login_account=item.login_account,
                    requested_target=item.requested_target,
                    status=item.status,
                    error=item.error,
                )
                for item in self._items
            ]


def account_password(item: Any) -> str:
    password = item.payload.get("password")
    if not isinstance(password, str) or not password:
        raise ValueError("帳號工作缺少密碼")
    return password


def target_amount(item: Any) -> int:
    amount = item.payload.get("target_amount")
    if not isinstance(amount, int):
        raise ValueError("帳號工作缺少有效目標金額")
    return amount
