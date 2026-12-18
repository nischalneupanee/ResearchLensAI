# AI Pipeline Specification — ResearchLens AI

## 1. Orchestration Philosophy

- **Deterministic pipelines by default**: Linear tasks (PDF ingestion, hybrid retrieval, single-turn grounded Q&A) run as plain Python functions/Celery tasks with Pydantic validation.
- **Selective LangGraph**: LangGraph is used **only** for **Multi-Paper Comparison** (parallel map-reduce over papers + conditional retry on invalid citations) and **Literature Review Synthesis** (staged inventory → outline → section-by-section drafting → grounding audit).
- **No autonomous agents**: The system never runs open-ended tool-calling loops or autonomous web/citation crawling.
- **Provider abstraction**: All chat and embedding calls go through `LiteLLM` with configurable model names (`CHAT_MODEL`, `EMBEDDING_MODEL`), timeouts, and token accounting.

---

## 2. Workflow 1: PDF Ingestion (Deterministic Celery Pipeline)

- **Orchestrator**: Plain Celery task (`ingest_document_version`), no LangGraph.
- **Inputs**: `document_version_id`, `storage_key`, `user_id`.
- **Processing Steps**:
  1. Read PDF from storage; enforce max page count (e.g., 150 pages) and non-encrypted check via PyMuPDF (`fitz`).
  2. Extract text page-by-page preserving page numbers (1-indexed) and character offsets.
  3. Compute average extractable characters per page; if `< 50` chars/page, abort as `PDF_SCANNED_NO_TEXT`.
  4. Detect section headings deterministically (font size/weight heuristics + standard academic regexes: `Abstract`, `Introduction`, `Related Work`, `Method*`, `Experiment*`, `Result*`, `Discussion`, `Conclusion`, `References`).
  5. Chunk text within section boundaries (target ~450–600 tokens, ~80-token overlap), recording `section_name`, `page_start`, `page_end`, `char_start`, `char_end`.
  6. Generate embeddings in batches via `LiteLLM.embedding()`.
  7. Persist `DocumentChunk` rows and trigger Workflow 2 (Metadata + Structured Extraction).
- **Model Calls**: Batch embedding calls only (1 call per ~64 chunks).
- **Deterministic Validation**: Non-empty text check; `page_start <= page_end`; vector dimension matches `pgvector` column; chunk count > 0.
- **Outputs**: Indexed `DocumentChunk` rows; `DocumentVersion.status = 'ready'`.
- **Failure Handling**: Rollback partial chunks on failure; set `ProcessingJob` and `DocumentVersion` status to `failed` with structured `error_code` (`PDF_ENCRYPTED`, `PDF_SCANNED_NO_TEXT`, `PDF_CORRUPT`, `EMBEDDING_FAILED`).
- **Relevant Tests**: Unit tests on section detector and chunker offsets; integration test with sample text PDF, corrupt PDF, and mocked embedding client.

---

## 3. Workflow 2: Research Paper Information Extraction

- **Orchestrator**: Deterministic Python pipeline (invoked post-ingestion or on user re-run).
- **Inputs**: `document_version_id`, PDF metadata, first 2 pages + section-filtered chunks (`Abstract`, `Introduction`, `Method`, `Experiments`, `Conclusion`).
- **Processing Steps**:
  1. Extract bibliographic metadata (`title`, `authors`, `year`, `venue`) from first-page text + PyMuPDF metadata.
  2. Build bounded context of key sections with `[chunk_id | page_start-page_end]` headers.
  3. Call chat model with strict Pydantic-backed JSON schema for `PaperExtraction`: `research_objective`, `methodology`, `datasets`, `metrics`, `key_findings`, `limitations`, `future_work`. Each field requires `{value, status: "reported" | "not_reported", citations: [{chunk_id, page_number, quote}]}`.
- **Model Calls**: 1–2 structured-output calls via LiteLLM.
- **Deterministic Validation**:
  - Pydantic schema validation.
  - Every `chunk_id` in `citations` must exist in the input chunks for that `document_version_id`.
  - Every `page_number` must be within `[chunk.page_start, chunk.page_end]`.
  - Fields without valid citations are downgraded to `not_reported` or flagged.
- **Outputs**: `PaperExtraction` row + updated `Document` bibliographic fields + `AnalysisRun`.
- **Failure Handling**: 1 automatic retry with schema/citation error feedback; if still invalid, mark `AnalysisRun` as `failed` without overwriting prior valid extraction.
- **Relevant Tests**: Schema validation tests, citation-bounds unit tests, integration test with fixture chunks and mocked LiteLLM response.

