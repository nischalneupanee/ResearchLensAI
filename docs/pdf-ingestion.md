# PDF Ingestion Pipeline (M2)

## Overview
Uploaded PDFs are validated synchronously at the API boundary and processed asynchronously by the Celery `worker` service using PyMuPDF (`fitz`). No LLM or embedding calls are performed in M2.

## Upload Validation
1. **Extension & Filename**: Stripped of path traversal components (`sanitize_filename`); must end in `.pdf`.
2. **MIME Type**: Allows `application/pdf` or `application/x-pdf`.
3. **Magic Signature**: First bytes must match `%PDF-`.
4. **Size Limit**: Streamed in 64 KiB chunks enforcing `MAX_UPLOAD_SIZE_MB` (default `50` MB).
5. **Deduplication**: SHA-256 checksum is computed during streaming; duplicate uploads into the same library return `409 Conflict` (`DUPLICATE_DOCUMENT`).

## Extraction & Scanned PDF Detection
- Uses PyMuPDF (`fitz`) with block-level reading-order reconstruction (`_order_page_blocks`) supporting single-column and two-column layouts.
- Repeated header/footer lines appearing across ≥ 60% of pages (when `page_count >= 3`) are stripped.
- Empty pages are preserved with their 1-indexed `page_number`.
- Encrypted PDFs fail permanently with `PDF_ENCRYPTED`; unreadable files fail with `PDF_CORRUPT`.
- Digital-text density check fails permanently with `PDF_SCANNED_NO_TEXT` if total extracted characters `< MIN_TOTAL_CHARS` (`100`) or multi-page average `< MIN_CHARS_PER_PAGE` (`40`). OCR is not implemented in M2.
- Embedded PDF metadata (`pdf_metadata`) is stored separately from content-inferred `inferred_title` and `inferred_abstract`.
