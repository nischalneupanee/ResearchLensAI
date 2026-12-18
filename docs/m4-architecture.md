# M4 Architecture: Multi-Paper Comparison & Literature Review Studio

## Overview
M4 extends the FastAPI modular monolith and React SPA with two multi-document workflows orchestrated selectively via **LangGraph**:
- `backend/app/modules/workflows/provenance.py` — Shared deterministic provenance validator separating `reference_valid` (`chunk_id`, `document_version_id`, `[page_start, page_end]`) from `quote_verified` (lexical quote presence in chunk text).
- `backend/app/modules/comparison/` — 13-dimension structured paper comparison with 5 explicit status values (`Reported in source`, `Partially reported`, `Not reported`, `Conflicting information across source passages`, `Unable to determine from the supplied text`) and cross-paper synthesis.
- `backend/app/modules/literature_review/` — Staged literature review studio (`evidence_collected` → `outlined` → `drafted` → `audited`) with editable outlines/sections, deterministic grounding audit, and Markdown/DOCX export (`python-docx`).

## Database Tables (`0004_comparison_and_lit_review`)
- `comparisons` & `comparison_sources`
- `literature_reviews`, `literature_review_sources`, & `literature_review_sections`

All tables enforce `user_id` ownership and preserve exact `document_id` + `document_version_id` provenance.
