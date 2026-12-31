import time

import pytest

from paperline.security.signatures import InvalidSecret, is_valid, sign


def test_the_example_of_the_specification() -> None:
    """Test vector of the reference libraries of Standard Webhooks."""
    signature = sign(
        "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw",
        "msg_p5jXN8AQM9LWM0D4loKWxJek",
        1614265330,
        b'{"test": 2432232314}',
    )
    assert signature == "v1,g0hM9SsE+OTPJTGt/tmIKtSyZlE3uFJELVlNIOLJ1OE="


SECRET = "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw"


def test_every_part_of_the_message_is_protected() -> None:
    now = int(time.time())
    signature = sign(SECRET, "a", now, b"body")
    assert is_valid(SECRET, "a", str(now), f"v1,other {signature}", b"body")
    assert not is_valid(SECRET, "b", str(now), signature, b"body")
    assert not is_valid(SECRET, "a", str(now - 1), signature, b"body")
    assert not is_valid(SECRET, "a", str(now), signature, b"Body")
    assert not is_valid(SECRET, "a", "soon", signature, b"body")


def test_a_recorded_message_expires() -> None:
    old = int(time.time()) - 301
    assert not is_valid(SECRET, "a", str(old), sign(SECRET, "a", old, b""), b"")


@pytest.mark.parametrize("secret", ["plain text", "whsec_???", "whsec_c2hvcnQ="])
def test_a_weak_or_broken_key_is_refused(secret: str) -> None:
    with pytest.raises(InvalidSecret):
        sign(secret, "a", 0, b"")
