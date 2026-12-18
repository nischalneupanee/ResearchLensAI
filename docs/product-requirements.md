# Product Requirements Document — ResearchLens AI

## 1. Product Vision & Positioning

**ResearchLens AI** is an academic research paper intelligence platform that enables students and researchers to organize uploaded PDF papers, extract structured research attributes, ask evidence-grounded questions with verifiable page-level citations, compare multiple papers against consistent criteria, and synthesize structured, citation-backed literature review drafts.

Unlike generic "chat-with-PDF" wrappers, ResearchLens AI treats every uploaded paper as a structured, versioned research artifact. It separates **source-supported facts** from **AI interpretation**, enforces **verifiable page and passage citations**, and explicitly reports **insufficient evidence** rather than guessing.

---

## 2. Target Users & Problems Solved

| Persona | Core Needs | Pain Points Today |
| :--- | :--- | :--- |
| **Graduate / PhD Researcher** | Conduct systematic literature reviews across 10–50 papers; compare methodologies, datasets, and limitations consistently. | Manual spreadsheets drift out of sync; generic LLM chats hallucinate citations or mix up which paper claimed what. |
| **Undergraduate / Master's Student** | Understand dense papers quickly; locate exact definitions, metrics, and experimental setups for coursework or thesis writing. | Reading full PDFs linearly is slow; basic PDF chat tools give unverified summaries without pointing to exact pages. |
| **Research Engineer / R&D Practitioner** | Evaluate competing approaches across papers (architecture, benchmarks, assumptions, reproducibility gaps) before prototyping. | Extracting structured comparison criteria across multiple papers requires repetitive manual reading. |

---

## 3. Main User Journeys

1. **Library & Paper Ingestion**
   - User creates a **Library** (e.g., *"RAG Evaluation 2024–2025"*), uploads one or more academic PDFs.
   - System validates the PDFs, stores immutable **Document Versions**, runs background text/section/metadata extraction and chunking, and surfaces real-time processing status (`queued` → `processing` → `ready` / `failed`).
2. **Paper Inspection & Structured Extraction**
   - User opens a paper in the split **Paper Workspace** (PDF viewer + structured extraction panel).
   - System presents extracted metadata (title, authors, year, venue) and structured fields (research question, methodology, datasets, key findings, metrics, limitations), each linked to supporting page numbers and passages.
   - User can trigger re-extraction or inspect which fields were `not_found_in_source`.
3. **Evidence-Grounded Q&A**
   - User asks a question scoped to a single paper or a selected library.
   - System retrieves relevant chunks via hybrid search, selects supporting evidence, generates an answer distinguishing *Source Facts* from *Synthesis/Interpretation*, and renders clickable inline citations (`[Paper ShortName, p. 4]`) that scroll/highlight the corresponding passage.
   - If evidence is absent or weak, the system states that the uploaded papers do not contain enough evidence to answer.
4. **Multi-Paper Comparison**
   - User selects 2–6 papers from a library and chooses or customizes comparison criteria (e.g., *Problem Statement*, *Method*, *Datasets*, *Evaluation Metrics*, *Key Results*, *Limitations*).
   - System runs a structured per-paper extraction + cross-paper synthesis workflow and renders a structured **Comparison Matrix** where every cell links back to page-level evidence (or explicitly displays `Not reported`).
5. **Literature Review Synthesis**
   - User selects a library (or subset of ready papers), specifies a focus topic/outline, and starts a **Literature Review Draft** job.
   - System synthesizes thematic sections (Introduction/Scope, Thematic Grouping, Methodological Comparison, Research Gaps, Conclusion) with inline verifiable citations and a **Grounding Check** summary.
   - User can export the draft as Markdown with bibliography/citation references.
6. **Reliability & Evaluation Inspection**
   - User (or developer/admin in Evaluation view) inspects grounding status, citation verification pass/fail rates, and run diagnostics for analysis outputs.

---

## 4. Functional Requirements

### FR-1: Authentication & Multi-Tenant Isolation
- **FR-1.1**: Email/password registration and login using JWT access/refresh tokens (or session cookies) with Argon2/bcrypt password hashing.
- **FR-1.2**: Strict per-user ownership enforcement on all libraries, documents, versions, chunks, jobs, extracted records, comparisons, drafts, and evaluations.

### FR-2: Library & Document Management
- **FR-2.1**: Create, rename, list, and delete research libraries.
- **FR-2.2**: Upload PDF files (single or batch) into a library with file size, MIME/magic-byte, and PDF structure validation.
- **FR-2.3**: Track document versions (SHA-256 hash deduplication per library; re-uploading an updated PDF creates a new `DocumentVersion`).
- **FR-2.4**: Display processing job status, page count, and error messages for failed ingestions.

