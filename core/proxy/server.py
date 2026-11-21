from __future__ import annotations

import base64
import re
import select
import socket
import threading
from collections.abc import Callable
from contextlib import suppress
from typing import Protocol
from urllib.parse import urlsplit

from core.logger import SafeLogger

from .models import (
    COMMON_PROXY_COMPATIBILITY,
    AuthHeaderMode,
    ProxyCompatibility,
    ProxyInfo,
)


class ProxyStartError(RuntimeError):
    pass


class ProxyConnectionError(RuntimeError):
    """A safe, stage-aware failure while talking to the upstream Proxy."""

    def __init__(
        self,
        message: str,
        *,
        stage: str = "proxy",
        status_code: int | None = None,
        fatal: bool = True,
    ) -> None:
        super().__init__(f"[{stage}] {message}")
        self.detail = message
        self.stage = stage
        self.status_code = status_code
        self.fatal = fatal


class ProxyAuthenticationError(ProxyConnectionError):
    pass


def describe_proxy_status(status_line: bytes) -> str:
    """Translate the v2 HTTP proxy statuses without exposing headers."""
    status_text = status_line.decode("latin-1", errors="replace").strip()
    match = re.match(r"^HTTP/\S+\s+(\d{3})", status_text)
    status_code = int(match.group(1)) if match else None
    descriptions = {
        400: "代理請求格式錯誤（HTTP 400）",
        401: "上游服務要求授權或授權未通過（HTTP 401）",
        403: "代理拒絕連線或目標網站被封鎖（HTTP 403）",
        407: "上游 Proxy 要求驗證或驗證未通過（HTTP 407）",
        429: "代理請求過於頻繁（HTTP 429）",
        502: "上游回傳 Bad Gateway（HTTP 502）",
        503: "上游回傳 Service Unavailable（HTTP 503）",
        504: "上游回傳 Gateway Timeout（HTTP 504）",
    }
    if status_code in descriptions:
        return descriptions[status_code]
    if status_code is not None:
        return f"代理建立隧道失敗（HTTP {status_code}）"
    return "代理未回傳有效的 HTTP 回應"


def describe_proxy_exception(error: BaseException) -> str:
    error_name = type(error).__name__
    number = getattr(error, "errno", None)
    system_code = f"，系統錯誤碼 {number}" if number is not None else ""
    if isinstance(error, (socket.timeout, TimeoutError)):
        return f"TCP 連線或代理資料傳輸逾時（{error_name}{system_code}）"
    if type(error).__module__ == "ssl" or type(error).__name__.endswith("SSLError"):
        return f"SSL/TLS 連線失敗（{error_name}{system_code}）"
    if isinstance(error, socket.gaierror):
        return f"代理主機 DNS 解析失敗（{error_name}{system_code}）"
    if isinstance(error, ConnectionRefusedError):
        return f"代理伺服器拒絕連線（{error_name}{system_code}）"
    if isinstance(error, ConnectionResetError):
        return f"連線被對端重設（{error_name}{system_code}）"
    if isinstance(error, ConnectionAbortedError):
        return f"連線被本機或對端中止（{error_name}{system_code}）"
    if isinstance(error, BrokenPipeError):
        return f"連線已關閉，無法繼續傳送資料（{error_name}{system_code}）"
    if isinstance(error, OSError):
        return f"代理網路 I/O 異常（{error_name}{system_code}）"
    return f"代理處理異常（{error_name}）"


class ProxyServer(Protocol):
    running: bool

    def start(self) -> None: ...

    def stop(self) -> None: ...

    def wait_ready(self, timeout: float) -> bool: ...

    @property
    def startup_error(self) -> BaseException | None: ...

    @property
    def connection_error(self) -> ProxyConnectionError | None: ...


