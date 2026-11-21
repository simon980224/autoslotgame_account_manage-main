from __future__ import annotations

import re
import threading
from collections.abc import Callable, Iterable


PRINT_LOCK = threading.Lock()
_CREDENTIAL_PATTERNS = (
    re.compile(r"(?i)(password|passwd|pwd|token|authorization)\s*[:=]\s*([^\s,;]+)"),
    re.compile(r"(?i)(proxy-authorization:\s*)([^\r\n]+)"),
    re.compile(r"(?i)(https?://[^:/\s]+:)([^@/\s]+)(@)"),
)


def redact(message: object, secrets: Iterable[str] = ()) -> str:
    """Return a display-safe message without known credentials."""
    text = str(message)
    for pattern in _CREDENTIAL_PATTERNS:
        if pattern.groups == 3:
            text = pattern.sub(r"\1***\3", text)
        else:
            text = pattern.sub(r"\1***", text)
    for secret in secrets:
        if secret:
            text = text.replace(secret, "***")
    return text


class SafeLogger:
    """Small thread-safe logger used by Core without file/database output."""

    def __init__(
        self,
        *,
        sink: Callable[[str], None] = print,
        secrets: Iterable[str] = (),
        context: dict[str, object] | None = None,
        use_color: bool = False,
    ) -> None:
        self._sink = sink
        self._secrets = tuple(str(value) for value in secrets if value)
        self._context = dict(context or {})
        self._use_color = use_color

    def bind(self, **context: object) -> "SafeLogger":
        return SafeLogger(
            sink=self._sink,
            secrets=self._secrets,
            context={**self._context, **context},
            use_color=self._use_color,
        )

    def with_secrets(self, *secrets: str) -> "SafeLogger":
        return SafeLogger(
            sink=self._sink,
            secrets=(*self._secrets, *(value for value in secrets if value)),
            context=self._context,
            use_color=self._use_color,
        )

    def _write(self, level: str, message: object) -> None:
        prefix = " ".join(
            f"{key}={redact(value, self._secrets)}"
            for key, value in self._context.items()
        )
        rendered = redact(message, self._secrets)
        line = f"[{level}]"
        if prefix:
            line += f" [{prefix}]"
        line += f" {rendered}"
        if self._use_color:
            try:
                from colorama import Fore, Style

                color = {
                    "INFO": Fore.GREEN,
                    "WARNING": Fore.YELLOW,
                    "ERROR": Fore.RED,
                }.get(level, "")
                line = f"{color}{line}{Style.RESET_ALL}"
            except ImportError:
                pass
        with PRINT_LOCK:
            self._sink(line)

    def info(self, message: object) -> None:
        self._write("INFO", message)

    def warning(self, message: object) -> None:
        self._write("WARNING", message)

    def error(self, message: object) -> None:
        self._write("ERROR", message)

    def exception(self, error: BaseException, message: str | None = None) -> None:
        detail = f"{type(error).__name__}: {error}"
        self._write("ERROR", f"{message}: {detail}" if message else detail)