### FR-3: PDF Extraction, Section-Aware Chunking & Indexing
- **FR-3.1**: Extract page-preserving text and PDF metadata via PyMuPDF.
- **FR-3.2**: Detect academic paper sections (Abstract, Introduction, Related Work, Methodology, Experiments/Results, Discussion, Conclusion, References) using deterministic heading/layout heuristics.
- **FR-3.3**: Generate section-aware overlapping chunks preserving `page_start`, `page_end`, `section_name`, and character offsets.
- **FR-3.4**: Generate embeddings via configurable LiteLLM embedding model and store vectors in `pgvector` alongside PostgreSQL `tsvector` for hybrid search.

### FR-4: Structured Paper Extraction
- **FR-4.1**: Extract structured schema per paper version: title, authors, publication year, venue, research objective, methodology, datasets/benchmarks, metrics, key findings, limitations, and future work.
- **FR-4.2**: Every extracted claim/field must include `evidence` (`page_number`, `quote_snippet`, `chunk_id`) or explicitly mark `status: "not_reported"`.

### FR-5: Evidence-Grounded Q&A
- **FR-5.1**: Support single-paper Q&A and library-wide Q&A (scoped to user-selected papers or entire library).
- **FR-5.2**: Hybrid retrieval (dense vector + keyword full-text via Reciprocal Rank Fusion).
- **FR-5.3**: Deterministic citation verification checking that every cited `chunk_id` and `page_number` exists in the retrieved evidence set and belongs to the user's scoped documents.
- **FR-5.4**: Explicit abstention / insufficient-evidence response when retrieval scores or evidence sufficiency fall below threshold.

### FR-6: Multi-Paper Comparison
- **FR-6.1**: Compare 2–6 ready papers across default or user-defined criteria.
- **FR-6.2**: Produce a structured JSON + table matrix with per-cell evidence citations and explicit `Not reported` markers when a criterion is absent in a paper.

### FR-7: Literature Review Synthesis
- **FR-7.1**: Generate structured, multi-section literature review drafts across selected papers with thematic synthesis, agreements/contradictions, and research gaps.
- **FR-7.2**: Every factual claim must cite `[DocumentID/ShortTitle, p. X]` grounded in retrieved chunks.
- **FR-7.3**: Export draft to Markdown.

### FR-8: Grounding & Evaluation Tracking
- **FR-8.1**: Persist `AnalysisRun` metadata (model, prompt version, latency, token usage, status) and `EvaluationRecord` metrics (citation validity rate, unsupported claim flags, retrieval Recall@K on eval sets).

---

## 5. Non-Functional Requirements

- **Security & Privacy**: Zero cross-user data leakage; prompt-injection hardening for untrusted PDF text; safe PDF parsing limits (max file size, max pages, timeout).
- **Reliability & Traceability**: All AI outputs linked to `AnalysisRun` and exact `DocumentVersion` IDs; deterministic validation gates before persisting or displaying citations.
- **Performance**:
  - Upload API responds asynchronously (`202 Accepted`) in < 500 ms.
  - Hybrid retrieval for Q&A completes in < 500 ms for libraries up to 100 papers.
  - Single-paper ingestion (15–30 pages) completes within 15–45 seconds (excluding external API rate limits).
- **Observability**: Structured JSON logs with `request_id`, `user_id`, `job_id`, and `run_id`; optional Langfuse tracing.
- **Maintainability**: Clean modular monolith backend, typed API contracts (OpenAPI + TypeScript), containerized local/CI setup via Docker Compose.

---

## 6. Explicitly Excluded Features (Out of Scope for MVP)

- General web search, autonomous web browsing, or external paper discovery (Semantic Scholar / arXiv crawling).
- Citation graph crawling or automated reference-chasing.
- Real-time collaborative multi-user editing / Google Docs-style sharing.
- OCR for scanned image-only PDFs (MVP targets text-selectable digital PDFs; scanned PDFs are detected and flagged clearly as unsupported).
- LaTeX/equation symbolic math solver or figure/table image VLM parsing (tables extracted as text blocks where available).
- Browser extensions, mobile native apps, or Zotero/Mendeley two-way sync.

---

## 7. MVP Acceptance Criteria

The MVP is complete when all of the following are verified by automated tests and real execution:
1. A user can register, log in, create a library, upload ≥ 5 real academic PDFs, and see them reach `ready` status via background processing.
2. Users cannot read, query, or delete another user's libraries, documents, or analysis outputs (verified by automated authorization tests).
3. Structured extraction produces valid schema outputs with page-level citations and explicit `not_reported` handling for missing fields.
4. Q&A answers cite valid `document_version_id` + `page_number` passages and refuse/abstain cleanly when asked out-of-scope questions.
5. Multi-paper comparison generates a consistent matrix across 2–5 papers with per-cell citations.
6. Literature review synthesis generates a structured, exportable Markdown draft with verified inline citations.
7. Evaluation suite runs against the curated evaluation dataset and outputs real, measured metrics for extraction, retrieval Recall@K, citation correctness, and faithfulness.
8. End-to-end Playwright smoke suite passes against the Docker Compose stack.
