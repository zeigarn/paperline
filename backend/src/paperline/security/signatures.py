"""Signed webhooks after the open specification https://www.standardwebhooks.com (version 1).

Receivers can check the signature with an existing library instead of writing their own code.
"""

import base64
import binascii
import hashlib
import hmac
import time

PREFIX = "whsec_"
TOLERANCE_SECONDS = 300


class InvalidSecret(ValueError):
    pass


def _key(secret: str) -> bytes:
    if not secret.startswith(PREFIX):
        raise InvalidSecret(f"The signing key has to start with {PREFIX}")
    try:
        key = base64.b64decode(secret.removeprefix(PREFIX), validate=True)
    except binascii.Error as error:
        raise InvalidSecret("The signing key is not valid Base64.") from error
    if not 24 <= len(key) <= 64:
        raise InvalidSecret("The signing key has to have between 24 and 64 bytes.")
    return key


def sign(secret: str, message_id: str, timestamp: int, body: bytes) -> str:
    signed = f"{message_id}.{timestamp}.".encode() + body
    digest = hmac.new(_key(secret), signed, hashlib.sha256).digest()
    return "v1," + base64.b64encode(digest).decode()


def is_valid(secret: str, message_id: str, timestamp: str, signatures: str, body: bytes) -> bool:
    """For a receiver. An old message is refused, so that nobody can record it and send it again."""
    if not timestamp.isdecimal() or abs(time.time() - int(timestamp)) > TOLERANCE_SECONDS:
        return False
    expected = sign(secret, message_id, int(timestamp), body)
    return any(hmac.compare_digest(expected, given) for given in signatures.split(" "))
