"""One time limit for a whole HTTP request.

The time limits of httpx count for each single read. A server that sends one byte every few seconds
would never reach them, and would block a worker for as long as it likes. Here, every operation gets
only the time that is left.
"""

import ssl
import time
from collections.abc import Callable, Iterable
from functools import lru_cache

import httpcore
import httpx

_PART = 16_384


def _nothing() -> None:
    pass


class _Stream(httpcore.NetworkStream):
    def __init__(
        self,
        inner: httpcore.NetworkStream,
        left: Callable[[], float],
        before_sending: Callable[[], None],
    ) -> None:
        self._inner = inner
        self._left = left
        self._before_sending: Callable[[], None] | None = before_sending

    def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
        return self._inner.read(max_bytes, _within(timeout, self._left(), httpcore.ReadTimeout))

    def write(self, buffer: bytes, timeout: float | None = None) -> None:
        # The connection is open and encrypted, and nothing of the request has been sent yet.
        if self._before_sending is not None:
            self._before_sending()
            self._before_sending = None
        # In parts, because the time limit of the stream counts for every part that is accepted.
        for start in range(0, len(buffer), _PART):
            limit = _within(timeout, self._left(), httpcore.WriteTimeout)
            self._inner.write(buffer[start : start + _PART], limit)

    def close(self) -> None:
        self._inner.close()

    def start_tls(
        self,
        ssl_context: ssl.SSLContext,
        server_hostname: str | None = None,
        timeout: float | None = None,
    ) -> httpcore.NetworkStream:
        limit = _within(timeout, self._left(), httpcore.ConnectTimeout)
        inner = self._inner.start_tls(ssl_context, server_hostname, limit)
        return _Stream(inner, self._left, self._before_sending or _nothing)

    def get_extra_info(self, info: str) -> object:
        return self._inner.get_extra_info(info)


class _Backend(httpcore.SyncBackend):
    def __init__(self, left: Callable[[], float], before_sending: Callable[[], None]) -> None:
        self._left = left
        self._before_sending = before_sending

    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[httpcore.SOCKET_OPTION] | None = None,
    ) -> httpcore.NetworkStream:
        limit = _within(timeout, self._left(), httpcore.ConnectTimeout)
        inner = super().connect_tcp(host, port, limit, local_address, socket_options)
        return _Stream(inner, self._left, self._before_sending)


def _within(timeout: float | None, left: float, error: type[Exception]) -> float:
    if left <= 0:
        raise error("The time for the whole request is over.")
    return left if timeout is None else min(timeout, left)


@lru_cache
def _public_certificates() -> ssl.SSLContext:
    """Loading them takes a noticeable time, and they do not change."""
    return httpx.create_ssl_context(trust_env=False)


class DeadlineTransport(httpx.HTTPTransport):
    """For one request. `seconds` count from now. Never uses a proxy from the environment.

    `before_sending` is called when the connection is ready, just before the first byte of the
    request. If it raises, nothing is sent.
    """

    def __init__(
        self,
        seconds: float,
        certificates: ssl.SSLContext | None = None,
        before_sending: Callable[[], None] = _nothing,
    ) -> None:
        certificates = certificates or _public_certificates()
        end = time.monotonic() + seconds
        # httpx has no public way to choose the network backend. test_deadline.py notices a change.
        self._pool = httpcore.ConnectionPool(
            ssl_context=certificates,
            network_backend=_Backend(lambda: end - time.monotonic(), before_sending),
        )
