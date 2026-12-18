# System Architecture — ResearchLens AI

## 1. Architectural Style & Stack Assessment

ResearchLens AI uses a **Modular Monolith** backend architecture paired with a **Single-Page Application (SPA)** frontend, backed by **PostgreSQL + pgvector** and **Redis + Celery** for asynchronous workloads.

### Stack Evaluation & Simplifications

| Component | Chosen Technology | Justification & Simplification Notes |
| :--- | :--- | :--- |
| **API & App Core** | Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic | FastAPI provides async I/O, OpenAPI schema generation, and strict Pydantic validation. Modular monolith avoids premature microservices overhead. |
| **Database & Search** | PostgreSQL 16 + `pgvector` | Single ACID store for relational entities, ownership ACLs, full-text search (`tsvector` + GIN), and vector similarity (`pgvector` HNSW). Eliminates operating a separate vector DB (e.g., Qdrant/Milvus). |
| **Async Workers** | Celery + Redis | Offloads PDF extraction, embedding generation, comparison, and synthesis from HTTP request threads. **Simplification**: One Celery worker container with two queues (`ingestion`, `analysis`); no Celery Beat or complex broker topology needed for MVP. |
| **Frontend** | React, TypeScript, Vite, Tailwind CSS, shadcn/ui, PDF.js (`react-pdf`) | Fast build, accessible Radix-based UI primitives, and native PDF rendering for clickable page-level citation verification. |
| **AI & PDF** | LiteLLM, PyMuPDF (`fitz`), LangGraph (selective) | LiteLLM decouples model providers (OpenAI/Anthropic/Gemini/Ollama). PyMuPDF provides fast deterministic page/block extraction. **Simplification**: Use LangGraph *only* for stateful multi-step workflows (Comparison, Literature Synthesis); keep Ingestion and Q&A as clean deterministic pipelines. |
| **Reranking** | *Deferred (Optional)* | Cross-encoder reranking is **excluded from initial MVP** to avoid local RAM/CPU overhead (host has 14 GiB RAM) and extra API latency; add only if `evaluation-plan.md` shows hybrid RRF retrieval misses Recall@K targets. |
| **Observability** | `structlog` (JSON) + PostgreSQL `AnalysisRun` + *Optional* Langfuse | **Simplification**: Do not bundle self-hosted Langfuse (ClickHouse/MinIO/worker) in Docker Compose. Store run telemetry in PostgreSQL and emit Langfuse traces only when `LANGFUSE_ENABLED=true` with external credentials. |

---

## 2. High-Level Component Diagram

```mermaid
flowchart TB
    User["Researcher / Student Browser"] -->|"HTTPS / REST + SSE"| FE["React + TypeScript SPA (Vite)"]
    FE -->|"/api/v1/*"| API["FastAPI Modular Monolith"]

    subgraph Backend ["Backend Services"]
        API --> Auth["Auth & Ownership Guard"]
        API --> LibSvc["Library & Document Service"]
        API --> QASvc["RAG Q&A & Citation Verifier"]
        API --> CompSvc["Comparison & Synthesis Orchestrator"]
        API --> EvalSvc["Evaluation & Diagnostics Service"]
    end

    API -->|"Enqueue Tasks"| Redis[("Redis Broker")]
    Redis --> Worker["Celery Worker (ingestion, analysis)"]

    Worker --> PyMuPDF["PyMuPDF Extractor + Section Chunker"]
    Worker -->|"Chat & Embeddings"| LiteLLM["LiteLLM Gateway"]
    QASvc -->|"Chat & Embeddings"| LiteLLM
    CompSvc -->|"LangGraph Workflows"| LiteLLM

    LiteLLM --> Providers["Configured LLM / Embedding Provider"]

    API -->|"ACID + Hybrid Search"| PG[("PostgreSQL 16 + pgvector")]
    Worker -->|"Read/Write Chunks, Runs, Extractions"| PG

    API <-->|"Store/Stream PDFs"| ObjStore[("Local Volume / S3-Compatible Storage")]
    Worker <-->|"Read PDFs"| ObjStore
```

---

## 3. Component Responsibilities

