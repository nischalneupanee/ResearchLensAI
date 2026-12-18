# Database Design — ResearchLens AI

## 1. Design Principles

1. **Single ACID Store**: PostgreSQL 16 + `pgvector` stores relational state, ownership ACLs, full-text `tsvector`, and vector embeddings together.
2. **Strict Multi-Tenant Ownership**: Every user-owned table carries `user_id` (directly or via FK with enforced service-layer joins) and composite indexes starting with `user_id` so tenant isolation is fast and verifiable.
3. **Immutable Document Versioning**: `documents` represent logical papers; `document_versions` represent immutable uploaded PDFs (identified by `sha256_hash`), preserving historical page numbers and citations.
4. **Full AI Provenance**: Every extracted field, comparison, literature draft, and evaluation links to an `analysis_runs` record.

---

## 2. Entity-Relationship Diagram

```mermaid
erDiagram
    users ||--o{ libraries : owns
    users ||--o{ documents : owns
    libraries ||--o{ documents : contains
    documents ||--o{ document_versions : has
    documents ||--o| document_versions : current_version
    document_versions ||--o{ document_chunks : contains
    document_versions ||--o{ processing_jobs : tracks
    document_versions ||--o{ paper_extractions : yields

    users ||--o{ analysis_runs : triggers
    analysis_runs ||--o{ paper_extractions : produces
    analysis_runs ||--o{ comparisons : produces
    analysis_runs ||--o{ literature_review_drafts : produces
    analysis_runs ||--o{ qa_messages : produces
    analysis_runs ||--o{ evaluation_records : evaluates

    libraries ||--o{ comparisons : scoped_to
    libraries ||--o{ literature_review_drafts : scoped_to
    libraries ||--o{ qa_threads : scoped_to
    qa_threads ||--o{ qa_messages : contains
```

---

## 3. Core Tables & Constraints

### 3.1 `users`
- `id` (`UUID`, PK)
- `email` (`VARCHAR(255)`, `UNIQUE`, `NOT NULL`)
- `password_hash` (`VARCHAR(255)`, `NOT NULL`)
- `full_name` (`VARCHAR(120)`, `NULL`)
- `is_active` (`BOOLEAN`, `DEFAULT true`)
- `created_at`, `updated_at` (`TIMESTAMPTZ`)

### 3.2 `libraries`
- `id` (`UUID`, PK)
- `user_id` (`UUID`, FK -> `users.id` ON DELETE CASCADE, `NOT NULL`)
- `name` (`VARCHAR(200)`, `NOT NULL`)
- `description` (`TEXT`, `NULL`)
- `created_at`, `updated_at` (`TIMESTAMPTZ`)
- **Constraint**: `UNIQUE (user_id, name)`
- **Index**: `(user_id, created_at DESC)`

### 3.3 `documents`
- `id` (`UUID`, PK)
- `user_id` (`UUID`, FK -> `users.id` ON DELETE CASCADE, `NOT NULL`)
- `library_id` (`UUID`, FK -> `libraries.id` ON DELETE CASCADE, `NOT NULL`)
- `title` (`VARCHAR(500)`, `NOT NULL` — initialized from filename, updated by metadata extraction)
- `short_citation` (`VARCHAR(100)`, `NULL` — e.g., `"Vaswani et al., 2017"`)
- `authors` (`JSONB`, `DEFAULT '[]'`)
- `publication_year` (`INTEGER`, `NULL`)
- `venue` (`VARCHAR(300)`, `NULL`)
- `current_version_id` (`UUID`, FK -> `document_versions.id`, `NULL`)
- `created_at`, `updated_at` (`TIMESTAMPTZ`)
- **Indexes**: `(user_id, library_id)`, `(library_id, created_at DESC)`

