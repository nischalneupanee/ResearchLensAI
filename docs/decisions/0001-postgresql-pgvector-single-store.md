# ADR 0001: PostgreSQL + pgvector as Single Operational & Vector Store

- **Status**: Accepted
- **Date**: 2026-12-18

## Context
ResearchLens AI requires relational storage for users, libraries, document versions, jobs, and analysis runs, alongside dense vector similarity search and keyword full-text search for hybrid RAG.

## Decision
Use **PostgreSQL 16 with `pgvector`** (HNSW cosine index) and native `tsvector` (GIN index) as the single database for both relational state and hybrid retrieval.

## Consequences
- **Positive**: Enforces `user_id` and `document_version_id` ownership filters atomically in SQL within the same transaction as vector/FTS retrieval, preventing cross-tenant leakage and sync drift between separate databases.
- **Positive**: Reduces Docker Compose operational footprint (no Qdrant/Milvus/Elasticsearch containers).
- **Trade-off**: Embedding dimension is fixed per vector column migration; changing embedding models requires re-indexing chunks.
