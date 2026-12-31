"""Finds stored files that belong to no document in the database, and documents without a file.

A file is written before its row is committed. If the database is lost in this moment, the file
stays without an owner. That loses no data, but it is a document that nobody can see or delete.
"""

import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from paperline.persistence.models import StoredDocument

# Only names that `save_upload` gives. Everything else in the folder belongs to somebody else.
_OURS = re.compile(r"[0-9a-f]{32}(\.part)?")
SHORTEST_AGE_HOURS = 1.0


@dataclass
class StorageReport:
    orphans: list[Path] = field(default_factory=list)
    # Without an owner too, but so new that the upload can still be running.
    recent: int = 0
    unknown: int = 0
    lost: list[str] = field(default_factory=list)


def check_storage(session: Session, folder: Path, older_than_hours: float) -> StorageReport:
    """Reads only. The age protects an upload that is not committed yet."""
    if older_than_hours < SHORTEST_AGE_HOURS:
        raise ValueError(f"Files must be at least {SHORTEST_AGE_HOURS:g} hour old.")
    report = StorageReport()
    if not folder.is_dir():
        # A wrong path would look like an empty storage, and every document like a lost one.
        raise ValueError(f"There is no folder {folder}.")
    # The folder first: a file that is added after this moment is not in the list.
    files = [path for path in folder.iterdir() if path.is_file() and not path.is_symlink()]
    known = {key: str(id_) for id_, key in session.execute(
        select(StoredDocument.id, StoredDocument.storage_key)
    )}  # fmt: skip
    limit = time.time() - older_than_hours * 3600
    for path in sorted(files):
        if not _OURS.fullmatch(path.name):
            report.unknown += 1
        elif path.name not in known:
            if path.stat().st_mtime < limit:
                report.orphans.append(path)
            else:
                report.recent += 1
    names = {path.name for path in files}
    # Asked again, because a document can have been added since the folder was read.
    report.lost = [
        id_ for key, id_ in known.items() if key not in names and not _exists(folder, key)
    ]
    return report


def _exists(folder: Path, key: str) -> bool:
    return (folder / key).is_file()


def delete_orphans(session: Session, report: StorageReport) -> int:
    """Deletes the files of a report. Each one is looked up once more right before."""
    deleted = 0
    for path in report.orphans:
        owner = select(StoredDocument.id).where(StoredDocument.storage_key == path.name)
        if session.scalar(owner) is None:
            path.unlink(missing_ok=True)
            deleted += 1
    return deleted