class ProxyConnectionHandler:
    """HTTP/CONNECT forwarder based on the v2 proxy implementation."""

    def __init__(
        self,
        client_socket: socket.socket,
        upstream: ProxyInfo,
        *,
        timeout: float = 30.0,
        buffer_size: int = 4096,
        compatibility: ProxyCompatibility = COMMON_PROXY_COMPATIBILITY,
        logger: SafeLogger | None = None,
    ) -> None:
        self.client_socket = client_socket
        self.upstream = upstream
        self.timeout = timeout
        self.buffer_size = buffer_size
        self.compatibility = compatibility
        self.logger = (logger or SafeLogger()).with_secrets(
            upstream.password,
            upstream.username,
        )

    def handle(self) -> None:
        request = self._receive_headers(
            self.client_socket,
            stage="client-request",
            limit=1024 * 1024,
            fatal=False,
        )
        if not request:
            return
        if b"\r\n\r\n" not in request:
            raise ProxyConnectionError(
                "瀏覽器在完整送出 Proxy 請求標頭前關閉連線",
                stage="client-request",
                fatal=False,
            )
        self._last_request = request
        first_line = request.split(b"\r\n", 1)[0].decode("latin-1", "replace")
        try:
            method, target, _ = first_line.split(" ", 2)
        except ValueError as error:
            raise ProxyConnectionError(
                "瀏覽器送出的 Proxy 請求列格式無效",
                stage="client-request",
                fatal=False,
            ) from error
        if method.upper() == "CONNECT":
            self._handle_connect(target)
        else:
            self._handle_http(request, target)

    def _connect_upstream(self) -> socket.socket:
        try:
            upstream_socket = socket.create_connection(
                (self.upstream.host, self.upstream.port),
                timeout=self.timeout,
            )
            upstream_socket.settimeout(self.timeout)
            return upstream_socket
        except OSError as error:
            raise ProxyConnectionError(
                describe_proxy_exception(error),
                stage="upstream-connect",
            ) from error

    def _auth_header(self) -> bytes:
        raw = f"{self.upstream.username}:{self.upstream.password}".encode()
        return b"Proxy-Authorization: Basic " + base64.b64encode(raw)

    def _inject_auth_header(self, request: bytes) -> bytes:
        """Preserve the three byte-level insertion variants used by v2."""
        auth_header = self._auth_header() + b"\r\n"
        if self.compatibility.auth_header_mode is AuthHeaderMode.JFW_PARTITION:
            first_line, separator, remaining_headers = request.partition(b"\r\n")
            if not separator:
                return request + b"\r\n" + auth_header + b"\r\n"
            return first_line + separator + auth_header + remaining_headers
        if self.compatibility.auth_header_mode is AuthHeaderMode.WLJ_REBUILD_LINES:
            request_lines = request.split(b"\r\n")
            rebuilt = request_lines[0] + b"\r\n" + auth_header
            for line in request_lines[1:]:
                rebuilt += line + b"\r\n"
            return rebuilt
        if b"\r\n" not in request:
            return request + b"\r\n" + auth_header
        first_line, remainder = request.split(b"\r\n", 1)
        return first_line + b"\r\n" + auth_header + remainder

    def _handle_connect(self, target: str) -> None:
        upstream_socket = self._connect_upstream()
        try:
            try:
                # Preserve the complete browser request; only inject authentication.
                upstream_socket.sendall(self._inject_auth_header(self._last_request))
            except OSError as error:
                raise ProxyConnectionError(
                    describe_proxy_exception(error),
                    stage="connect-request-send",
                ) from error

            # Every platform now parses one complete CONNECT header. Compatibility
            # controls byte-level auth insertion, not response parsing.
            response = self._receive_connect_response(upstream_socket)
            response_header, separator, buffered_tunnel_data = response.partition(
                b"\r\n\r\n"
            )
            status = self._status_code(response_header)
            if not separator:
                if status is not None and status != 200:
                    self._send_minimal_status(status)
                    self._raise_for_status(
                        status,
                        response_header,
                        stage="connect-response",
                    )
                self._send_gateway_error()
                raise ProxyConnectionError(
                    "上游代理在完整 CONNECT 回應標頭前關閉連線",
                    stage="connect-response",
                    status_code=status,
                )
            if status != 200:
                # The challenge may be forwarded, but authorization credentials are
                # only present in the request and are never logged or echoed here.
                try:
                    self.client_socket.sendall(response_header + separator)
                except OSError:
                    pass
                self._raise_for_status(status, response_header, stage="connect-response")

            try:
                self.client_socket.sendall(response_header + separator)
                if buffered_tunnel_data:
                    self.client_socket.sendall(buffered_tunnel_data)
            except OSError:
                # The tunnel exists; Chrome closing its local side is normal.
                return
            self._forward_bidirectional(upstream_socket)
        finally:
            with suppress(OSError):
                upstream_socket.close()

    def _handle_http(self, request: bytes, target: str) -> None:
        parsed = urlsplit(target)
        if not parsed.scheme or not parsed.netloc:
            raise ProxyConnectionError(
                "HTTP Proxy 請求缺少絕對 URL",
                stage="client-request",
                fatal=False,
            )
        upstream_socket = self._connect_upstream()
        try:
            try:
                upstream_socket.sendall(self._inject_auth_header(request))
            except OSError as error:
                raise ProxyConnectionError(
                    describe_proxy_exception(error),
                    stage="http-request-send",
                ) from error
            self._forward_http_response(upstream_socket)
        finally:
            with suppress(OSError):
                upstream_socket.close()

    def _raise_for_status(
        self,
        status: int | None,
        response_header: bytes,
        *,
        stage: str,
    ) -> None:
        status_line = response_header.split(b"\r\n", 1)[0]
        message = describe_proxy_status(status_line)
        self.logger.error(message)
        # HTTP 407 is Proxy authentication. HTTP 401 is authorization requested
        # by the upstream service and must not be mislabeled as Proxy credentials.
        if status == 407:
            raise ProxyAuthenticationError(
                message,
                stage=stage,
                status_code=status,
            )
        raise ProxyConnectionError(message, stage=stage, status_code=status)

    def _receive_headers(
        self,
        sock: socket.socket,
        *,
        stage: str,
        limit: int,
        fatal: bool,
    ) -> bytes:
        data = bytearray()
        while b"\r\n\r\n" not in data:
            try:
                chunk = sock.recv(self.buffer_size)
            except OSError as error:
                raise ProxyConnectionError(
                    describe_proxy_exception(error),
                    stage=stage,
                    fatal=fatal,
                ) from error
            if not chunk:
                break
            data.extend(chunk)
            header_end = data.find(b"\r\n\r\n")
            header_length = header_end + 4 if header_end >= 0 else len(data)
            if header_length > limit:
                raise ProxyConnectionError(
                    "Proxy HTTP 標頭超過安全上限",
                    stage=stage,
                    fatal=fatal,
                )
        return bytes(data)

    def _receive_connect_response(self, sock: socket.socket) -> bytes:
        """Read a potentially fragmented CONNECT response up to 64 KiB."""
        return self._receive_headers(
            sock,
            stage="connect-response-receive",
            limit=65536,
            fatal=True,
        )

    def _send_gateway_error(self) -> None:
        try:
            self.client_socket.sendall(b"HTTP/1.1 502 Bad Gateway\r\n\r\n")
        except OSError:
            # Preserve the upstream failure as the primary diagnostic.
            pass

    def _send_minimal_status(self, status: int) -> None:
        try:
            self.client_socket.sendall(
                f"HTTP/1.1 {status} Proxy Error\r\nConnection: close\r\n\r\n".encode(
                    "ascii"
                )
            )
        except OSError:
            pass

    def _forward_http_response(self, upstream_socket: socket.socket) -> None:
        response = self._receive_headers(
            upstream_socket,
            stage="http-response-receive",
            limit=65536,
            fatal=True,
        )
        header, separator, _body = response.partition(b"\r\n\r\n")
        if not separator:
            status = self._status_code(header)
            if status in {400, 401, 403, 407, 429, 502, 503, 504}:
                self._send_minimal_status(status)
                self._raise_for_status(status, header, stage="http-response")
            self._send_gateway_error()
            raise ProxyConnectionError(
                "上游代理在完整 HTTP 回應標頭前關閉連線",
                stage="http-response",
                status_code=status,
            )
        status = self._status_code(header)
        try:
            self.client_socket.sendall(response)
        except OSError:
            if status not in {400, 401, 403, 407, 429, 502, 503, 504}:
                return
        if status in {400, 401, 403, 407, 429, 502, 503, 504}:
            self._raise_for_status(status, header, stage="http-response")

        while True:
            try:
                chunk = upstream_socket.recv(self.buffer_size)
            except (
                ConnectionResetError,
                ConnectionAbortedError,
                BrokenPipeError,
                socket.timeout,
            ):
                # A complete HTTP response header was already received. Closing the
                # response stream is not evidence of authentication failure.
                return
            except OSError as error:
                raise ProxyConnectionError(
                    describe_proxy_exception(error),
                    stage="http-response-forward",
                ) from error
            if not chunk:
                return
            try:
                self.client_socket.sendall(chunk)
            except (
                ConnectionResetError,
                ConnectionAbortedError,
                BrokenPipeError,
                socket.timeout,
            ):
                return

    @staticmethod
    def _status_code(response: bytes) -> int | None:
        status_line = response.split(b"\r\n", 1)[0]
        match = re.match(rb"^HTTP/\d+(?:\.\d+)?\s+(\d{3})(?:\s|$)", status_line)
        return int(match.group(1)) if match else None

    def _forward_bidirectional(self, upstream_socket: socket.socket) -> None:
        sockets = (self.client_socket, upstream_socket)
        while True:
            readable, _, exceptional = select.select(sockets, (), sockets, 1.0)
            if exceptional:
                return
            for source in readable:
                try:
                    data = source.recv(self.buffer_size)
                except (
                    ConnectionResetError,
                    ConnectionAbortedError,
                    BrokenPipeError,
                    socket.timeout,
                ):
                    # The CONNECT handshake already succeeded. Browser navigation,
                    # tab closure and keep-alive expiry commonly end here.
                    return
                if not data:
                    return
                target = upstream_socket if source is self.client_socket else self.client_socket
                try:
                    target.sendall(data)
                except (
                    ConnectionResetError,
                    ConnectionAbortedError,
                    BrokenPipeError,
                    socket.timeout,
                ):
                    return


