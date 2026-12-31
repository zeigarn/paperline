"""Checks and stores uploaded files."""

import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import BinaryIO
from uuid import uuid4

PDF, TEXT = "application/pdf", "text/plain"


class RefusedFile(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class SavedFile:
    filename: str
    storage_key: str
    media_type: str
    size_bytes: int
    sha256: bytes


def display_name(name: str | None) -> str:
    """Only the last part of the path, without control characters. Never used as a path."""
    last = PurePosixPath(PureWindowsPath(name or "").name).name
    cleaned = re.sub(r"[\x00-\x1f\x7f\u200e\u200f\u202a-\u202e\u2066-\u2069]", "", last).strip(" .")
    return cleaned[-150:] or "document"


def detect_type(content: bytes) -> str:
    """Looks at the content. The name and the type sent by the browser prove nothing."""
    if content.startswith(b"%PDF-"):
        return PDF
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = "\x00"
    if not re.search(r"[\x00-\x08\x0e-\x1f\x7f]", text):
        return TEXT
    raise RefusedFile("UNSUPPORTED_FILE", "Only PDF files and UTF-8 text files are supported.")


def save_upload(stream: BinaryIO, name: str | None, folder: Path, limit: int) -> SavedFile:
    content = stream.read(limit + 1)
    if len(content) > limit:
        raise RefusedFile("FILE_TOO_LARGE", f"The file is larger than {limit // 1024} KB.")
    if not content.strip():
        raise RefusedFile("EMPTY_FILE", "The file is empty.")
    media_type = detect_type(content)
    key = uuid4().hex
    folder.mkdir(parents=True, exist_ok=True)
    # First under another name, so that a crash never leaves half a document behind the final name.
    temporary = folder / f"{key}.part"
    with temporary.open("xb") as file:
        file.write(content)
        file.flush()
        os.fsync(file.fileno())
    temporary.rename(folder / key)
    return SavedFile(display_name(name), key, media_type, len(content), _sha256(content))


def _sha256(content: bytes) -> bytes:
    return hashlib.sha256(content).digest()
