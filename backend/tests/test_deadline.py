"""One time limit for the whole request, also against servers that are slow on purpose."""

import socket
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import suppress
from itertools import chain, repeat

import httpx
import pytest

from paperline.deadline import DeadlineTransport
from paperline.security.outbound import NameNotResolved, post

type Talk = Callable[[socket.socket], None]


@pytest.fixture
def slow_server() -> Iterator[Callable[[Talk], str]]:
    listener = socket.create_server(("127.0.0.1", 0))
    ended = threading.Event()

    def start(talk: Talk) -> str:
        def serve() -> None:
            with suppress(OSError):
                connection, _ = listener.accept()
                with connection:
                    while not ended.is_set():
                        talk(connection)
                        time.sleep(0.05)

        threading.Thread(target=serve, daemon=True).start()
        return f"127.0.0.1:{listener.getsockname()[1]}"

    yield start
    ended.set()
    listener.close()


@pytest.mark.parametrize(
    ("first", "then"),
    [(b"HTTP/1.1 200 OK\r\nX: ", b"x"), (b"", b"HTTP/1.1 102 Processing\r\n\r\n")],
    ids=["a header without an end", "always a new preliminary answer"],
)
def test_a_receiver_cannot_hold_the_worker(
    slow_server: Callable[[Talk], str], first: bytes, then: bytes
) -> None:
    pieces = chain([first], repeat(then))
    address = slow_server(lambda connection: connection.sendall(next(pieces)))
    started = time.monotonic()
    with pytest.raises(httpx.ReadTimeout):
        post(f"http://{address}/", b"{}", {}, timeout=0.5, allowed_private=(address,))
    assert time.monotonic() - started < 1.5


def test_an_answer_without_an_end_is_cut_off(slow_server: Callable[[Talk], str]) -> None:
    pieces = chain([b"HTTP/1.1 200 OK\r\n\r\n"], repeat(b"x"))
    address = slow_server(lambda connection: connection.sendall(next(pieces)))
    started = time.monotonic()
    with (
        httpx.Client(transport=DeadlineTransport(0.5), timeout=0.5) as http,
        pytest.raises(httpx.ReadTimeout),
    ):
        http.get(f"http://{address}/")
    assert 0.4 < time.monotonic() - started < 1.5


def test_a_name_server_that_does_not_answer_is_given_up(monkeypatch: pytest.MonkeyPatch) -> None:
    released = threading.Event()
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_, **__: released.wait(10) and [])
    started = time.monotonic()
    with pytest.raises(NameNotResolved):
        post("https://hooks.example.org/", b"{}", {}, timeout=0.3)
    assert time.monotonic() - started < 1.5
    released.set()
