"""Reading PDF files in the separate process. Needs no database."""

import io
import os
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen.canvas import Canvas

from paperline.domain.node_types import ReadDocument
from paperline.engine.results import Document, NodeContext, NodeFailed
from paperline.nodes import documents
from paperline.nodes.documents import DocumentReader
from paperline.security.files import PDF, TEXT


def pdf(*pages: str) -> bytes:
    buffer = io.BytesIO()
    canvas = Canvas(buffer)
    for page in pages:
        canvas.drawString(50, 700, page)
        canvas.showPage()
    canvas.save()
    return buffer.getvalue()


def encrypted() -> bytes:
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf("secret"))))
    writer.encrypt("password", algorithm="RC4-128")
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def read(folder: Path, content: bytes, media_type: str = PDF, timeout: float = 30) -> Any:
    path = folder / "file"
    path.write_bytes(content)
    context = NodeContext(
        uuid4(), uuid4(), "read", 1, ReadDocument(), {}, timeout,
        Document(path, "file", media_type, "00"),
    )  # fmt: skip
    return DocumentReader(max_pages=3, max_characters=500)(context).output


def test_text_of_all_pages(tmp_path: Path) -> None:
    result = read(tmp_path, pdf("First page", "Second page à"))
    assert result["pages"] == 2
    assert "First page" in result["text"]
    assert "Second page à" in result["text"]


def test_a_text_file(tmp_path: Path) -> None:
    result = read(tmp_path, "\ufeffCiao, già pagato".encode(), TEXT)
    assert result == {"text": "Ciao, già pagato", "pages": 1, "characters": 16}


@pytest.mark.parametrize(
    ("content", "code"),
    [
        (pdf(""), "NO_TEXT"),
        (encrypted(), "ENCRYPTED_PDF"),
        (b"%PDF-1.7\nnothing useful", "DAMAGED_PDF"),
        (pdf("complete")[:400], "DAMAGED_PDF"),
        (pdf("a", "b", "c", "d"), "TOO_MANY_PAGES"),
        (pdf("x" * 501), "TEXT_TOO_LONG"),
    ],
    ids=["empty", "encrypted", "garbage", "cut-off", "pages", "long"],
)
def test_files_that_cannot_be_used_have_a_clear_reason(
    tmp_path: Path, content: bytes, code: str
) -> None:
    with pytest.raises(NodeFailed) as caught:
        read(tmp_path, content)
    assert caught.value.failure.code == code
    assert not caught.value.failure.retryable


def test_a_slow_parser_is_killed(tmp_path: Path) -> None:
    with pytest.raises(NodeFailed) as caught:
        read(tmp_path, pdf("text"), timeout=0.01)
    assert caught.value.failure.code == "TIMEOUT"


def test_the_parser_gets_no_secrets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PAPERLINE_DATABASE_URL", "secret")
    seen: dict[str, str] = {}
    original = documents.subprocess.run

    def spy(*arguments: Any, **options: Any) -> Any:
        seen.update(options["env"])
        return original(*arguments, **options)

    monkeypatch.setattr(documents.subprocess, "run", spy)
    read(tmp_path, pdf("text"))
    assert set(seen) <= {"SYSTEMROOT", "SystemRoot"}


@pytest.mark.skipif(os.name == "nt", reason="Windows has no resource limits")
def test_the_parser_cannot_write_into_files(tmp_path: Path) -> None:
    import subprocess
    import sys

    code = (
        "from paperline.nodes.pdf_text import limit_resources; limit_resources(5)\n"
        f"open({str(tmp_path / 'x')!r}, 'w').write('x')"
    )
    subprocess.run([sys.executable, "-c", code], capture_output=True, check=False)
    # The limit is for the size, so an empty file can be created. Nothing can be written into it.
    assert (tmp_path / "x").read_bytes() == b""
