from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from core.input import AccountRecord, InputIssue, POLICIES, parse_input_file, resolve_business_input
from core.proxy import parse_proxy_connection
from core.workers import WorkItem


REPORT_INPUT_POLICIES = {
    "fin": "report.common",
    "plus": "report.common",
    "jfw": "report.jfw",
    "jz": "report.jz",
    "wlj": "report.wlj",
}


def read_report_accounts(
    *,
    platform: str,
    base_dir: Path,
    use_proxy: bool,
    frozen: bool | None = None,
    executable: str | None = None,
    proxy_parser: Callable[[str], Any] = parse_proxy_connection,
    issue_handler: Callable[[InputIssue], None] | None = None,
) -> list[AccountRecord]:
    try:
        policy = POLICIES[REPORT_INPUT_POLICIES[platform]]
    except KeyError as error:
        raise ValueError(f"不支援的報表平台：{platform}") from error
    input_path = resolve_business_input(
        base_dir,
        frozen=frozen,
        executable=executable,
    )
    return parse_input_file(
        input_path,
        policy,
        use_proxy=use_proxy,
        proxy_parser=proxy_parser,
        issue_handler=issue_handler,
    )


def to_work_items(records: list[AccountRecord]) -> list[WorkItem]:
    return [
        WorkItem(
            account_key=record.account,
            payload={"password": record.password, "line_number": record.line_number},
            proxy_info=record.proxy,
        )
        for record in records
    ]

