# Data Flow Specification — ResearchLens AI

This document traces how information enters, transforms, persists, and exits the system across the five core operational flows.

---

## 1. Document Upload & Asynchronous Ingestion Flow

```mermaid
sequenceDiagram
    actor U as User (SPA)
    participant API as FastAPI
    participant Store as File Storage
    participant DB as PostgreSQL
    participant Q as Redis / Celery
    participant LLM as LiteLLM (Embeddings + Chat)

    U->>API: POST /libraries/{id}/documents (PDF)
    API->>API: Validate auth, size, %PDF- magic bytes, SHA-256
    API->>Store: Write PDF to /data/pdfs/{user}/{doc}/{ver}.pdf
    API->>DB: Insert Document, DocumentVersion, ProcessingJob (queued)
    API->>Q: Enqueue ingest_document_version(version_id, job_id)
    API-->>U: 202 Accepted (document_id, version_id, job_id)

    Q->>DB: Update ProcessingJob (status=processing)
    Q->>Store: Read PDF bytes
    Q->>Q: PyMuPDF extract pages, check text density, detect sections
    Q->>Q: Section-aware chunking (page_start, page_end, offsets)
    Q->>LLM: Batch embed chunks (configurable embedding model)
    Q->>DB: Bulk insert DocumentChunks (text, tsvector, embedding)
    Q->>LLM: Extract bibliographic metadata + structured paper summary
    Q->>DB: Insert PaperExtraction, update DocumentVersion (status=ready)
    Q->>DB: Update ProcessingJob (status=completed)
    U->>API: Poll / SSE job status -> UI refreshes paper as Ready
```

### Key Invariants
- Raw PDFs are immutable per `DocumentVersion`. Re-uploading a modified file creates a new `DocumentVersion` while preserving previous versions and historical citations.
- If text density across pages is below a minimum threshold (e.g., `< 50` extractable characters/page average), ingestion fails fast with `PDF_SCANNED_NO_TEXT` rather than indexing garbage.

---

## 2. Hybrid Retrieval & Evidence-Grounded Q&A Flow

1. **Request**: User submits `question`, `library_id`, and optional `document_ids[]` filter.
2. **Authorization & Scope Resolution**: Backend resolves `current_document_version_id`s owned by `user_id` within `library_id` (and `status == 'ready'`).
3. **Query Embedding**: Query string is embedded via LiteLLM using the same embedding model recorded on the target `DocumentVersion`s.
4. **Hybrid Search (PostgreSQL)**:
   - **Dense branch**: Top-$K_1$ (e.g. 20) chunks ordered by cosine distance (`embedding <=> :query_vec`) filtered by `user_id` and `document_version_id IN (...)`.
   - **Lexical branch**: Top-$K_2$ (e.g. 20) chunks matching `search_tsv @@ websearch_to_tsquery('english', :query)` ordered by `ts_rank_cd`.
   - **Fusion**: Reciprocal Rank Fusion (RRF, $k = 60$) merges both ranked lists into top-$M$ (e.g. 8–12) candidate chunks.
5. **Sufficiency Gate**: If `max_dense_similarity < threshold` and lexical match is empty, return deterministic insufficient-evidence response without calling the generation model.
6. **Grounded Generation**: Selected chunks are wrapped in untrusted-data delimiters (`<source_chunk id="..." doc="..." page="...">...</source_chunk>`) and passed to the chat model with strict JSON/structured output schema requiring `answer_sections` (`fact` vs `interpretation`) and `citations[]` (`chunk_id`, `page_number`, `quote`).
7. **Deterministic Citation Verification**:
   - Every cited `chunk_id` must exist in the retrieved candidate set for this request.
   - Every cited `page_number` must fall within `[chunk.page_start, chunk.page_end]`.
   - Any unverified citation is stripped or triggers a fallback warning/retry.
8. **Persistence & Response**: `AnalysisRun` and Q&A message/citations are persisted; UI renders clickable `[ShortTitle, p. X]` badges that scroll the PDF viewer to page `X`.

---

## 3. Multi-Paper Comparison Flow

1. **Request**: User selects 2–6 `document_version_id`s and a list of comparison criteria (default or custom).
2. **Validation**: Verify all selected versions belong to `user_id` and are `ready`.
3. **LangGraph Map-Reduce Execution (via Celery)**:
   - **Map (Per-Paper Criterion Extraction)**: For each paper, retrieve relevant chunks (or use existing `PaperExtraction` + targeted hybrid search per criterion) and extract a structured cell `{value, status: "reported" | "not_reported", citations[]}`.
   - **Reduce (Cross-Paper Alignment & Synthesis)**: Normalize terminology across papers without inventing missing values, and generate a short cross-paper synthesis highlighting agreements, differences, and gaps.
   - **Verify**: Deterministically verify every cell citation against retrieved chunk IDs and page bounds.
4. **Persistence**: Save `Comparison` + `ComparisonCell`s + `AnalysisRun`.

---

## 4. Literature Review Synthesis Flow

1. **Request**: User selects `library_id`, `document_version_id`s (2–20), and `topic` / `focus_questions`.
2. **LangGraph Staged Execution (via Celery)**:
   - **Stage 1 — Evidence Inventory**: Load `PaperExtraction` records for all selected papers; identify themes, methods, datasets, and contradictions.
   - **Stage 2 — Outline Generation**: Produce a structured outline (Scope, Thematic Sections, Comparative Analysis, Research Gaps, Conclusion) mapped to specific paper IDs.
   - **Stage 3 — Section Drafting**: For each section, retrieve targeted chunks from the mapped papers and draft prose with inline `[doc_id:page]` citations.
   - **Stage 4 — Grounding Audit**: Verify all inline citations against valid `document_version_id`s and page ranges; flag any unsupported sentences.
3. **Persistence & Export**: Save `LiteratureReviewDraft` + `EvaluationRecord` (grounding summary). User exports clean Markdown.

---

## 5. Evaluation & Telemetry Flow

- Every AI workflow (`extraction`, `qa`, `comparison`, `synthesis`) creates an `AnalysisRun` row (`model`, `prompt_version`, `tokens`, `latency_ms`, `status`).
- Automated evaluation runs (CLI / CI / evaluation endpoint) execute benchmark cases against the golden dataset, compute deterministic metrics (Recall@K, citation validity rate, schema compliance) and LLM-as-judge faithfulness where configured, and persist `EvaluationRecord` rows for historical comparison.