### 3.1 Frontend (React + TypeScript + Vite)
- **Authentication & Session**: Login/register, token refresh, protected routes.
- **Library Workspace**: Upload PDFs (drag-and-drop), view real-time job status polling/SSE, filter/delete papers.
- **Paper Detail & Split Viewer**: Left pane renders PDF via PDF.js; right pane displays structured extraction, Q&A, and highlighted citation targets. Clicking `[p. 4]` jumps the PDF viewer to page 4.
- **Comparison Matrix View**: Select 2–6 papers, configure criteria, inspect cell-by-cell comparisons with evidence popovers.
- **Literature Review Studio**: Configure topic/scope, trigger synthesis job, view section-by-section draft with inline citations and grounding status, export Markdown.

### 3.2 Backend Modules (FastAPI Modular Monolith)
Organized under `backend/app/modules/`:
- `auth/`: User registration, password hashing (Argon2id), JWT issuance/verification, `get_current_user` dependency.
- `libraries/`: Library CRUD and user ownership checks.
- `documents/`: Multipart upload validation (MIME, `%PDF-` magic bytes, size/page caps), SHA-256 hashing, `Document` + `DocumentVersion` lifecycle, storage abstraction (`LocalFileStore` for MVP, S3-ready interface).
- `ingestion/`: Celery task pipeline for PyMuPDF extraction, scanned-PDF detection, section-aware chunking, metadata extraction, and batch embedding.
- `retrieval/`: Hybrid search combining `pgvector` cosine similarity and PostgreSQL `tsvector` BM25/rank via Reciprocal Rank Fusion (RRF), strictly filtered by `user_id` and `document_version_id`.
- `qa/`: Evidence-grounded Q&A pipeline, prompt-injection-resistant context formatting, deterministic citation verification, and insufficient-evidence abstention.
- `extraction/`: Structured research paper extraction (`PaperExtraction`) with per-field evidence links.
- `comparison/`: LangGraph map-reduce workflow for multi-paper criteria extraction and cross-paper synthesis.
- `synthesis/`: LangGraph staged workflow for literature review outlining, section drafting, and grounding verification.
- `evaluation/`: Automated eval runner, metric computation (Recall@K, citation correctness, faithfulness), and `EvaluationRecord` persistence.

---

## 4. Storage Architecture

- **Binary PDF Storage**: Stored outside PostgreSQL on a mounted Docker volume (`/data/pdfs/{user_id}/{document_id}/{version_id}.pdf`) behind a `StorageBackend` interface so S3/MinIO can be swapped in later without changing business logic.
- **Relational + Vector + Full-Text Storage**: PostgreSQL 16 with `pgvector`:
  - `document_chunks.embedding` (`vector(1536)` or configurable dimension matching the configured embedding model, indexed with HNSW).
  - `document_chunks.search_tsv` (`tsvector` generated column, indexed with GIN).
  - Every query applies `WHERE library_id = ... AND user_id = :current_user_id` (or joins through `documents.user_id`) **before** or **within** the vector/FTS query so cross-tenant chunks are never retrieved.

---

## 5. Authentication & Authorization

- **Authentication**: Stateless JWT access tokens (short-lived, e.g., 15–30 min) + refresh tokens (stored hashed in DB or HttpOnly cookie).
- **Authorization**: Resource-based ownership check at the service/repository layer. Every repository query for libraries, documents, versions, chunks, jobs, extractions, comparisons, and drafts requires `user_id == current_user.id`. Attempting to access another user's ID returns `404 Not Found` (preventing resource enumeration).

---

## 6. Observability & Error Handling

- **Structured Logging**: `structlog` JSON logs binding `request_id`, `user_id`, `task_id`, and `analysis_run_id`.
- **AI Run Auditing**: Every LLM call or multi-step workflow writes an `AnalysisRun` record capturing `workflow_type`, `model_name`, `prompt_version`, `input_tokens`, `output_tokens`, `latency_ms`, `status`, and `error_message`.
- **Failure Handling**: Ingestion and analysis jobs capture structured error codes (`PDF_ENCRYPTED`, `PDF_SCANNED_NO_TEXT`, `PDF_CORRUPT`, `LLM_TIMEOUT`, `VALIDATION_FAILED`) so the UI shows actionable messages rather than silent hangs.
