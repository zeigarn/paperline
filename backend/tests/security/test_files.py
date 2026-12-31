import io
from pathlib import Path

import pytest

from paperline.security.files import PDF, TEXT, RefusedFile, detect_type, display_name, save_upload


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("../../etc/passwd", "passwd"), ("C:\\Users\\x\\invoice.pdf", "invoice.pdf"),
        ("a\x00b\r\n.pdf", "ab.pdf"), ("..", "document"), (None, "document"), ("", "document"),
        ("fdp.\u202eexe", "fdp.exe"), ("Rechnung für März.pdf", "Rechnung für März.pdf"),
        ("x" * 300 + ".pdf", "x" * 146 + ".pdf"),
    ],
)  # fmt: skip
def test_names_are_for_display_only(name: str | None, expected: str) -> None:
    assert display_name(name) == expected


@pytest.mark.parametrize(
    ("content", "expected"),
    [(b"%PDF-1.7 ...", PDF), (b"Hello", TEXT), ("\ufeffCiao, già".encode(), TEXT)],
)
def test_the_type_comes_from_the_content(content: bytes, expected: str) -> None:
    assert detect_type(content) == expected


@pytest.mark.parametrize(
    "content",
    [b"MZ\x90\x00\x03", b"PK\x03\x04", b"\x89PNG\r\n", b"\xff\xfeH\x00i\x00", b"text\x00more"],
)
def test_other_files_are_refused(content: bytes) -> None:
    with pytest.raises(RefusedFile, match="Only PDF"):
        detect_type(content)


def test_size_limits(tmp_path: Path) -> None:
    save_upload(io.BytesIO(b"a" * 100), "a.txt", tmp_path, 100)
    for content, code in (
        (b"a" * 101, "FILE_TOO_LARGE"),
        (b"", "EMPTY_FILE"),
        (b" \n", "EMPTY_FILE"),
    ):
        with pytest.raises(RefusedFile) as caught:
            save_upload(io.BytesIO(content), "a.txt", tmp_path, 100)
        assert caught.value.code == code
    assert len(list(tmp_path.iterdir())) == 1, "a refused file leaves nothing behind"


def test_the_stored_name_does_not_depend_on_the_user(tmp_path: Path) -> None:
    first, second = (
        save_upload(io.BytesIO(b"same"), "../../x.txt", tmp_path, 100) for _ in range(2)
    )
    assert first.storage_key != second.storage_key
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(
        [first.storage_key, second.storage_key]
    )
