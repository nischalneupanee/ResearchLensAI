# ResearchLens AI

ResearchLens AI is an academic research paper intelligence platform that helps students and researchers organize uploaded PDFs, ask evidence-grounded questions with verifiable page-level citations, compare multiple papers across standardized criteria, and draft auditable literature reviews.

## Core Capabilities

- **Authentication & Multi-Tenant Ownership**: Argon2id password hashing, JWT access/refresh tokens with Redis-backed rotation and logout revocation, and strict per-user ownership enforcement across all resources.
- **Research Libraries & PDF Ingestion**: Validated PDF uploads (extension, MIME, `%PDF-` signature, 50 MB streaming cap, SHA-256 deduplication), immutable document versioning, Celery + Redis background processing, PyMuPDF layout-aware text/metadata extraction, scanned-PDF detection (`PDF_SCANNED_NO_TEXT`), and section-aware, page-indexed chunking.
- **Hybrid Retrieval & Evidence-Grounded Q&A**: Single-store PostgreSQL 16 + `pgvector` (1536-dim HNSW cosine similarity) combined with `tsvector` full-text search via Reciprocal Rank Fusion (`k=60`). Answers separate *Source-Supported Findings* from *AI Interpretation*, validate citations and lexical quote presence deterministically, and abstain when evidence is insufficient.
- **Multi-Paper Comparison**: LangGraph workflow comparing 2–5 processed papers across 13 standardized research dimensions (`Reported in source`, `Partially reported`, `Not reported`, `Conflicting information across source passages`, `Unable to determine from the supplied text`) with cross-paper synthesis and page-level provenance.
- **Literature Review Studio**: Staged LangGraph workflow (source selection → hybrid evidence collection → editable outline → section-by-section drafting and inline editing → deterministic grounding audit → Markdown & DOCX export).
- **Interactive PDF Workspace**: React + TypeScript + PDF.js viewer with clickable `[Paper, p. X]` citations that navigate directly to the cited source page.

## Technology Stack

- **Backend**: Python 3.13, FastAPI, SQLAlchemy 2.x, Alembic, Pydantic v2, PyMuPDF, Celery, `python-docx`, `structlog`
- **Database & Cache**: PostgreSQL 16 + `pgvector` (HNSW + GIN `tsvector`), Redis 7
- **AI Orchestration**: LiteLLM (`openai/gpt-4o-mini` chat, `openai/text-embedding-3-small` 1536-dim embeddings), LangGraph (selective multi-step workflows)
- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, `pdfjs-dist`
- **Testing & Infrastructure**: Pytest, Vitest, React Testing Library, Docker Compose

## Quick Start (Docker Compose)

1. **Configure environment**:
   ```bash
   cp .env.example .env
   ```
   Set a strong `JWT_SECRET_KEY`, and add `CHAT_API_KEY` and `EMBEDDING_API_KEY` to enable live AI features. (Non-AI features—authentication, libraries, PDF upload/extraction, chunking, and PDF preview—work without API keys.)

2. **Start all services**:
   ```bash
   docker compose up --build -d --wait
   ```
   The backend automatically runs `alembic upgrade head` on startup.

3. **Populate sample data (optional)**:
   ```bash
   docker compose exec -T -e PYTHONPATH=/app backend python scripts/seed_demo.py
   ```
   Creates a ready-to-explore demo workspace (`demo@researchlens.ai` / `ResearchLens2026!`) with 3 processed sample PDFs, a 13-dimension paper comparison, and an audited literature review.

4. **Access the application**:
   - Frontend: `http://localhost:5173`
   - Backend OpenAPI Docs: `http://localhost:18000/docs`
   - Readiness check: `http://localhost:18000/ready`

## Screenshots

| Dashboard | Paper Workspace & PDF Viewer |
| :---: | :---: |
| ![Dashboard](docs/screenshots/02-dashboard.png) | ![Document Workspace](docs/screenshots/04-document-workspace.png) |

| Multi-Paper Comparison Matrix | Literature Review Studio |
| :---: | :---: |
| ![Comparison Matrix](docs/screenshots/05-comparison-matrix.png) | ![Literature Review Studio](docs/screenshots/06-literature-review-studio.png) |

## Verification & Testing

- **Backend unit & mocked integration tests** (runs offline against PostgreSQL + Redis):
  ```bash
  docker compose exec -T -e TEST_DATABASE_URL=postgresql+asyncpg://researchlens:researchlens@postgres:5432/researchlens_test backend pytest -v
  ```
- **Frontend typecheck, unit tests, and production build**:
  ```bash
  docker compose exec -T frontend sh -c "npm run typecheck && npm test && npm run build"
  ```
- **Optional live provider smoke test** (requires `CHAT_API_KEY` and `EMBEDDING_API_KEY`):
  ```bash
  docker compose exec -T -e RUN_LIVE_LLM_EVAL=1 backend pytest tests/integration/test_m3_live_smoke.py -v
  ```

## Evaluation & Known Limitations

- **Offline vs. Live Evaluation**: Automated tests and offline evaluation scripts (`backend/app/modules/evaluation/run_m3_eval.py`, `run_m4_eval.py`) verify PostgreSQL hybrid retrieval, deterministic citation/quote checks, grounding audits, and abstention logic without calling paid APIs. Live OpenAI provider evaluation (`openai/text-embedding-3-small` and `openai/gpt-4o-mini`) remains pending until real API credentials are supplied.
- **Deterministic Validation Scope**: Citation and quote validation verifies chunk existence, document/version ownership, page bounds, and lexical quote presence; it does not prove semantic entailment.
- **Digital-Text PDFs Only**: Scanned image-only PDFs are detected and rejected with `PDF_SCANNED_NO_TEXT` (OCR is not included).

## Documentation

- [System Architecture](docs/architecture.md)
- [Database Design](docs/database-design.md)
- [Security Review](docs/security-review.md)
- [Deployment & Configuration](docs/deployment-and-configuration.md)
- [API & Authentication Reference](docs/api-auth.md)
- [Evaluation Results](docs/m5-evaluation-results.md)
- [Demonstration Guide](docs/recruiter-demo-guide.md)

## License

Licensed under the [MIT License](LICENSE).
