# ADR 0003: Defer Reranking and Make Langfuse Optional

- **Status**: Accepted
- **Date**: 2026-12-18

## Context
The development host has 14 GiB total RAM (~4.3 GiB currently free). Bundling a local PyTorch cross-encoder reranker and a self-hosted Langfuse stack (ClickHouse, MinIO, Redis, worker) in Docker Compose would risk memory exhaustion and add significant MVP complexity.

## Decision
1. **Defer Reranking**: Start with Hybrid Retrieval (`pgvector` cosine + PostgreSQL `tsvector` merged via Reciprocal Rank Fusion). Add a reranker only if `evals/dataset_v1` shows Recall@10 < 0.85.
2. **Optional Langfuse**: Persist core AI telemetry (`AnalysisRun`, tokens, latency, status) in PostgreSQL. Emit Langfuse traces only when `LANGFUSE_ENABLED=true` with external credentials.

## Consequences
- **Positive**: Keeps local Docker Compose lightweight, fast to boot, and well within host memory limits while preserving a clean upgrade path.
