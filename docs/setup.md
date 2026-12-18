# Installation & Local Development Guide

## Prerequisites

- Docker & Docker Compose (`docker compose version`)
- Python 3.12+ (for local backend test execution outside Docker)
- Node.js 20+ and npm (for local frontend test execution outside Docker)

## 1. Environment Variables

Copy `.env.example` to `.env` and adjust as needed:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `DATABASE_URL` | `postgresql+asyncpg://...` | Async SQLAlchemy URL for FastAPI |
| `DATABASE_SYNC_URL` | `postgresql+psycopg://...` | Sync SQLAlchemy URL for Alembic |
| `REDIS_URL` | `redis://redis:6379/0` | Redis connection URL |
| `JWT_SECRET_KEY` | dev placeholder | Secret used to sign access & refresh JWTs |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | Access token TTL |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` | Refresh token TTL |
| `CHAT_MODEL` | `openai/gpt-4o-mini` | LiteLLM chat model identifier |
| `CHAT_API_KEY` | *(empty)* | Chat provider API key (validated when live AI is invoked) |
| `EMBEDDING_MODEL` | `openai/text-embedding-3-small` | LiteLLM embedding model identifier |
| `EMBEDDING_DIMENSIONS` | `1536` | Embedding vector dimensionality |
| `EMBEDDING_API_KEY` | *(empty)* | Embedding provider API key |

## 2. Running with Docker Compose

```bash
docker compose up --build -d
docker compose ps
```

The backend container automatically runs `alembic upgrade head` on startup before launching Uvicorn. The Celery `worker` container (`celery -A app.worker:celery_app worker -Q ingestion --concurrency=2`) shares the `pdf_data` volume with `backend` and processes uploaded PDFs asynchronously via Redis.

## 3. Database Migrations (Manual)

Inside the running backend container:
```bash
docker compose exec backend alembic upgrade head
```

To inspect migration history:
```bash
docker compose exec backend alembic history
```

## 4. Running Tests

### Backend Tests
```bash
docker compose exec backend pytest -q
```

### Frontend Typecheck & Tests
```bash
cd frontend
npm run typecheck
npm test
```
