# Security Review — ResearchLens AI (M5)

## 1. Authentication & Session Security
- **Password Hashing**: Argon2id via `pwdlib[argon2]`; passwords are never logged or returned in API responses.
- **JWT Validation**: Separate `type` claims (`"access"` vs `"refresh"`), signature + `exp` enforcement (`HS256`), and rejection of expired, malformed, or cross-type tokens (`401`).
- **Refresh Rotation & Revocation**: `/api/v1/auth/refresh` revokes the used refresh `jti` in Redis; `/api/v1/auth/logout` revokes the active refresh `jti`. Reuse of rotated/revoked refresh tokens returns `401`.
- **Frontend Session Resilience**: `frontend/src/api/client.ts` performs single-flight refresh retry on `401` before failing.

## 2. Authorization & Multi-Tenant Ownership (IDOR/BOLA)
All 24 tested nested endpoints across libraries, documents, versions, PDF downloads, chunks, embedding status/retry/re-embed, Q&A threads/runs, comparisons, and literature reviews (including Markdown/DOCX exports) enforce `user_id == current_user.id` in deterministic backend code and return `404 Not Found` on cross-user access attempts (`test_complete_idor_ownership_matrix_across_all_resources`).

## 3. File & API Security
- Extension (`.pdf`), MIME (`application/pdf`), `%PDF-` magic signature, filename sanitization, and streaming size limits (`MAX_UPLOAD_SIZE_MB=50`) are enforced before persistence.
- `LocalFileStorage` enforces `target.is_relative_to(base_dir)` preventing path traversal (`INVALID_STORAGE_KEY`).
- Exported Markdown/DOCX filenames are sanitized (`re.sub(r"[^A-Za-z0-9._-]", "_", ...)`).
- Redis-backed fixed-window rate limiting (`backend/app/core/rate_limit.py`) protects `/auth/login`, `/auth/register`, `/qa/ask`, `/comparisons`, and `/literature-reviews` (`429 RATE_LIMIT_EXCEEDED`).

## 4. Prompt-Injection Resistance
- All retrieved PDF text is wrapped in `<source_chunk>` XML delimiters with HTML escaping; system prompts (`qa_v2`, `comp_v1`, `lit_v1`) treat chunk text strictly as untrusted data.
- Ownership, document/version scoping, and citation validation execute deterministically outside the LLM.
