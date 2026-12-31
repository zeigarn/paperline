import io
import os
import time
from pathlib import Path

import pytest

from paperline.maintenance import check_storage, delete_orphans
from paperline.persistence.database import SessionFactory
from paperline.persistence.models import StoredDocument
from paperline.security.files import save_upload
from tests.engine_support import add_user

pytestmark = pytest.mark.integration


def store(folder: Path, *, hours_ago: float = 48) -> str:
    saved = save_upload(io.BytesIO(b"a text"), "a.txt", folder, 1000)
    age(folder / saved.storage_key, hours_ago)
    return saved.storage_key


def age(path: Path, hours: float) -> None:
    at = time.time() - hours * 3600
    os.utime(path, (at, at))


def add_row(factory: SessionFactory, key: str) -> None:
    user = add_user(factory)
    with factory.begin() as session:
        session.add(StoredDocument(
            uploaded_by=user, filename="a.txt", storage_key=key, media_type="text/plain",
            size_bytes=6, sha256=b"x",
        ))  # fmt: skip


def test_only_old_files_without_a_document_are_deleted(
    session_factory: SessionFactory, tmp_path: Path
) -> None:
    owned, orphan, recent = store(tmp_path), store(tmp_path), store(tmp_path, hours_ago=0)
    add_row(session_factory, owned)
    half = tmp_path / f"{orphan[::-1]}.part"
    foreign = tmp_path / "notes.txt"
    for path in (half, foreign):
        path.write_text("x")
        age(path, 48)
    with session_factory() as session:
        report = check_storage(session, tmp_path, 24)
        assert {path.name for path in report.orphans} == {orphan, half.name}
        assert (report.recent, report.unknown, report.lost) == (1, 1, [])
        assert len(list(tmp_path.iterdir())) == 5  # looking changes nothing
        assert delete_orphans(session, report) == 2
    assert {path.name for path in tmp_path.iterdir()} == {owned, recent, "notes.txt"}


def test_a_document_that_appears_meanwhile_is_kept(
    session_factory: SessionFactory, tmp_path: Path
) -> None:
    key = store(tmp_path)
    with session_factory() as session:
        report = check_storage(session, tmp_path, 24)
    add_row(session_factory, key)
    with session_factory() as session:
        assert delete_orphans(session, report) == 0
    assert (tmp_path / key).exists()


def test_a_document_without_its_file_is_reported(
    session_factory: SessionFactory, tmp_path: Path
) -> None:
    add_row(session_factory, "0" * 32)
    with session_factory() as session:
        assert len(check_storage(session, tmp_path, 24).lost) == 1


def test_a_wrong_folder_and_a_short_age_are_refused(
    session_factory: SessionFactory, tmp_path: Path
) -> None:
    with session_factory() as session:
        with pytest.raises(ValueError, match="no folder"):
            check_storage(session, tmp_path / "missing", 24)
        with pytest.raises(ValueError, match="at least 1 hour"):
            check_storage(session, tmp_path, 0)
