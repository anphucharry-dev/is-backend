"""Download of an uploaded document file (UC01). Files are private (YC-09): only the seller who
owns the document, or staff holding DOCUMENT_CHECK, may read them. Staff downloads are audited."""

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import VALIDATION, NotFound, error_responses
from app.core.security import AccountKind
from app.models import Document, Seller, Staff
from app.modules.auth.deps import account_of
from app.shared import storage
from app.shared.audit import Actor, record
from app.shared.permissions import require_permission

router = APIRouter(tags=["documents (UC01)"])

_FILE_CONTENT = {"content": {t: {"schema": {"type": "string", "format": "binary"}} for t in storage.ALLOWED},
                 "description": "Nội dung tệp; Content-Type đúng loại tệp đã nộp."}


@router.get("/documents/{document_id}/file", response_class=Response,
            responses={200: _FILE_CONTENT, **error_responses(
                "NOT_AUTHENTICATED", "INVALID_TOKEN", "WRONG_ACCOUNT_KIND", "ACCOUNT_INACTIVE", "PERMISSION_DENIED",
                "DOCUMENT_NOT_FOUND", "FILE_NOT_FOUND", VALIDATION)})
def download(document_id: int,
             account: tuple[AccountKind, Seller | Staff] = Depends(account_of(AccountKind.SELLER, AccountKind.STAFF)),
             session: Session = Depends(get_session, scope="function")):
    kind, who = account
    if kind is AccountKind.STAFF:
        require_permission(session, who.staff_id, "DOCUMENT_CHECK")
    document = session.get(Document, document_id)
    # Another seller's document looks like a missing one: its existence is not revealed.
    if document is None or (kind is AccountKind.SELLER and document.seller_id != who.seller_id):
        raise NotFound("DOCUMENT_NOT_FOUND", "Không tìm thấy giấy tờ.")
    path, media_type = storage.resolve(document.file_url)
    if kind is AccountKind.STAFF:
        record(session, Actor.staff(who.staff_id), "DOCUMENT", document_id, "DOWNLOAD_FILE",
               new={"file_url": document.file_url, "seller_id": document.seller_id})
    return FileResponse(path, media_type=media_type, filename=f"document-{document_id}{path.suffix}",
                        content_disposition_type="inline",
                        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})
