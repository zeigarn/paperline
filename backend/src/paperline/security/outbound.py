"""HTTP requests to addresses that people entered.

Without these checks, such a request could reach services that trust the internal network (SSRF):

- Only HTTPS, no user name in the address, no redirects, no proxy from the environment.
- The name is resolved once. Every address has to be public, and the connection goes to exactly the
  address that was checked. A second lookup could give another answer (DNS rebinding).
- The certificate is still checked for the original name.

`allowed_private` lists exact pairs of host and port that may be private and use HTTP. It is empty
unless the operator sets it, which the demo does for its own receiver.
"""

import re
import socket
import ssl
import threading
import time
from collections.abc import Callable, Collection, Mapping
from contextlib import suppress
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv6Address, ip_address, ip_network

import httpx

from paperline.deadline import DeadlineTransport

# These public-looking networks lead to an IPv4 address that is written inside the address.
_TRANSLATED = [
    ip_network(network)
    for network in ("64:ff9b::/96", "64:ff9b:1::/48", "2002::/16", "2001::/32", "::/96")
]


_LABEL = r"[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_NAME = re.compile(rf"(?=.{{1,253}}$){_LABEL}(\.{_LABEL})*")


class AddressRefused(Exception):
    """The address may not be used. Trying again does not help."""


class NameNotResolved(Exception):
    """There is no address for the name, at least right now."""


@dataclass(frozen=True)
class Answer:
    status_code: int
    headers: Mapping[str, str]


def is_public(address: str) -> bool:
    ip = ip_address(address)
    if isinstance(ip, IPv6Address):
        if ip.ipv4_mapped is not None:
            return _is_public(ip.ipv4_mapped)
        if ip.is_site_local or any(ip in network for network in _TRANSLATED):
            return False
    return _is_public(ip)


def _is_public(ip: IPv4Address | IPv6Address) -> bool:
    # `is_global` alone is True for multicast addresses.
    return ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_unspecified)


def parse(address: str, allowed_private: Collection[str] = ()) -> tuple[httpx.URL, bool]:
    """The URL, and whether it is one of the allowed private hosts. Raises AddressRefused."""
    try:
        url = httpx.URL(address)
    except httpx.InvalidURL as error:
        raise AddressRefused("This is not a valid web address.") from error
    if url.scheme not in ("http", "https") or not url.host:
        raise AddressRefused("The address has to start with https:// and contain a host.")
    if url.userinfo:
        raise AddressRefused("The address must not contain a user name or a password.")
    # The library accepts more than a name server or a certificate could contain.
    if not (_NAME.fullmatch(url.raw_host.decode("ascii")) or ":" in url.host):
        raise AddressRefused("The host in the address is not valid.")
    if url.port is not None and not 0 < url.port < 65536:
        raise AddressRefused("The port in the address is not valid.")
    if url.fragment:
        raise AddressRefused("The address must not contain a # part.")
    port = url.port or (443 if url.scheme == "https" else 80)
    private = f"{url.host}:{port}" in allowed_private
    if url.scheme != "https" and not private:
        raise AddressRefused("The address has to start with https://.")
    if not private and _is_private_literal(url.host):
        raise AddressRefused("Addresses in private networks are not allowed.")
    return url, private


def _is_private_literal(host: str) -> bool:
    """A quick answer for the form. The real check happens with the addresses when it is sent."""
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        return not is_public(host)
    except ValueError:
        return False


def _look_up(host: str, port: int, timeout: float) -> list[str]:
    """The lookup of the operating system has no time limit, so it happens in a second thread."""
    found: list[str] = []

    def ask() -> None:
        with suppress(OSError, UnicodeError):
            answers = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
            found.extend(str(item[4][0]) for item in answers)

    thread = threading.Thread(target=ask, name="name-lookup", daemon=True)
    thread.start()
    thread.join(timeout)
    return list(found)


def _resolve(host: str, port: int, private: bool, timeout: float) -> str:
    addresses = _look_up(host, port, timeout)
    if not addresses:
        raise NameNotResolved(f"No address was found for {host}.")
    if not private and not all(is_public(address) for address in addresses):
        raise AddressRefused(f"{host} leads to a private network, which is not allowed.")
    return addresses[0]


def post(
    address: str,
    body: bytes,
    headers: Mapping[str, str],
    *,
    timeout: float,
    allowed_private: Collection[str] = (),
    certificates: ssl.SSLContext | None = None,
    before_sending: Callable[[], None] = lambda: None,
) -> Answer:
    """Sends the request once. The content of the answer is not read: nobody should rely on it.

    `timeout` is the limit for everything together, from the lookup of the name to the answer.
    `before_sending` is the last chance to stop: it can raise when the connection is already open.
    """
    end = time.monotonic() + timeout
    url, private = parse(address, allowed_private)
    port = url.port or (443 if url.scheme == "https" else 80)
    # The encoded name. Python would encode "ß" in another way than httpx and reach another domain.
    host = url.raw_host.decode("ascii")
    pinned = url.copy_with(host=_resolve(host, port, private, timeout))
    client = httpx.Client(
        transport=DeadlineTransport(end - time.monotonic(), certificates, before_sending),
        trust_env=False,
        follow_redirects=False,
        timeout=timeout,
    )
    with (
        client as http,
        http.stream(
            "POST",
            pinned,
            content=body,
            headers={**headers, "Host": url.netloc.decode("ascii")},
            extensions={"sni_hostname": host},
        ) as response,
    ):
        return Answer(response.status_code, dict(response.headers))
