import uuid
import zipfile
from datetime import datetime
from io import BytesIO
from pathlib import Path

from docx import Document

from app.core.config import get_settings
from app.core.errors import AppError


def storage_root() -> Path:
    return get_settings().storage_root


def safe_path(relative: str) -> Path:
    """Resolve a DB-stored relative path, refusing anything that escapes the storage root."""
    root = storage_root()
    p = (root / relative).resolve()
    if root != p and root not in p.parents:
        raise AppError(400, "INVALID_PATH", "Invalid file path.")
    return p


def validate_docx_upload(filename: str | None, data: bytes) -> None:
    if not filename or not filename.lower().endswith(".docx"):
        raise AppError(400, "INVALID_FILE_TYPE", "Only .docx templates are accepted.")
    if len(data) == 0:
        raise AppError(400, "EMPTY_FILE", "The uploaded file is empty.")
    if len(data) > get_settings().max_upload_size:
        raise AppError(413, "FILE_TOO_LARGE", "The uploaded file exceeds the maximum allowed size.")
    if not data.startswith(b"PK") or not zipfile.is_zipfile(BytesIO(data)):
        raise AppError(400, "INVALID_FILE_TYPE", "The file is not a valid DOCX document.")
    try:
        with zipfile.ZipFile(BytesIO(data)) as z:
            if "word/document.xml" not in z.namelist():
                raise ValueError("no document.xml")
        Document(BytesIO(data))
    except Exception as exc:
        raise AppError(400, "INVALID_FILE_TYPE", "The file is not a valid DOCX document.") from exc


def save_template(data: bytes) -> str:
    """Store under a server-generated name (the client's file name is never used on disk)."""
    rel = f"templates/{uuid.uuid4().hex}.docx"
    p = safe_path(rel)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return rel


def new_letter_path(now: datetime | None = None) -> str:
    now = now or datetime.now()
    stem = f"generated_letters/{now:%Y}/{now:%m}/{uuid.uuid4().hex}"
    return stem + ".pdf"
