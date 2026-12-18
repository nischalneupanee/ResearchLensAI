# Deployment & Configuration Guide

## Services (`docker-compose.yml`)
- `postgres` (`pgvector/pgvector:pg16`, port `15432:5432`)
- `redis` (`redis:7-alpine`, port `16379:6379`)
- `backend` (FastAPI + Alembic auto-upgrade, port `18000:8000`)
- `worker` (Celery `--concurrency=2 -Q ingestion`)
- `frontend` (React + Vite, port `5173:5173`)

## Required Environment Variables (`.env`)
See `.env.example`:
- `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `DATABASE_URL`, `DATABASE_SYNC_URL`
- `REDIS_URL`
- `JWT_SECRET_KEY` (must be replaced with a strong random secret in production)
- `CHAT_MODEL` (`openai/gpt-4o-mini`), `CHAT_API_KEY`
- `EMBEDDING_MODEL` (`openai/text-embedding-3-small`), `EMBEDDING_DIMENSIONS` (`1536`), `EMBEDDING_API_KEY`
- `RATE_LIMIT_ENABLED` (`true`), `RATE_LIMIT_AUTH_PER_MINUTE` (`30`), `RATE_LIMIT_AI_PER_MINUTE` (`20`)

## Resource Footprint
Measured via `docker stats --no-stream`: total stack footprint is ~440–500 MiB RAM across all 5 containers.
