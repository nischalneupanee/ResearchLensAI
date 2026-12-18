import re
from pathlib import Path
from fastapi import status
from app.core.errors import AppError

ALLOWED_MIME_TYPES = {"application/pdf", "application/x-pdf"}
PDF_MAGIC_PREFIX = b"%PDF-"


def sanitize_filename(filename: str | None) -> str:
    """Return a safe display filename stripped of any directory traversal components."""
    if not filename:
        return "document.pdf"
    base = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._ -]", "_", base).strip()
    if not cleaned:
        return "document.pdf"
    return cleaned[:255]


def validate_pdf_upload(
    filename: str | None,
    content_type: str | None,
    header_bytes: bytes,
) -> str:
    """Validate extension, MIME type, and %PDF- signature. Returns sanitized filename."""
    safe_name = sanitize_filename(filename)

    if not safe_name.lower().endswith(".pdf"):
        raise AppError(
            code="INVALID_FILE_TYPE",
            message="Only PDF files (.pdf) are supported.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    normalized_mime = (content_type or "").split(";")[0].strip().lower()
    if normalized_mime and normalized_mime not in ALLOWED_MIME_TYPES:
        raise AppError(
            code="INVALID_MIME_TYPE",
            message="Unsupported file MIME type. Expected application/pdf.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if not header_bytes.startswith(PDF_MAGIC_PREFIX):
        raise AppError(
            code="INVALID_PDF_SIGNATURE",
            message="Uploaded file does not have a valid PDF signature.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    return safe_name
