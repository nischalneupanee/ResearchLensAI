# Authentication & M1 API Reference

All API v1 endpoints are served under `/api/v1`. Error responses use a consistent envelope:

```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "Human-readable description"
  }
}
```

## Health & Readiness
- `GET /health` — Liveness check (`{"status": "ok"}`).
- `GET /ready` — Verifies PostgreSQL connectivity, `pgvector` extension presence, and Redis `PING`.

## Authentication (`/api/v1/auth`)
- `POST /api/v1/auth/register` — Register a new user (`email`, `password` min 8 chars, optional `full_name`). Returns `201 Created` with `access_token`, `refresh_token`, and `user`.
- `POST /api/v1/auth/login` — Authenticate with `email` and `password`. Returns `200 OK` with tokens and `user`.
- `POST /api/v1/auth/refresh` — Rotate a valid, unrevoked `refresh_token` for a new token pair.
- `POST /api/v1/auth/logout` — Revoke the provided `refresh_token` in Redis.
- `GET /api/v1/auth/me` — Return the authenticated user's profile (`Authorization: Bearer <access_token>`).

## Research Libraries (`/api/v1/libraries`)
All library endpoints require a valid Bearer access token and enforce `user_id == current_user.id`. Accessing another user's library returns `404 Not Found`.

- `GET /api/v1/libraries` — List libraries owned by the current user with `document_count`.
- `POST /api/v1/libraries` — Create a library (`name`, optional `description`). Returns `409 Conflict` on duplicate name per user.
- `GET /api/v1/libraries/{library_id}` — Get a single owned library.
- `PATCH /api/v1/libraries/{library_id}` — Update `name` or `description`.
- `DELETE /api/v1/libraries/{library_id}` — Delete an owned library (`204 No Content`).
- `GET /api/v1/libraries/{library_id}/documents` — List paginated documents in an owned library (`limit`, `offset`).
- `POST /api/v1/libraries/{library_id}/documents` — Upload a PDF into an owned library (`multipart/form-data`, returns `202 Accepted` with `document`, `version`, `job`).

## Documents & Versions (`/api/v1/documents`)
All document endpoints require Bearer auth and enforce `user_id == current_user.id` (returning `404 Not Found` otherwise).

- `GET /api/v1/documents/{document_id}` — Document details, latest version metadata, latest job, and `chunk_count`.
- `GET /api/v1/documents/{document_id}/status` — Processing status (`queued`, `processing`, `completed`, `failed`), `progress_pct`, `page_count`, and error details.
- `GET /api/v1/documents/{document_id}/versions` — List immutable versions for a document.
- `POST /api/v1/documents/{document_id}/versions` — Upload a new PDF version for an existing document (`202 Accepted`).
- `GET /api/v1/documents/{document_id}/chunks` — Paginated extracted chunks (`section_name`, `page_start`, `page_end`, `content`, `token_count`).
- `GET /api/v1/documents/{document_id}/file` — Authenticated PDF download/stream (`application/pdf`).
- `POST /api/v1/documents/{document_id}/retry` — Retry a `failed` document version (`202 Accepted`).
- `DELETE /api/v1/documents/{document_id}` — Delete document, versions, chunks, jobs, and stored PDF files (`204 No Content`).
