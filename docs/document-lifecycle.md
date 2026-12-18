# Document & Version Lifecycle (M2)

## Entities & Ownership
- `Document`: Logical paper owned by `user_id` inside `library_id`. Holds `current_version_id` pointing to the latest completed `DocumentVersion`.
- `DocumentVersion`: Immutable uploaded PDF record (`version_number`, `sha256_hash`, `storage_key`, `embedding_model`, `embedding_dimensions`, `status`).
- `ProcessingJob`: Tracks Celery task execution (`celery_task_id`, `status`, `progress_pct`, `error_code`, `error_message`, timestamps).

## Status Transitions
`queued` → `processing` → `completed` | `failed`

- **Idempotency**: `process_document_version_sync` acquires a row lock (`SELECT ... FOR UPDATE`) on `DocumentVersion`, returns immediately if `status == "completed"`, and deletes any partial `document_chunks` before inserting new chunks.
- **Permanent vs Transient Failures**: `PermanentPDFError` (`PDF_CORRUPT`, `PDF_ENCRYPTED`, `PDF_SCANNED_NO_TEXT`, `PDF_TOO_MANY_PAGES`) marks the version `failed` without retrying. Unexpected transient errors retry up to 2 times.
- **Manual Retry**: `POST /api/v1/documents/{id}/retry` is permitted only when `latest_version.status == "failed"`.
- **Safe Deletion**: `DELETE /api/v1/documents/{id}` cascades DB deletion (`documents` → `document_versions` → `document_chunks` / `processing_jobs`) and removes all stored PDF files from storage.
