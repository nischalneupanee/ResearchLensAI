# M1 Architecture Implementation Notes

- **Modular Monolith**: Implemented under `backend/app/modules/{auth,libraries,documents}` with strict separation between `router.py`, `schemas.py`, `service.py`, `repository.py`, and `models.py`.
- **Database & Versioning**: Initial Alembic migration `0001_initial_schema` enables `pgvector` (`CREATE EXTENSION IF NOT EXISTS vector`) and creates `users`, `libraries`, `documents`, and `document_versions`. `DocumentVersion` explicitly records `embedding_model` (`openai/text-embedding-3-small`) and `embedding_dimensions` (`1536`).
- **Provider Configuration**: `backend/app/core/llm.py` separates `get_chat_provider_config()` and `get_embedding_provider_config()`, raising `LLMProviderConfigError` (`503`) only when a live AI feature is invoked without credentials—allowing the application to start and run non-AI workflows cleanly.
- **Deferred Until M2+**: Celery worker container, `document_chunks`, `processing_jobs`, `analysis_runs`, PDF upload endpoints, and AI pipelines are intentionally omitted in M1.
