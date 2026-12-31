"""Requests to addresses that people entered must not reach the internal network."""

import socket
import ssl
import threading
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import httpx
import pytest
import trustme

from paperline.security import outbound
from paperline.security.outbound import AddressRefused, NameNotResolved, is_public, parse, post


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1", "10.1.2.3", "172.16.0.1", "192.168.1.1", "0.0.0.0", "100.64.0.1",
        "169.254.169.254",  # metadata of cloud providers
        "224.0.0.1", "239.255.255.250", "255.255.255.255", "240.0.0.1", "192.0.2.1", "198.18.0.1",
        "::", "::1", "fe80::1", "fec0::1", "fc00::1", "ff02::1", "2001:db8::1",
        # IPv4 addresses inside of IPv6 addresses
        "::ffff:127.0.0.1", "::127.0.0.1", "64:ff9b::7f00:1", "64:ff9b:1::a00:1", "2002:7f00:1::1",
        "2001:0:4136:e378:8000:63bf:3fff:fdd2",
    ],
)  # fmt: skip
def test_addresses_that_are_never_used(address: str) -> None:
    assert not is_public(address)


@pytest.mark.parametrize("address", ["93.184.215.14", "1.1.1.1", "2606:4700:4700::1111"])
def test_public_addresses_are_used(address: str) -> None:
    assert is_public(address)


@pytest.mark.parametrize(
    "address",
    [
        "http://example.org/hook",
        "ftp://example.org/hook",
        "https:///hook",
        "/hook",
        "https://user:password@example.org/hook",
        "https://example.org/hook#part",
        "https://localhost/hook",
        "https://api.localhost/hook",
        "https://127.0.0.1/hook",
        "https://[::1]/hook",
        "https://[::ffff:10.0.0.1]/hook",
        "https://exa mple.org/hook",
        "https://example.org:99999/hook",
        "https://hooks..example.org/hook",
        f"https://{'a' * 64}.example.org/hook",
    ],
)
def test_addresses_that_cannot_be_registered(address: str) -> None:
    with pytest.raises(AddressRefused):
        parse(address)


def test_the_exception_is_one_exact_host_and_port() -> None:
    allowed = ("receiver:9000",)
    assert parse("http://receiver:9000/hook", allowed)[1]
    for other in ("http://receiver:9001/hook", "http://receiver/hook", "http://receiver2:9000/"):
        with pytest.raises(AddressRefused):
            parse(other, allowed)


def resolves_to(monkeypatch: pytest.MonkeyPatch, *addresses: str) -> list[str]:
    """Every name leads to these addresses. Returns the list of the names that were looked up."""
    real, asked = socket.getaddrinfo, []

    def lookup(host: Any, port: Any, *args: Any, **kwargs: Any) -> Any:
        if host in addresses:  # the connection itself, which already has an address
            return real(host, port, *args, **kwargs)
        asked.append(host)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (item, port)) for item in addresses]

    monkeypatch.setattr(outbound.socket, "getaddrinfo", lookup)
    return asked


@pytest.mark.parametrize(
    "addresses", [["10.0.0.5"], ["93.184.215.14", "127.0.0.1"], ["64:ff9b::a00:5"]]
)
def test_a_public_name_with_a_private_address_is_refused(
    monkeypatch: pytest.MonkeyPatch, addresses: list[str]
) -> None:
    resolves_to(monkeypatch, *addresses)
    with pytest.raises(AddressRefused, match="private network"):
        post("https://hooks.example.org/", b"{}", {}, timeout=2)


@pytest.mark.parametrize("host", ["2130706433", "0x7f000001", "127.1"])
def test_unusual_spellings_of_an_address_do_not_help(host: str) -> None:
    # Which of the two happens depends on the resolver of the operating system.
    with pytest.raises((AddressRefused, NameNotResolved)):
        post(f"https://{host}/", b"{}", {}, timeout=2)