class SimpleProxyServer:
    def __init__(
        self,
        host: str,
        port: int,
        upstream: ProxyInfo,
        *,
        compatibility: ProxyCompatibility = COMMON_PROXY_COMPATIBILITY,
        logger: SafeLogger | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.upstream = upstream
        self.compatibility = compatibility
        self.logger = (logger or SafeLogger()).with_secrets(
            upstream.password,
            upstream.username,
        )
        self.running = False
        self._socket: socket.socket | None = None
        self._ready = threading.Event()
        self._startup_error: BaseException | None = None
        self._connection_error: ProxyConnectionError | None = None
        self._error_lock = threading.Lock()

    @property
    def startup_error(self) -> BaseException | None:
        return self._startup_error

    @property
    def connection_error(self) -> ProxyConnectionError | None:
        with self._error_lock:
            return self._connection_error

    def _record_connection_error(self, error: ProxyConnectionError) -> None:
        if not error.fatal:
            return
        with self._error_lock:
            if self._connection_error is None:
                self._connection_error = error

    def wait_ready(self, timeout: float) -> bool:
        return self._ready.wait(timeout)

    def start(self) -> None:
        try:
            server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server_socket.bind((self.host, self.port))
            server_socket.listen()
            server_socket.settimeout(1.0)
            self._socket = server_socket
            self.running = True
            self._ready.set()
            while self.running:
                try:
                    client_socket, _ = server_socket.accept()
                except socket.timeout:
                    continue
                except OSError:
                    if not self.running:
                        break
                    raise
                thread = threading.Thread(
                    target=self._handle_client,
                    args=(client_socket,),
                    daemon=True,
                )
                thread.start()
        except BaseException as error:
            self._startup_error = error
            self._ready.set()
            raise
        finally:
            self.running = False
            with suppress(OSError):
                if self._socket is not None:
                    self._socket.close()

    def _handle_client(self, client_socket: socket.socket) -> None:
        try:
            client_socket.settimeout(30.0)
            ProxyConnectionHandler(
                client_socket,
                self.upstream,
                compatibility=self.compatibility,
                logger=self.logger,
            ).handle()
        except ProxyConnectionError as error:
            self._record_connection_error(error)
            self.logger.error(error)
        except Exception as error:
            self.logger.exception(
                error,
                f"Proxy client 處理失敗（{describe_proxy_exception(error)}）",
            )
        finally:
            with suppress(OSError):
                client_socket.close()

    def stop(self) -> None:
        self.running = False
        with suppress(OSError):
            if self._socket is not None:
                self._socket.close()


_PORT_LOCK = threading.Lock()
_NEXT_PORT = 9000


class LocalProxyServerManager:
    """Own one worker's local proxy servers and never returns a direct fallback."""

    def __init__(
        self,
        *,
        bind_host: str = "127.0.0.1",
        start_port: int | None = None,
        max_port_attempts: int = 50,
        ready_timeout: float = 3.0,
        server_factory: Callable[[str, int, ProxyInfo], ProxyServer] | None = None,
        health_check: Callable[[str, int, ProxyInfo], None] | None = None,
        port_available: Callable[[str, int], bool] | None = None,
        logger: SafeLogger | None = None,
        compatibility: ProxyCompatibility = COMMON_PROXY_COMPATIBILITY,
    ) -> None:
        self.bind_host = bind_host
        self.start_port = start_port
        self.max_port_attempts = max_port_attempts
        self.ready_timeout = ready_timeout
        self.logger = logger or SafeLogger()
        self.compatibility = compatibility
        self._server_factory = server_factory or self._default_server_factory
        self._health_check = health_check
        self._port_available = port_available or self._default_port_available
        self._servers: dict[int, ProxyServer] = {}
        self._threads: dict[int, threading.Thread] = {}
        self._lock = threading.Lock()

    def _default_server_factory(self, host: str, port: int, upstream: ProxyInfo) -> ProxyServer:
        return SimpleProxyServer(
            host,
            port,
            upstream,
            compatibility=self.compatibility,
            logger=self.logger,
        )

    @staticmethod
    def _default_port_available(host: str, port: int) -> bool:
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            probe.bind((host, port))
            return True
        except OSError:
            return False
        finally:
            probe.close()

    def _find_available_port(self) -> int:
        global _NEXT_PORT
        for offset in range(self.max_port_attempts):
            if self.start_port is None:
                with _PORT_LOCK:
                    candidate = _NEXT_PORT
                    _NEXT_PORT += 1
            else:
                candidate = self.start_port + offset
            if self._port_available(self.bind_host, candidate):
                return candidate
        raise ProxyStartError("無法找到可用的本機 Proxy 端口")

    def start_proxy_server(self, upstream: ProxyInfo) -> int:
        port = self._find_available_port()
        server = self._server_factory(self.bind_host, port, upstream)

        def run() -> None:
            try:
                server.start()
            except BaseException:
                return

        thread = threading.Thread(target=run, daemon=True, name=f"proxy-{port}")
        thread.start()
        if not server.wait_ready(self.ready_timeout):
            server.stop()
            thread.join(timeout=2.0)
            raise ProxyStartError("[local-listen] 本機 Proxy 啟動逾時")
        if server.startup_error is not None or not server.running:
            server.stop()
            thread.join(timeout=2.0)
            error = server.startup_error
            detail = describe_proxy_exception(error) if error else "未知錯誤"
            raise ProxyStartError(
                f"[local-listen] 本機 Proxy 啟動失敗：{detail}"
            ) from error
        try:
            if self._health_check is not None:
                self._health_check(self.bind_host, port, upstream)
        except BaseException:
            server.stop()
            thread.join(timeout=2.0)
            raise
        with self._lock:
            self._servers[port] = server
            self._threads[port] = thread
        return port

    def raise_if_failed(self) -> None:
        """Propagate the first fatal connection error to the owning Worker."""
        with self._lock:
            servers = tuple(self._servers.values())
        for server in servers:
            error = getattr(server, "connection_error", None)
            if error is not None:
                raise error

    def stop_proxy_server(self, port: int) -> None:
        with self._lock:
            server = self._servers.pop(port, None)
            thread = self._threads.pop(port, None)
        if server is not None:
            server.stop()
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2.0)

    def stop_all_servers(self) -> None:
        with self._lock:
            ports = tuple(self._servers)
        for port in ports:
            self.stop_proxy_server(port)

    def __enter__(self) -> "LocalProxyServerManager":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        self.stop_all_servers()
        return False

