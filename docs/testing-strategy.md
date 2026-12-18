# Testing Strategy & Token Efficiency — ResearchLens AI

## 1. Guiding Principles

1. **Scope tests to the change**: Run focused unit tests after localized edits, integration tests when API/DB/module boundaries change, and full regression + E2E suites only at milestone boundaries or release acceptance.
2. **Never re-run unchanged suites blindly**: Avoid redundant full-suite or Playwright runs when no relevant code changed.
3. **Deterministic mocks for unit/integration**: Mock `LiteLLM` calls in unit and API integration tests so tests are fast, deterministic, and consume zero LLM tokens. Reserve live LLM calls for the scheduled/milestone evaluation suite.
4. **Honest reporting**: Every reported test result must reflect an actual execution after the final edit, stating exact scope and any mocked dependencies.

---

## 2. Test Layers

- **Unit Tests (`backend/tests/unit/`, `frontend/src/**/*.test.ts`)**: Pure logic — chunker offsets, section detection, RRF fusion math, citation verifier, Pydantic schema validation, UI component rendering. No DB, no Docker, no network.
- **Integration Tests (`backend/tests/integration/`)**: FastAPI `TestClient` / `httpx.AsyncClient` against a test PostgreSQL (`pgvector`) database with transactional rollback or isolated test schema, plus Celery eager-mode (`task_always_eager=True`) for ingestion/workflow boundary checks. LiteLLM is mocked.
- **E2E Browser Tests (`e2e/tests/` via Playwright)**: Runs against the live Docker Compose stack (with a deterministic mock LLM provider or test API key) **only** at milestone acceptance / release gates.
- **AI Evaluation Suite (`evals/`)**: Measures real Recall@K, extraction accuracy, citation validity, and faithfulness on `dataset_v1`.

---

## 3. Module Test Matrix

| Module / Area | Unit Tests (Per Edit) | Integration Tests (Boundary Change) | E2E / Release Acceptance |
| :--- | :--- | :--- | :--- |
| **`auth`** | Password hashing, JWT sign/verify, expiry | Register, login, refresh, `401`/`403` guards | Login & protected route redirect |
| **`libraries` & `documents`** | PDF magic-byte & size validators, SHA-256 helper | CRUD + upload `202`, cross-user `404` isolation | Upload PDF via drag-and-drop, view list |
| **`ingestion`** | Section detector, token chunker, page bounds, scanned-PDF gate | Celery eager task -> PyMuPDF -> `DocumentChunk` DB rows | Upload paper -> wait for `Ready` badge |
| **`retrieval`** | RRF score fusion, threshold sufficiency gate | SQL `pgvector` + `tsvector` hybrid query + `user_id` filter | — (covered via Q&A E2E) |
| **`extraction`** | Pydantic `PaperExtraction` schema, citation bound check | Extraction pipeline with mocked LiteLLM -> DB persistence | Open Paper Workspace -> inspect extracted fields |
| **`qa`** | Prompt builder, `<source_chunk>` escaping, citation stripper | `POST /qa` -> hybrid search -> mocked LLM -> verified citations | Ask question -> click citation -> PDF jumps to page |
| **`comparison`** | Matrix schema & `not_reported` preservation | LangGraph comparison state + repair branch -> DB | Select 2 papers -> run comparison -> view matrix |
| **`synthesis`** | Markdown exporter, inline citation parser/auditor | LangGraph synthesis graph -> grounding summary -> DB | Generate literature review -> export Markdown |
| **`frontend` UI** | Component tests (Vitest + Testing Library) for key views | API client type/contract checks | Full Playwright user journeys (5–7 smoke specs) |

---

## 4. Execution Commands (Planned)

- **Localized backend unit**: `pytest backend/tests/unit/test_<module>.py -q`
- **Backend integration**: `pytest backend/tests/integration/ -q`
- **Frontend unit/typecheck**: `npm --prefix frontend run typecheck && npm --prefix frontend test`
- **Release Acceptance Gate**: `docker compose up -d && pytest backend/tests/ && npx playwright test`