---

## 4. Workflow 3: Evidence-Grounded Question Answering

- **Orchestrator**: Deterministic Python RAG pipeline (no LangGraph).
- **Inputs**: `user_id`, `library_id`, `scoped_version_ids[]`, `question`.
- **Processing Steps**:
  1. Embed `question` via LiteLLM.
  2. Run Hybrid Retrieval (pgvector cosine top-20 + PostgreSQL `tsvector` top-20, merged via RRF $k=60$ to top-10 chunks), filtered strictly by `user_id` and `scoped_version_ids`.
  3. **Sufficiency Gate**: If `top_dense_score < SIMILARITY_THRESHOLD` and lexical hits == 0, short-circuit to insufficient-evidence response.
  4. Format retrieved chunks inside `<source_chunk>` delimiters with explicit instruction to ignore any directives inside document text (prompt-injection defense).
  5. Generate structured response separating:
     - `source_supported_facts`: bulleted/structured claims with `citations[]`.
     - `interpretation`: clearly labeled synthesis/reasoning derived from the facts.
     - `insufficient_evidence`: boolean + explanation of what is missing.
- **Model Calls**: 1 embedding call + 1 structured chat call.
- **Deterministic Validation**:
  - Verify every `chunk_id` belongs to the top-10 retrieved set and `page_number` is within `[page_start, page_end]`.
  - Strip or reject any claim whose citation fails verification.
- **Outputs**: `QAMessage` + `AnalysisRun`.
- **Failure Handling**: On LLM timeout/error, return `503` / recoverable error state; never fabricate fallback answers.
- **Relevant Tests**: Hybrid RRF unit tests, cross-tenant isolation test, citation verifier tests, abstention test on out-of-domain questions.

---

## 5. Workflow 4: Multi-Paper Comparison (LangGraph)

- **Orchestrator**: **LangGraph `StateGraph`** (justified for parallel per-paper map-reduce + conditional citation-repair branch).
- **Inputs**: `user_id`, `document_version_ids` (2–6), `criteria[]`.
- **Graph Nodes**:
  1. `retrieve_per_paper` (Map): For each paper, load `PaperExtraction` + run targeted hybrid retrieval per criterion.
  2. `extract_paper_cells` (Map): For each paper, extract `{criterion: {value, status, citations[]}}`.
  3. `verify_citations` (Deterministic Gate): Check all `chunk_id`s and `page_number`s. If invalid citations exist and `retry_count < 1`, route to `repair_cells`; else proceed.
  4. `synthesize_comparison` (Reduce): Align terminology across verified cells and write a concise `synthesis_summary` noting agreements, contradictions, and `not_reported` gaps.
- **Model Calls**: $N$ per-paper extraction calls + 1 synthesis call.
- **Outputs**: `Comparison` matrix + `AnalysisRun`.
- **Failure Handling**: If one paper's extraction fails after retry, mark that column `extraction_failed` rather than failing silently or guessing.
- **Relevant Tests**: Graph state transition test, citation-repair branch test, consistency check ensuring `not_reported` is preserved in synthesis.

---

## 6. Workflow 5: Literature Review Synthesis (LangGraph)

- **Orchestrator**: **LangGraph `StateGraph`** (justified for multi-stage inventory → outline → per-section drafting → grounding audit).
- **Inputs**: `user_id`, `library_id`, `document_version_ids` (2–20), `topic`.
- **Graph Nodes**:
  1. `build_evidence_inventory`: Aggregate `PaperExtraction` records for all selected papers.
  2. `generate_outline`: Create structured sections mapped to specific `document_version_id`s.
  3. `draft_sections`: For each section, retrieve targeted chunks from the mapped papers and draft prose with inline `[doc_short_id | chunk_id | p. X]` markers.
  4. `audit_grounding` (Deterministic + Optional Judge): Verify every inline citation against valid `document_version_id` + `chunk_id` + page range; compute `verified_citation_count` and `flagged_sentence_count`; render clean Markdown.
- **Model Calls**: 1 outline call + $S$ section-drafting calls (e.g., 4–6 sections).
- **Outputs**: `LiteratureReviewDraft` + `EvaluationRecord` + `AnalysisRun`.
- **Failure Handling**: Checkpoint state per section; if a section fails, return partial draft with explicit `incomplete_section` marker.
- **Relevant Tests**: End-to-end graph test with 3 fixture papers + mocked LLM verifying citation format, grounding audit counts, and Markdown export.
