from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from .validator import (
    InputIssue,
    InputValidationError,
    parse_business_value,
    validate_credentials,
    validate_field_count,
)


class ErrorMode(str, Enum):
    ABORT = "abort"
    SKIP = "skip"
    EMPTY = "empty"


@dataclass(frozen=True)
class InputPolicy:
    encoding: str
    comment_prefixes: tuple[str, ...]
    normalize_fullwidth_comma: bool
    skip_first_physical_line: bool
    min_fields: int
    max_fields: int | None
    value_kind: str | None
    require_positive_value: bool
    validate_account: bool
    validate_password: bool
    error_mode: ErrorMode


@dataclass(frozen=True)
class AccountRecord:
    account: str
    password: str
    value: int | None
    proxy: Any | None
    line_number: int


POLICIES: dict[str, InputPolicy] = {
    "create.common": InputPolicy("utf-8-sig", ("#", "＃"), True, False, 3, 4, "digits", False, True, True, ErrorMode.ABORT),
    "create.wlj": InputPolicy("utf-8-sig", ("#", "＃"), True, False, 3, 4, "digits", False, True, True, ErrorMode.ABORT),
    "create.jfw": InputPolicy("utf-8", ("#",), False, True, 3, None, "int", True, False, False, ErrorMode.SKIP),
    "create.jz": InputPolicy("utf-8", ("#",), False, False, 3, None, "int", False, False, False, ErrorMode.EMPTY),
    "report.common": InputPolicy("utf-8", ("#",), False, False, 2, 3, None, False, False, False, ErrorMode.SKIP),
    "report.wlj": InputPolicy("utf-8", ("#",), False, False, 2, 3, None, False, False, False, ErrorMode.SKIP),
    "report.jfw": InputPolicy("utf-8-sig", ("#", "＃"), True, False, 2, 3, None, False, True, True, ErrorMode.ABORT),
    "report.jz": InputPolicy("utf-8", ("#",), False, False, 2, None, None, False, False, False, ErrorMode.ABORT),
    "return.common": InputPolicy("utf-8-sig", ("#", "＃"), True, False, 3, 4, "digits", False, True, True, ErrorMode.ABORT),
    "return.fpd": InputPolicy("utf-8-sig", ("#", "＃"), True, False, 3, 4, "digits", False, True, True, ErrorMode.ABORT),
    "return.jfw": InputPolicy("utf-8-sig", ("#", "＃"), True, False, 3, 4, "digits", False, True, True, ErrorMode.ABORT),
    "return.jz": InputPolicy("utf-8", ("#",), False, False, 3, None, "int", False, False, False, ErrorMode.ABORT),
    "return.wlj": InputPolicy("utf-8-sig", ("#", "＃"), True, False, 3, 4, "int", False, False, False, ErrorMode.EMPTY),
}


def resolve_business_input(
    base_dir: Path,
    *,
    frozen: bool | None = None,
    executable: str | None = None,
) -> Path:
    """Resolve input from an explicit business base directory or EXE directory."""
    is_frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    if is_frozen:
        executable_path = Path(executable or sys.executable).resolve()
        return executable_path.parent / "用戶資訊.txt"
    return Path(base_dir).resolve() / "用戶資訊.txt"


def parse_input_file(
    path: Path,
    policy: InputPolicy,
    *,
    use_proxy: bool,
    proxy_parser: Callable[[str], Any] | None = None,
    issue_handler: Callable[[InputIssue], None] | None = None,
) -> list[AccountRecord]:
    """Parse one v2-compatible input format with the approved v3 proxy meaning.

    `use_proxy=False` ignores any proxy column. `use_proxy=True` requires and
    validates it. No account can silently fall back to a direct connection.
    """
    lines = Path(path).read_text(encoding=policy.encoding).splitlines()
    records: list[AccountRecord] = []
    issues: list[InputIssue] = []

    for index, physical_line in enumerate(lines):
        line_number = index + 1
        line = physical_line.strip()
        if policy.skip_first_physical_line and index == 0:
            continue
        if not line or line.startswith(policy.comment_prefixes):
            continue
        if policy.normalize_fullwidth_comma:
            line = line.replace("，", ",")
        parts = [part.strip() for part in line.split(",")]

        issue = validate_field_count(parts, policy)
        if issue is not None:
            if _handle_issue(policy, issues, line_number, issue, issue_handler):
                return []
            continue

        try:
            account, password = parts[0], parts[1]
            validate_credentials(account, password, policy)

            value_index = 2 if policy.value_kind is not None else None
            value = (
                parse_business_value(parts[value_index], policy)
                if value_index is not None
                else None
            )
            proxy_index = 3 if value_index is not None else 2
            proxy = None
            if use_proxy:
                if len(parts) <= proxy_index or not parts[proxy_index]:
                    raise ValueError("缺少必要 Proxy")
                if proxy_parser is None:
                    raise ValueError("未提供 Proxy parser")
                proxy = proxy_parser(parts[proxy_index])
            records.append(
                AccountRecord(
                    account=account,
                    password=password,
                    value=value,
                    proxy=proxy,
                    line_number=line_number,
                )
            )
        except (TypeError, ValueError) as error:
            if _handle_issue(policy, issues, line_number, str(error), issue_handler):
                return []

    if issues and policy.error_mode is ErrorMode.ABORT:
        raise InputValidationError(issues)
    return records


def _handle_issue(
    policy: InputPolicy,
    issues: list[InputIssue],
    line_number: int,
    reason: str,
    issue_handler: Callable[[InputIssue], None] | None = None,
) -> bool:
    issue = InputIssue(line_number=line_number, reason=reason)
    issues.append(issue)
    if issue_handler is not None:
        issue_handler(issue)
    return policy.error_mode is ErrorMode.EMPTY

