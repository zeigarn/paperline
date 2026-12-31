"""Password hashing with Argon2id. The parameters come from the library, not from us."""

from pwdlib import PasswordHash

SHORTEST, LONGEST = 12, 200

_hasher = PasswordHash.recommended()
_unknown_account = _hasher.hash("no account has this password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    """Takes the same time for an unknown account, so that the answer does not reveal it."""
    correct = _hasher.verify(password, password_hash or _unknown_account)
    return correct and password_hash is not None
