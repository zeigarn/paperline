from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, File, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from paperline.api.deps import AppSettings, CurrentUser, Db, allow
from paperline.api.errors import ApiError, not_found
from paperline.persistence.audit import audit
from paperline.persistence.models import StoredDocument, User
from paperline.security.files import PDF, RefusedFile, save_upload
from paperline.security.permissions import Permission

router = APIRouter(prefix="/documents", tags=["documents"])


class DocumentOut(BaseModel):
    id: UUID
    filename: str
    media_type: str
    size_bytes: int
    sha256: str
    created_at: datetime


def document_out(document: StoredDocument) -> DocumentOut:
    return DocumentOut(
        id=document.id,
        filename=document.filename,
        media_type=document.media_type,
        size_bytes=document.size_bytes,
        sha256=document.sha256.hex(),
        created_at=document.created_at,
    )


@router.post("", status_code=201)
def upload_document(
    file: Annotated[UploadFile, File(description="A PDF or a UTF-8 text file")],
    db: Db,
    settings: AppSettings,
    user: User = allow(Permission.DOCUMENT_UPLOAD),
) -> DocumentOut:
    try:
        saved = save_upload(
            file.file, file.filename, settings.storage_dir, settings.max_upload_bytes
        )
    except RefusedFile as error:
        status = 413 if error.code == "FILE_TOO_LARGE" else 422
        raise ApiError(status, error.code, error.message) from error
    document = StoredDocument(
        uploaded_by=user.id,
        filename=saved.filename,
        storage_key=saved.storage_key,
        media_type=saved.media_type,
        size_bytes=saved.size_bytes,
        sha256=saved.sha256,
    )
    db.add(document)
    try:
        db.flush()
    except Exception:
        (settings.storage_dir / saved.storage_key).unlink(missing_ok=True)
        raise
    audit(db, user.id, "document.uploaded", "document", document.id, size=saved.size_bytes)
    return document_out(document)


@router.get("/{document_id}")
def get_document(document_id: UUID, db: Db, _: CurrentUser) -> DocumentOut:
    document = db.get(StoredDocument, document_id)
    if document is None:
        raise not_found("This document")
    return document_out(document)


@router.get("/{document_id}/content", response_class=FileResponse)
def get_document_content(
    document_id: UUID, db: Db, settings: AppSettings, _: CurrentUser, inline: bool = False
) -> Any:
    """The original file. Only a PDF can be shown inside the page, everything else is a download."""
    document = db.get(StoredDocument, document_id)
    if document is None or not (path := settings.storage_dir / document.storage_key).is_file():
        raise not_found("This document")
    show = inline and document.media_type == PDF
    return FileResponse(
        path,
        media_type=document.media_type,
        filename=document.filename,
        content_disposition_type="inline" if show else "attachment",
        # Our own pages may show the file in a frame. Nobody else can.
        headers={"Content-Security-Policy": "default-src 'none'; frame-ancestors 'self'"}
        if show
        else None,
    )
