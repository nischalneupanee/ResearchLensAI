# ResearchLens AI — Demonstration Guide

## What ResearchLens AI Does
ResearchLens AI is an academic research paper intelligence platform that transforms uploaded PDFs into versioned, page-indexed evidence for grounded Q&A, 13-dimension multi-paper comparisons, and auditable literature reviews.

## Starting & Seeding the Application
1. Configure `.env` from `.env.example` and set `CHAT_API_KEY`, `EMBEDDING_API_KEY`, and a strong `JWT_SECRET_KEY`.
2. Start the stack: `docker compose up --build -d --wait`
3. Seed sample data:
   ```bash
   docker compose exec -T -e PYTHONPATH=/app backend python scripts/seed_demo.py
   ```
4. Open `http://localhost:5173` and sign in with:
   - **Email**: `demo@researchlens.ai`
   - **Password**: `ResearchLens2026!`

## Demonstration Sequence
1. **Register & Sign In** at `/register` (Argon2id + JWT access/refresh tokens).
2. **Create a Research Library** and upload 2–3 open-access digital-text academic PDFs (e.g., arXiv CC-BY papers).
3. **Inspect Ingestion & PDF Preview**: Watch status transition `Queued` → `Processing` → `Completed`, open a paper to view extracted metadata, section-aware chunks, and the PDF.js preview.
4. **Evidence-Grounded Q&A**: Ask a factual question and click a `[Paper, p. X]` badge to jump the PDF viewer to page `X`; ask an out-of-scope question to demonstrate explicit abstention.
5. **Multi-Paper Comparison** (`/comparisons`): Select 2+ papers and inspect the 13-dimension matrix (`Reported in source` vs `Not reported`) and cross-paper synthesis.
6. **Literature Review Studio** (`/literature-reviews`): Define a research focus, generate/edit the outline, draft sections, run the deterministic Grounding Audit, and export Markdown + DOCX.

## Known Limitations
- Digital-text PDFs only (scanned image-only PDFs are rejected with `PDF_SCANNED_NO_TEXT`; no OCR).
- Live AI features require valid `CHAT_API_KEY` and `EMBEDDING_API_KEY` credentials.
- Deterministic citation/quote checks verify reference existence and lexical quote presence, not full semantic entailment.
