from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable


class ProxyConfigurationError(ValueError):
    """Proxy input cannot be resolved safely."""


class AuthHeaderMode(str, Enum):
    """Byte-compatible authentication header variants found in v2."""

    FIRST_LINE = "first_line"
    JFW_PARTITION = "jfw_partition"
    WLJ_REBUILD_LINES = "wlj_rebuild_lines"


class ConnectResponseMode(str, Enum):
    """Historical v2 labels retained for configuration compatibility.

    Core now reads a complete CONNECT response header for every mode.
    """

    SINGLE_RECV_SYNTHETIC = "single_recv_synthetic"
    JFW_COMPLETE_HEADER = "jfw_complete_header"


@dataclass(frozen=True)
class ProxyCompatibility:
    auth_header_mode: AuthHeaderMode
    connect_response_mode: ConnectResponseMode


COMMON_PROXY_COMPATIBILITY = ProxyCompatibility(
    auth_header_mode=AuthHeaderMode.FIRST_LINE,
    connect_response_mode=ConnectResponseMode.SINGLE_RECV_SYNTHETIC,
)
JFW_PROXY_COMPATIBILITY = ProxyCompatibility(
    auth_header_mode=AuthHeaderMode.JFW_PARTITION,
    connect_response_mode=ConnectResponseMode.JFW_COMPLETE_HEADER,
)
JZ_PROXY_COMPATIBILITY = ProxyCompatibility(
    auth_header_mode=AuthHeaderMode.FIRST_LINE,
    connect_response_mode=ConnectResponseMode.SINGLE_RECV_SYNTHETIC,
)
WLJ_PROXY_COMPATIBILITY = ProxyCompatibility(
    auth_header_mode=AuthHeaderMode.WLJ_REBUILD_LINES,
    connect_response_mode=ConnectResponseMode.SINGLE_RECV_SYNTHETIC,
)


_ENTRY_COMPATIBILITY: dict[tuple[str, str], ProxyCompatibility] = {
    ("create_account", "common"): COMMON_PROXY_COMPATIBILITY,
    ("create_account", "jfw"): JFW_PROXY_COMPATIBILITY,
    ("create_account", "jz"): JZ_PROXY_COMPATIBILITY,
    ("create_account", "wlj"): WLJ_PROXY_COMPATIBILITY,
    ("get_report", "common"): COMMON_PROXY_COMPATIBILITY,
    ("get_report", "jfw"): JFW_PROXY_COMPATIBILITY,
    ("get_report", "jz"): JZ_PROXY_COMPATIBILITY,
    ("get_report", "wlj"): WLJ_PROXY_COMPATIBILITY,
    ("return_points", "common"): COMMON_PROXY_COMPATIBILITY,
    ("return_points", "fpd"): COMMON_PROXY_COMPATIBILITY,
    ("return_points", "jfw"): JFW_PROXY_COMPATIBILITY,
    ("return_points", "jz"): JZ_PROXY_COMPATIBILITY,
    # The v2 return_points WLJ file uses the JZ/common insertion variant.
    ("return_points", "wlj"): JZ_PROXY_COMPATIBILITY,
}


def proxy_compatibility_for(business: str, platform: str) -> ProxyCompatibility:
    try:
        return _ENTRY_COMPATIBILITY[(business, platform)]
    except KeyError as error:
        raise ProxyConfigurationError(
            f"沒有 Proxy 相容設定：{business}.{platform}"
        ) from error


@dataclass(frozen=True)
class ProxyProvider:
    username_prefix: str
    password: str
    host_override: str | None = None


@dataclass(frozen=True)
class ProxyInfo:
    host: str
    port: int
    username: str
    password: str
    display_host: str | None = None

    def __post_init__(self) -> None:
        if not self.host:
            raise ProxyConfigurationError("代理主機不能為空")
        if not 0 < self.port < 65536:
            raise ProxyConfigurationError("代理埠號無效")
        if not self.username:
            raise ProxyConfigurationError("代理使用者名稱不能為空")
        if not self.password:
            raise ProxyConfigurationError("代理密碼不能為空")

    def __str__(self) -> str:
        visible = self.display_host or self.host
        prefix = self.username[:3]
        return f"ProxyInfo({visible}:{self.port}, user={prefix}***)"

    @classmethod
    def from_connection_string(
        cls,
        connection_string: str,
        providers: Iterable[ProxyProvider] | None = None,
    ) -> "ProxyInfo":
        if providers is None:
            # Imported lazily to keep the model module independent and import-safe.
            from .providers import DEFAULT_PROXY_PROVIDERS

            providers = DEFAULT_PROXY_PROVIDERS
        parts = [part.strip() for part in connection_string.split(":")]
        if len(parts) != 3 or not all(parts):
            raise ProxyConfigurationError(
                "代理連接字串格式錯誤（應為 host:port:username）"
            )
        display_host, port_text, username = parts
        try:
            port = int(port_text)
        except ValueError as error:
            raise ProxyConfigurationError("代理埠號必須是整數") from error

        provider = next(
            (item for item in providers if username.startswith(item.username_prefix)),
            None,
        )
        if provider is None:
            raise ProxyConfigurationError("無法依代理使用者名稱判斷供應商")
        return cls(
            host=provider.host_override or display_host,
            port=port,
            username=username,
            password=provider.password,
            display_host=display_host,
        )


def parse_proxy_connection(connection_string: str) -> ProxyInfo:
    """Parse the customer-facing v2 ``host:port:username`` format.

    Provider selection and the matching managed password stay inside Core so
    business entry points never need to receive or log provider credentials.
    """
    return ProxyInfo.from_connection_string(connection_string)

