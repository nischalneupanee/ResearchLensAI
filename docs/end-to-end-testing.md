# End-to-End Testing Summary (M5)

## 1. Automated Backend Suite (`pytest`)
- **Command**: `docker compose exec -T -e TEST_DATABASE_URL=postgresql+asyncpg://researchlens:researchlens@postgres:5432/researchlens_test backend pytest -v`
- **Result**: **26 passed, 1 skipped** (`test_live_provider_smoke` skipped when `RUN_LIVE_LLM_EVAL != 1`).
- **Coverage**:
  - Auth token expiry, type confusion, rotation reuse, and logout revocation.
  - Full 24-endpoint cross-user IDOR/BOLA matrix.
  - Redis rate limiting (`429`) and missing-credential handling.
  - PDF validation, two-column extraction, scanned-PDF rejection, idempotent Celery ingestion, retry, and file cleanup.
  - Embedding idempotency, hybrid `pgvector` + `tsvector` RRF retrieval, deterministic citation/quote validation, and abstention.
  - LangGraph comparison & literature review workflows, grounding audit, and Markdown/DOCX exports.

## 2. Automated Frontend Suite (`tsc`, `vitest`, `vite build`)
- **Command**: `docker compose exec -T frontend sh -c "npm run typecheck && npm test && npm run build"`
- **Result**: `tsc --noEmit` passed (`0` errors), Vitest **5 passed** (1 file), Vite production build succeeded (`1.81s`).

## 3. Live Stack & Browser Verification
- **Live Docker Stack E2E**: Verified directly against the running `postgres`, `redis`, `backend`, `worker`, and `frontend` containers (`LIVE_STACK_E2E_PASSED=true`, `FRONTEND_SERVING=true`), exercising registration, `/auth/me`, library creation, PDF upload, real Celery worker completion, chunk creation, PDF download, deletion, and logout/refresh revocation.
- **Headless Chrome UI Verification**: Verified live rendering at `http://localhost:5173` via headless Google Chrome CDP (`1440x900`) logged in as `demo@researchlens.ai`, capturing genuine screenshots in `docs/screenshots/` (`01-login.png` through `06-literature-review-studio.png`) including PDF.js canvas rendering, the 13-dimension comparison matrix, and the audited literature review studio.
