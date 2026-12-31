"""Reading PDF files in the separate process. Needs no database."""

import io
import os
import subprocess
import sys
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen.canvas import Canvas

from paperline.domain.node_types import ReadDocument
from paperline.engine.results import Document, NodeContext, NodeFailed
from paperline.nodes import documents
from paperline.nodes.documents import DocumentReader, _why
from paperline.nodes.pdf_text import NO_LIMITS, TOO_MUCH_MEMORY
from paperline.security.files import PDF, TEXT
from tests.conftest import BACKEND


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


def in_child(code: str, *before: str) -> subprocess.CompletedProcess[str]:
    """Runs code in a process like the one of the reader. `before` runs without its limits."""
    lines = [*before, "from paperline.nodes.pdf_text import limit_resources", code]
    return subprocess.run(
        [sys.executable, "-c", "\n".join(lines)], capture_output=True, text=True, check=False
    )


def test_the_memory_of_the_parser_is_limited_on_every_system() -> None:
    """On macOS and Windows, a thread watches the memory. Linux has a limit of the kernel too."""
    code = (
        "import time; limit_resources(20, 300 * 1024**2); parts = []\n"
        "while len(parts) < 1000: parts.append(bytearray(b'x') * 10_000_000); time.sleep(0.005)\n"
        "print('no limit')"
    )
    done = in_child(code)
    assert "no limit" not in done.stdout
    assert done.returncode == TOO_MUCH_MEMORY or "MemoryError" in done.stderr


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such limits")
class TestLimitsOfTheKernel:
    def test_the_parser_cannot_write_into_files(self, tmp_path: Path) -> None:
        in_child(f"limit_resources(5, 1024**3); open({str(tmp_path / 'x')!r}, 'w').write('x')")
        # The limit is for the size: an empty file can be created. Nothing can be written into it.
        assert (tmp_path / "x").read_bytes() == b""

    def test_too_much_processor_time_has_its_own_signal(self) -> None:
        done = in_child("limit_resources(1, 1024**3)\nwhile True: pass")
        assert _why(done.returncode) == "TIMEOUT"

    @pytest.mark.skipif(sys.platform == "darwin", reason="macOS refuses this limit")
    @pytest.mark.parametrize("hard", ["700 * 1024**2", "resource.RLIM_INFINITY"])
    def test_a_lower_limit_of_the_system_is_kept(self, tmp_path: Path, hard: str) -> None:
        """Raising it is not allowed. 1.0.0 tried it, and called every healthy PDF damaged."""
        limit = f"(700 * 1024**2, {hard})"
        before = f"import resource; resource.setrlimit(resource.RLIMIT_AS, {limit})"
        after = "limit_resources(5, 1024**3); print(resource.getrlimit(resource.RLIMIT_AS)[0])"
        assert in_child(after, before).stdout.strip() == str(700 * 1024**2)

        import resource

        most = resource.getrlimit(resource.RLIMIT_AS)[1]
        code = f"{before}\nfrom tests.integration.test_document_reader import read, pdf\n"
        code += f"from pathlib import Path\nprint(read(Path({str(tmp_path)!r}), pdf('healthy')))"
        done = subprocess.run(
            [sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, check=False
        )
        assert "healthy" in done.stdout, done.stderr
        assert resource.getrlimit(resource.RLIMIT_AS)[1] == most  # only the child was limited


@pytest.mark.parametrize(
    ("exit_code", "code"),
    [
        (TOO_MUCH_MEMORY, "PDF_TOO_DEMANDING"),
        (NO_LIMITS, "PDF_READER_NOT_LIMITED"),
        (-11, "PDF_READER_STOPPED"),  # a crash
        (-9, "PDF_READER_STOPPED"),  # killed from outside, for example without free memory
        (1, "PDF_READER_STOPPED"),
        (0, "PDF_READER_STOPPED"),  # ended without an answer
    ],
)
def test_a_reader_that_ends_early_does_not_call_the_file_damaged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
    exit_code: int, code: str,
) -> None:  # fmt: skip
    def end(*_: object, **__: object) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess([], exit_code, b"", b"Traceback: secret text")

    monkeypatch.setattr(documents.subprocess, "run", end)
    with pytest.raises(NodeFailed) as caught:
        read(tmp_path, pdf("secret text"))
    assert caught.value.failure.code == code
    assert "is damaged" not in caught.value.failure.message
    [entry] = [record for record in caplog.records if record.message == "pdf_not_read"]
    assert (entry.code, entry.exit_code) == (code, exit_code)  # type: ignore[attr-defined]
    assert "secret text" not in str(entry.__dict__)


def test_a_server_that_cannot_limit_the_reader_opens_no_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    """The limits are never left out silently."""
    from paperline.nodes import pdf_text

    ended: list[int] = []

    def unknown() -> None:
        raise OSError("not known")

    def end(code: int) -> None:
        ended.append(code)
        raise SystemExit(code)

    monkeypatch.setattr(pdf_text, "_peak_memory", lambda: unknown)
    monkeypatch.setattr(pdf_text.os, "_exit", end)
    monkeypatch.setattr(sys, "argv", ["pdf_text", str(tmp_path / "missing"), "1", "1", "1", "1"])
    with pytest.raises(SystemExit):
        pdf_text.main()
    assert ended == [NO_LIMITS]
    assert capfd.readouterr().err.strip() == "OSError"


def test_an_unexpected_error_of_the_parser_is_named_in_the_log(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with pytest.raises(NodeFailed):
        read(tmp_path, b"%PDF-1.7\nnothing useful")
    [entry] = [record for record in caplog.records if record.message == "pdf_not_read"]
    assert entry.error.endswith("Error")  # type: ignore[attr-defined]


@pytest.mark.skipif(sys.platform != "linux", reason="only Linux has /proc")
def test_the_reader_cannot_look_into_the_environment_of_the_worker() -> None:
    """Its own environment is empty, but /proc shows the one of its parent."""
    look = "import os; print(open(f'/proc/{os.getppid()}/environ').read())"
    code = (
        "import subprocess, sys\nfrom paperline.security.process import hide_environment\n"
        f"def look(): return subprocess.run([sys.executable, '-c', {look!r}], env={{}},"
        " capture_output=True, text=True)\n"
        "print('SECRET_KEY' in look().stdout, hide_environment(), 'SECRET_KEY' in look().stdout,"
        " 'PermissionError' in look().stderr)"
    )
    done = subprocess.run(
        [sys.executable, "-c", code],
        env=os.environ | {"SECRET_KEY": "x"},
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert done.stdout.split() == ["True", "True", "False", "True"], done.stderr