class SecureServer(HTTPServer):
    """An HTTPS server with a certificate for hooks.example.org."""

    def __init__(self, authority: trustme.CA) -> None:
        self.seen: list[tuple[str, str | None]] = []
        self.names: list[str | None] = []
        server = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                self.rfile.read(int(self.headers["Content-Length"]))
                server.seen.append((self.path, self.headers["Host"]))
                self.send_response(302 if self.path == "/moved" else 204)
                self.send_header("Location", "/elsewhere")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *_: object) -> None:
                pass

        super().__init__(("127.0.0.1", 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        authority.issue_cert("hooks.example.org").configure_cert(context)
        context.sni_callback = lambda _socket, name, _context: self.names.append(name)
        self.socket = context.wrap_socket(self.socket, server_side=True)

    def handle_error(self, *_: object) -> None:
        pass  # a client that refuses the certificate is expected


@pytest.fixture
def authority() -> trustme.CA:
    return trustme.CA()


@pytest.fixture
def secure_server(authority: trustme.CA) -> Iterator[SecureServer]:
    with SecureServer(authority) as server:
        threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
        yield server
        server.shutdown()


def send(
    server: SecureServer,
    authority: trustme.CA,
    name: str,
    path: str = "/hook",
    before: Callable[[], None] = lambda: None,
) -> int:
    trust = ssl.create_default_context()
    authority.configure_trust(trust)
    host = f"{name}:{server.server_port}"
    # 127.0.0.1 is private, so the test needs the exception for this name.
    return post(
        f"https://{host}{path}", b"{}", {}, timeout=5, allowed_private=(host,), certificates=trust,
        before_sending=before,
    ).status_code  # fmt: skip


def test_the_name_is_looked_up_once_and_the_certificate_belongs_to_the_name(
    monkeypatch: pytest.MonkeyPatch, secure_server: SecureServer, authority: trustme.CA
) -> None:
    """With a second lookup, an attacker could answer with an internal address (rebinding)."""
    asked = resolves_to(monkeypatch, "127.0.0.1")
    assert send(secure_server, authority, "hooks.example.org") == 204
    assert asked == ["hooks.example.org"]
    assert secure_server.names == ["hooks.example.org"]
    assert secure_server.seen == [("/hook", f"hooks.example.org:{secure_server.server_port}")]


def test_an_international_name_is_looked_up_as_it_was_registered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Python would look for "strasse.de", which belongs to somebody else."""
    asked = resolves_to(monkeypatch, "10.0.0.1")
    with pytest.raises(AddressRefused):
        post("https://straße.de/hook", b"{}", {}, timeout=5)
    assert asked == ["xn--strae-oqa.de"]


def test_a_certificate_for_another_name_is_refused(
    monkeypatch: pytest.MonkeyPatch, secure_server: SecureServer, authority: trustme.CA
) -> None:
    resolves_to(monkeypatch, "127.0.0.1")
    with pytest.raises(httpx.ConnectError, match="certificate"):
        send(secure_server, authority, "other.example.org")
    assert secure_server.seen == []


def test_redirects_are_not_followed(
    monkeypatch: pytest.MonkeyPatch, secure_server: SecureServer, authority: trustme.CA
) -> None:
    resolves_to(monkeypatch, "127.0.0.1")
    assert send(secure_server, authority, "hooks.example.org", "/moved") == 302
    assert [path for path, _ in secure_server.seen] == ["/moved"]


def test_the_last_question_comes_after_the_encryption_and_can_stop_the_request(
    monkeypatch: pytest.MonkeyPatch, secure_server: SecureServer, authority: trustme.CA
) -> None:
    resolves_to(monkeypatch, "127.0.0.1")
    asked: list[int] = []

    def allow() -> None:
        assert secure_server.names, "asked before the connection was ready"
        asked.append(len(secure_server.seen))

    def refuse() -> None:
        raise KeyError("stop")

    assert send(secure_server, authority, "hooks.example.org", before=allow) == 204
    assert asked == [0]  # once, and before the request arrived
    with pytest.raises(KeyError):
        send(secure_server, authority, "hooks.example.org", before=refuse)
    assert len(secure_server.seen) == 1