### 3.4 `document_versions`
- `id` (`UUID`, PK)
- `user_id` (`UUID`, FK -> `users.id` ON DELETE CASCADE, `NOT NULL`)
- `document_id` (`UUID`, FK -> `documents.id` ON DELETE CASCADE, `NOT NULL`)
- `version_number` (`INTEGER`, `NOT NULL`)
- `original_filename` (`VARCHAR(255)`, `NOT NULL`)
- `storage_key` (`VARCHAR(500)`, `NOT NULL`)
- `file_size_bytes` (`BIGINT`, `NOT NULL`)
- `sha256_hash` (`CHAR(64)`, `NOT NULL`)
- `page_count` (`INTEGER`, `NULL`)
- `embedding_model` (`VARCHAR(120)`, `NULL`)
- `status` (`VARCHAR(32)`, `NOT NULL` — `queued | processing | ready | failed`)
- `error_code` (`VARCHAR(64)`, `NULL`)
- `created_at` (`TIMESTAMPTZ`)
- **Constraints**: `UNIQUE (document_id, version_number)`, `UNIQUE (document_id, sha256_hash)`
- **Index**: `(user_id, status)`

### 3.5 `document_chunks`
- `id` (`UUID`, PK)
- `user_id` (`UUID`, FK -> `users.id` ON DELETE CASCADE, `NOT NULL`)
- `document_version_id` (`UUID`, FK -> `document_versions.id` ON DELETE CASCADE, `NOT NULL`)
- `chunk_index` (`INTEGER`, `NOT NULL`)
- `section_name` (`VARCHAR(120)`, `NOT NULL`, `DEFAULT 'body'`)
- `page_start` (`INTEGER`, `NOT NULL`)
- `page_end` (`INTEGER`, `NOT NULL`)
- `char_start` (`INTEGER`, `NOT NULL`)
- `char_end` (`INTEGER`, `NOT NULL`)
- `content` (`TEXT`, `NOT NULL`)
- `token_count` (`INTEGER`, `NOT NULL`)
- `search_tsv` (`TSVECTOR` GENERATED ALWAYS AS `to_tsvector('english', content)` STORED)
- `embedding` (`VECTOR(1536)` — dimension configurable at migration/setup to match selected embedding model)
- **Constraints**: `UNIQUE (document_version_id, chunk_index)`, `CHECK (page_start >= 1 AND page_end >= page_start)`
- **Indexes**:
  - `GIN (search_tsv)` for full-text search
  - `HNSW (embedding vector_cosine_ops)` for dense vector search
  - `BTREE (user_id, document_version_id)` for tenant + document filtering

### 3.6 `processing_jobs`
- `id` (`UUID`, PK)
- `user_id` (`UUID`, FK -> `users.id` ON DELETE CASCADE, `NOT NULL`)
- `document_version_id` (`UUID`, FK -> `document_versions.id` ON DELETE CASCADE, `NULL`)
- `job_type` (`VARCHAR(50)`, `NOT NULL` — `pdf_ingestion | comparison | literature_review`)
- `celery_task_id` (`VARCHAR(128)`, `NULL`)
- `status` (`VARCHAR(32)`, `NOT NULL` — `queued | processing | completed | failed`)
- `progress_pct` (`INTEGER`, `DEFAULT 0`)
- `error_code` (`VARCHAR(64)`, `NULL`)
- `error_message` (`TEXT`, `NULL`)
- `started_at`, `completed_at`, `created_at` (`TIMESTAMPTZ`)
- **Index**: `(user_id, status, created_at DESC)`

### 3.7 `analysis_runs`
- `id` (`UUID`, PK)
- `user_id` (`UUID`, FK -> `users.id` ON DELETE CASCADE, `NOT NULL`)
- `workflow_type` (`VARCHAR(50)`, `NOT NULL` — `metadata_extraction | paper_extraction | qa | comparison | literature_review`)
- `model_name` (`VARCHAR(120)`, `NOT NULL`)
- `prompt_version` (`VARCHAR(40)`, `NOT NULL`)
- `input_tokens` (`INTEGER`, `DEFAULT 0`)
- `output_tokens` (`INTEGER`, `DEFAULT 0`)
- `latency_ms` (`INTEGER`, `DEFAULT 0`)
- `status` (`VARCHAR(32)`, `NOT NULL` — `running | completed | failed | abstained`)
- `metadata_json` (`JSONB`, `DEFAULT '{}'`)
- `created_at` (`TIMESTAMPTZ`)
- **Index**: `(user_id, workflow_type, created_at DESC)`

