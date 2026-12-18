# File Storage Abstraction (M2)

## Design
`backend/app/core/storage.py` defines `StorageBackend` with `LocalFileStorage` as the M2 implementation:
- `save_stream(storage_key, stream, max_bytes)` — streams in 64 KiB chunks to a `.tmp` file, enforces `max_bytes`, computes SHA-256, and atomically replaces the target file.
- `get_local_path(storage_key)` — resolves paths strictly within `PDF_STORAGE_DIR` (`/data/pdfs`), rejecting path traversal with `INVALID_STORAGE_KEY`.
- `delete(storage_key)` — removes stored PDFs on document deletion or upload rollback.

## Security Guarantees
- Files are stored under `/data/pdfs/{user_id}/{document_id}/{version_id}.pdf` on a persistent Docker volume outside any static/frontend directory.
- `storage_key` is never returned in API responses.
- Downloads are served exclusively via `GET /api/v1/documents/{id}/file` after JWT authentication and `user_id` ownership verification.
