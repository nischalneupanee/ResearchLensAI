# Embedding Pipeline (M3)

## Configuration
- **Provider / Model**: `openai/text-embedding-3-small` (`EMBEDDING_MODEL`)
- **Dimensions**: `1536` (`EMBEDDING_DIMENSIONS`)
- **Batch Size**: `64` (`EMBEDDING_BATCH_SIZE`)
- Credentials (`EMBEDDING_API_KEY`) are validated at invocation time via `get_embedding_provider_config()`, so missing keys do not block application startup.

## Idempotency & Persistence
- `DocumentChunk` stores `content_sha256`, `embedding` (`VECTOR(1536)`), `embedding_model`, `embedding_status` (`pending | embedded | failed`), `embedding_error`, and `embedded_at`.
- `embed_document_version_sync` acquires a `SELECT ... FOR UPDATE` lock on `DocumentVersion`, skips chunks whose `embedding_status == 'embedded'`, `embedding_model == provider.model`, `content_sha256` matches, and `embedding IS NOT NULL`.
- Returned vector counts and dimensions (`1536`) are validated before committing. Fake embeddings are never generated.
- Automatic embedding runs via Celery (`embed_document_version_task`) after PDF text extraction when `EMBEDDING_API_KEY` is configured.
- Explicit re-embedding (`POST /api/v1/documents/{id}/embeddings/reembed`) supports future model/dimension migrations with `force=True`.