### 3.8 `paper_extractions`
- `id` (`UUID`, PK)
- `user_id` (`UUID`, FK -> `users.id` ON DELETE CASCADE, `NOT NULL`)
- `document_version_id` (`UUID`, FK -> `document_versions.id` ON DELETE CASCADE, `NOT NULL`)
- `analysis_run_id` (`UUID`, FK -> `analysis_runs.id`, `NOT NULL`)
- `schema_version` (`VARCHAR(20)`, `NOT NULL`)
- `structured_data` (`JSONB`, `NOT NULL` — contains research question, methodology, datasets, metrics, findings, limitations, each with `{value, status, citations[]}`)
- `created_at` (`TIMESTAMPTZ`)
- **Index**: `(user_id, document_version_id, created_at DESC)`

### 3.9 `qa_threads` & `qa_messages`
- `qa_threads`: `id`, `user_id`, `library_id`, `title`, `scoped_version_ids` (`JSONB`), `created_at`.
- `qa_messages`: `id`, `user_id`, `thread_id` (FK -> `qa_threads.id` ON DELETE CASCADE), `analysis_run_id` (FK, `NULL` for user messages), `role` (`user | assistant`), `content` (`TEXT`), `structured_response` (`JSONB` — facts, interpretation, insufficient_evidence flag), `citations` (`JSONB` — `[{document_version_id, chunk_id, page_number, quote}]`), `created_at`.

### 3.10 `comparisons`
- `id` (`UUID`, PK)
- `user_id` (`UUID`, FK -> `users.id` ON DELETE CASCADE, `NOT NULL`)
- `library_id` (`UUID`, FK -> `libraries.id` ON DELETE CASCADE, `NOT NULL`)
- `analysis_run_id` (`UUID`, FK -> `analysis_runs.id`, `NULL`)
- `title` (`VARCHAR(250)`, `NOT NULL`)
- `document_version_ids` (`JSONB`, `NOT NULL`)
- `criteria` (`JSONB`, `NOT NULL`)
- `matrix_data` (`JSONB`, `NOT NULL` — rows by criterion, columns by `document_version_id`, each cell `{value, status, citations[]}`)
- `synthesis_summary` (`TEXT`, `NULL`)
- `status` (`VARCHAR(32)`, `NOT NULL`)
- `created_at` (`TIMESTAMPTZ`)

### 3.11 `literature_review_drafts`
- `id` (`UUID`, PK)
- `user_id` (`UUID`, FK -> `users.id` ON DELETE CASCADE, `NOT NULL`)
- `library_id` (`UUID`, FK -> `libraries.id` ON DELETE CASCADE, `NOT NULL`)
- `analysis_run_id` (`UUID`, FK -> `analysis_runs.id`, `NULL`)
- `title` (`VARCHAR(300)`, `NOT NULL`)
- `topic` (`TEXT`, `NOT NULL`)
- `document_version_ids` (`JSONB`, `NOT NULL`)
- `sections_json` (`JSONB`, `NOT NULL` — structured sections with citations)
- `markdown_content` (`TEXT`, `NOT NULL`)
- `grounding_summary` (`JSONB`, `NOT NULL` — verified/flagged citation counts)
- `status` (`VARCHAR(32)`, `NOT NULL`)
- `created_at` (`TIMESTAMPTZ`)

### 3.12 `evaluation_records`
- `id` (`UUID`, PK)
- `user_id` (`UUID`, FK -> `users.id` ON DELETE SET NULL, `NULL` for system-wide eval runs)
- `analysis_run_id` (`UUID`, FK -> `analysis_runs.id` ON DELETE CASCADE, `NULL`)
- `eval_suite` (`VARCHAR(80)`, `NOT NULL`)
- `dataset_version` (`VARCHAR(40)`, `NOT NULL`)
- `metrics_json` (`JSONB`, `NOT NULL` — `recall_at_k`, `citation_validity_rate`, `faithfulness_score`, etc.)
- `passed` (`BOOLEAN`, `NOT NULL`)
- `created_at` (`TIMESTAMPTZ`)
