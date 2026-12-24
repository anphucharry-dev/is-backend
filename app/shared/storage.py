"""Uploaded files (documents, later label photos and evidence) are kept on local disk for the demo.
The DB stores only file_url. Files are private (YC-09): GET /documents/{document_id}/file serves them
after an ownership / permission check, through resolve() below."""

import uuid
from dataclasses import dataclass
from pathlib import Path

from fastapi import UploadFile

from app.core import clock
from app.core.config import get_settings
from app.core.errors import Invalid, NotFound

ALLOWED = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


@dataclass(frozen=True)
class IncomingFile:
    content: bytes
    content_type: str
    filename: str


def read_uploads(files: list[UploadFile] | None) -> list[IncomingFile]:
    settings = get_settings()
    result = []
    for f in files or []:
        content = f.file.read()
        ctype = (f.content_type or "").split(";")[0].strip().lower()
        if ctype not in ALLOWED:
            raise Invalid("BAD_FILE_TYPE", "Chỉ nhận tệp PDF, JPG, PNG hoặc WEBP.", {"filename": f.filename})
        if len(content) == 0 or len(content) > settings.max_upload_bytes:
            raise Invalid("BAD_FILE_SIZE", f"Tệp rỗng hoặc lớn hơn {settings.max_upload_bytes // 2**20} MB.", {"filename": f.filename, "max_bytes": settings.max_upload_bytes})
        result.append(IncomingFile(content=content, content_type=ctype, filename=f.filename or ""))
    return result


def save(file: IncomingFile, folder: str) -> str:
    """Write the file under UPLOAD_DIR/<folder>/<yyyy>/<mm>/ and return its file_url."""
    now = clock.now()
    rel = Path(folder) / f"{now:%Y}" / f"{now:%m}" / f"{uuid.uuid4().hex}{ALLOWED[file.content_type]}"
    target = get_settings().upload_dir / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(file.content)
    return "/files/" + rel.as_posix()


_URL_PREFIX = "/files/"
_MEDIA_BY_SUFFIX = {suffix: media for media, suffix in ALLOWED.items()}


IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp")


def require_image(file: IncomingFile) -> None:
    """Label photos are images only (no PDF)."""
    if file.content_type not in IMAGE_TYPES:
        raise Invalid("BAD_FILE_TYPE", "Ảnh nhãn chỉ nhận JPG, PNG hoặc WEBP.", {"filename": file.filename})


def resolve(file_url: str) -> tuple[Path, str]:
    """The stored file behind a file_url, and its media type. Refuses anything that would leave
    UPLOAD_DIR (.., absolute paths, drive letters, backslashes) or is not an allowed file type."""
    missing = NotFound("FILE_NOT_FOUND", "Không tìm thấy tệp.")
    if not file_url.startswith(_URL_PREFIX):
        raise missing
    rel = file_url[len(_URL_PREFIX):]
    if not rel or "\\" in rel or ":" in rel or rel.startswith("/"):
        raise missing
    root = get_settings().upload_dir.resolve()
    target = (root / rel).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise missing
    media_type = _MEDIA_BY_SUFFIX.get(target.suffix.lower())
    if media_type is None:
        raise missing
    return target, media_type
