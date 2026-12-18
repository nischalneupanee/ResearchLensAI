# Implementation Plan & Product Design — ResearchLens AI

## 1. Proposed Repository Structure

```text
ResearchLensAI/
├── docs/                           # Architecture, PRD, DB, AI, Eval, Security, ADRs
│   └── decisions/
├── backend/
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── alembic/versions/
│   ├── app/
│   │   ├── main.py                 # FastAPI app factory & middleware
│   │   ├── core/                   # Config, DB session, security, logging, storage
│   │   ├── modules/
│   │   │   ├── auth/
│   │   │   ├── libraries/
│   │   │   ├── documents/
│   │   │   ├── ingestion/          # PyMuPDF extractor, section chunker, Celery tasks
│   │   │   ├── retrieval/          # Hybrid pgvector + tsvector RRF search
│   │   │   ├── extraction/         # Structured paper extraction
│   │   │   ├── qa/                 # Grounded Q&A + citation verifier
│   │   │   ├── comparison/         # LangGraph multi-paper comparison
│   │   │   ├── synthesis/          # LangGraph literature review draft
│   │   │   └── evaluation/         # Eval runner & metrics
│   │   └── worker.py               # Celery app entrypoint
│   └── tests/
│       ├── unit/
│       └── integration/
├── frontend/
│   ├── package.json
│   ├── vite.config.ts
│   └── src/
│       ├── api/                    # Typed API client & React Query hooks
│       ├── components/             # Design system primitives (shadcn/ui) & PDF viewer
│       ├── features/
│       │   ├── auth/
│       │   ├── libraries/
│       │   ├── paper-workspace/    # Split PDF + Extraction + Q&A
│       │   ├── comparison/
│       │   ├── literature-review/
│       │   └── evaluation/
│       └── routes/
├── evals/
│   └── dataset_v1/                 # Curated PDFs, ground truth JSONs, runner configs
├── e2e/                            # Playwright release acceptance suite
├── docker-compose.yml
└── .env.example
```

---

## 2. UI & Product Identity

- **Product Identity**: Clean, editorial-academic aesthetic (deep slate/ink typography, crisp paper-white surfaces, muted indigo primary accent, semantic emerald/amber/rose badges for grounding status).
- **Design System**: Tailwind CSS + `shadcn/ui` (Radix UI) + `lucide-react` + `react-pdf` (PDF.js).
- **Core Screens**:
  1. **Research Library (`/libraries/:id`)**: Paper table/cards with status badges (`Queued`, `Processing`, `Ready`, `Failed`), metadata tags (Year, Venue), drag-and-drop PDF uploader, and multi-select toolbar ("Compare Selected", "Draft Literature Review").
  2. **Paper Workspace (`/papers/:id`)**: Split-pane layout — Left: interactive PDF viewer with page navigation; Right: tabbed inspector (*Structured Extraction*, *Grounded Q&A*, *Document Info*). Clicking any `[p. X]` citation badge scrolls the PDF viewer to page `X`.
  3. **Comparison Matrix (`/libraries/:id/compare`)**: Structured table (criteria as rows, papers as columns) with expandable evidence popovers and explicit `Not reported` pills.
  4. **Literature Review Studio (`/libraries/:id/reviews/:reviewId`)**: Topic/paper configurator, live job progress, section-by-section draft viewer with clickable citations, Grounding Audit banner (`X/Y citations verified`), and Markdown export.
  5. **Evaluation & System Status (`/evaluation`)**: Displays actual `EvaluationRecord` runs (Recall@K, citation validity, faithfulness) and job queue health.

---

## 3. Prioritized Milestone Breakdown

| Milestone | Scope | Key Verification Gate |
| :--- | :--- | :--- |
| **M1: Foundation & Infra** | Repo scaffold, Docker Compose (`pgvector/pgvector:pg16`, Redis, FastAPI, Celery, Vite), `structlog`, Alembic initial schema, `auth` module. | `docker compose up` healthy; auth unit + integration tests pass. |
| **M2: Libraries, Upload & Ingestion** | `libraries` & `documents` CRUD, PDF validation, local storage, Celery + PyMuPDF extraction, section-aware chunking, LiteLLM batch embeddings. | Upload real PDFs -> chunks in `pgvector` with accurate `page_start`/`page_end`; cross-user isolation tests pass. |
| **M3: Hybrid Retrieval, Extraction & Grounded Q&A** | Hybrid RRF search, `PaperExtraction` pipeline, Q&A pipeline with citation verifier & abstention gate, Paper Workspace UI + PDF.js jump-to-page. | Unit + integration tests pass; clickable citations jump to exact PDF pages. |
| **M4: Multi-Paper Comparison & Literature Synthesis** | LangGraph comparison & literature review workflows, Comparison Matrix UI, Literature Review Studio UI + Markdown export. | LangGraph state/repair tests pass; end-to-end comparison & review export verified. |
| **M5: Evaluation Suite, Hardening & Release Gate** | `evals/dataset_v1` execution, real metric persistence in `evaluation_records`, prompt-injection tests, Playwright E2E smoke suite, final docs sync. | Actual eval metrics recorded; full unit + integration + Playwright suite passes. |

---

## 4. Major Technical Risks & Mitigations

1. **Two-Column / Complex Academic PDF Layouts**: PyMuPDF raw text order can interleave columns if not sorted by blocks. *Mitigation*: Use PyMuPDF `get_text("blocks", sort=True)` / column-aware reading order and validate on two-column papers in `evals/dataset_v1`.
2. **Embedding Dimension Lock-in**: Changing embedding models alters vector dimensions (`1536` vs `768` vs `3072`). *Mitigation*: Record `embedding_model` on `DocumentVersion`, configure dimension consistently before initial migration, and document re-indexing procedure on model change.
3. **LLM Latency & Cost on Multi-Paper Workflows**: Comparing 6 papers or drafting 6 sections can hit rate limits. *Mitigation*: Run in Celery `analysis` queue with bounded concurrency, per-call timeouts, and `AnalysisRun` token tracking.
4. **Local Resource Constraints (14 GiB RAM)**: Running heavy local ML models (rerankers, local LLMs) alongside Docker stack risks OOM. *Mitigation*: Use API-based LiteLLM models by default and defer cross-encoder reranking until evals prove it necessary.

---

## 5. Assumptions Requiring User Approval

1. **LLM & Embedding Provider**: Assumes access to an external API key via LiteLLM (e.g., Gemini, OpenAI, or Anthropic) for chat and embeddings rather than running large local models on the 14 GiB host.
2. **Digital Text PDFs Only for MVP**: Scanned image-only PDFs are rejected with `PDF_SCANNED_NO_TEXT` (no OCR engine in MVP).
3. **Single-User / Private Workspace Model**: No team sharing or public link sharing in MVP.
4. **Storage**: Local Docker volume for PDFs in MVP, behind a `StorageBackend` interface for future S3 migration.

---

## 6. Realistic Definition of MVP Completion

MVP is complete when Milestones M1–M5 pass their verification gates, `evals/dataset_v1` has been executed against real academic PDFs with actual metrics recorded in `docs/evaluation-plan.md` / `evaluation_records`, and the Playwright E2E suite passes against the containerized stack.

---

## 7. Development & Git Policy

- Git will **not** be initialized or committed during this planning phase.
- Commits will begin at approved implementation milestones, using genuine creation timestamps and describing only actual completed changes.
- No fabricated commit history, backdated commits, or portfolio sequence references will be created.
