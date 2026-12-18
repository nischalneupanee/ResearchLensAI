# ResearchLens AI

ResearchLens AI is an academic research paper intelligence platform designed to help students and researchers organize, extract, question, compare, and synthesize information from uploaded research papers with verifiable page-level citations.

## Current Implementation Status

**Milestone M2 (PDF Ingestion & Research Library) — Implemented**
- FastAPI modular monolith (`auth`, `libraries`, `documents`, `ingestion`, `health`/`ready`).
- PostgreSQL 16 + `pgvector` schema & Alembic migrations (`0001_initial_schema`, `0002_pdf_ingestion`).
- Authenticated PDF upload with extension/MIME/`%PDF-` signature validation, SHA-256 deduplication, and `LocalFileStorage` (`/data/pdfs`).
- Celery + Redis background `worker` running PyMuPDF text/metadata extraction, scanned-PDF detection (`PDF_SCANNED_NO_TEXT`), and section-aware, page-indexed chunking (`document_chunks`).
- React + TypeScript + Vite + Tailwind CSS frontend with PDF upload, live processing status polling, Document Detail view, and authenticated `pdfjs-dist` PDF preview.

**Planned Next (Not Yet Implemented)**
- M3: Embeddings, hybrid retrieval (`pgvector` + `tsvector`), structured paper extraction, and evidence-grounded Q&A.
- M4: Multi-paper comparison and literature review synthesis.
- M5: Evaluation suite execution and Playwright E2E gate.

## Quick Start (Docker Compose)

1. Copy `.env.example` to `.env` (optional for local defaults; recommended to set `JWT_SECRET_KEY`):
   ```bash
   cp .env.example .env
   ```
2. Start the stack:
   ```bash
   docker compose up --build -d
   ```
3. Verify services:
   - Frontend: `http://localhost:5173`
   - Backend OpenAPI Docs: `http://localhost:18000/docs`
   - Readiness check: `http://localhost:18000/ready`

## Documentation

- [Installation & Local Setup](docs/setup.md)
- [Authentication & API Reference (M1)](docs/api-auth.md)
- [M1 Architecture Implementation Notes](docs/m1-implementation-notes.md)
- [Product Requirements](docs/product-requirements.md)
- [System Architecture](docs/architecture.md)
- [Database Design](docs/database-design.md)
