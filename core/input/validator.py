from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol


class InputPolicyLike(Protocol):
    min_fields: int
    max_fields: int | None
    value_kind: str | None
    require_positive_value: bool
    validate_account: bool
    validate_password: bool


@dataclass(frozen=True)
class InputIssue:
    line_number: int
    reason: str


class InputValidationError(ValueError):
    def __init__(self, issues: Sequence[InputIssue]) -> None:
        self.issues = tuple(issues)
        summary = "; ".join(
            f"line {issue.line_number}: {issue.reason}" for issue in issues
        )
        super().__init__(summary)


_ACCOUNT_PATTERN = re.compile(r"^[A-Za-z0-9]+$")
_PASSWORD_PATTERN = re.compile(r"^\S+$")


def validate_field_count(parts: list[str], policy: InputPolicyLike) -> str | None:
    if len(parts) < policy.min_fields:
        return f"欄位不足，至少需要 {policy.min_fields} 欄"
    if policy.max_fields is not None and len(parts) > policy.max_fields:
        return f"欄位過多，最多允許 {policy.max_fields} 欄"
    return None


def validate_credentials(
    account: str,
    password: str,
    policy: InputPolicyLike,
) -> None:
    if policy.validate_account and not _ACCOUNT_PATTERN.fullmatch(account):
        raise ValueError("帳號格式錯誤")
    if policy.validate_password and not _PASSWORD_PATTERN.fullmatch(password):
        raise ValueError("密碼格式錯誤")


def parse_business_value(text: str, policy: InputPolicyLike) -> int:
    if policy.value_kind == "digits":
        if not text.isdigit():
            raise ValueError("業務數值必須為非負整數")
        value = int(text)
    elif policy.value_kind == "int":
        try:
            value = int(text)
        except ValueError as error:
            raise ValueError("業務數值必須為整數") from error
    else:
        raise ValueError("未知的業務數值規則")
    if policy.require_positive_value and value <= 0:
        raise ValueError("業務數值必須大於 0")
    return value
