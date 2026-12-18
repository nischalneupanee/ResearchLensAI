# Hybrid Retrieval (M3)

## Architecture
`HybridRetriever` (`backend/app/modules/retrieval/service.py`) executes hybrid retrieval directly inside PostgreSQL 16 + `pgvector`:

1. **Ownership & Scope Resolution**: Resolves `completed` `DocumentVersion` IDs owned by `user_id` within the target `library_id` (and optional `document_ids[]`).
2. **Dense Vector Search**: Cosine similarity (`1 - (embedding <=> query_vec)`) over HNSW-indexed `document_chunks.embedding` filtered by `user_id`, `document_version_id`, `embedding_status = 'embedded'`, and `embedding_model`.
3. **Full-Text Search**: PostgreSQL `websearch_to_tsquery('english', query)` ranked by `ts_rank_cd` over GIN-indexed `search_tsv`.
4. **Relevance Thresholds**: Filters out weak hits below `RETRIEVAL_MIN_DENSE_SIMILARITY` (`0.20`) and `RETRIEVAL_MIN_LEXICAL_RANK` (`0.01`) rather than padding fixed result counts.
5. **Reciprocal Rank Fusion (RRF)**: Merges surviving dense (top 20) and lexical (top 20) lists with `k = 60` (`RETRIEVAL_RRF_K`) into top `8` (`RETRIEVAL_FINAL_TOP_K`) passages.

Cross-encoder reranking is intentionally deferred until live-embedding evaluations justify its latency and memory cost.
