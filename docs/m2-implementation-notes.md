# M2 Implementation Notes

- **Migrations**: Added `0002_pdf_ingestion.py` extending `document_versions` with `error_message`, `pdf_metadata`, `inferred_title`, `inferred_abstract`, `processing_started_at`, `processing_completed_at`, and creating `document_chunks` and `processing_jobs`.
- **Worker**: Added a single Celery `worker` service (`--concurrency=2 -Q ingestion`) in `docker-compose.yml` sharing the `pdf_data` volume with `backend`.
- **Frontend**: Added `pdfjs-dist` canvas-based `PdfViewer` fetching PDF bytes with the user's Bearer token, upload progress bar, status polling for active jobs, and `DocumentDetailPage`.
- **Deferred to M3+**: Embeddings, `pgvector` HNSW/GIN search indexes, RAG Q&A, paper extraction LLM calls, comparisons, and literature synthesis.
