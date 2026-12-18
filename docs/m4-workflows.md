# M4 LangGraph Workflows

## 1. Multi-Paper Comparison (`comparison/graph.py`)
Typed `ComparisonGraphState` executing 3 explicit nodes:
1. `extract_per_paper` — Extracts the 13 standardized dimensions per paper from `<source_chunk>`-delimited passages.
2. `validate_and_normalize` — Deterministically validates all proposed `evidence` references against the paper's `RetrievedChunk`s; downgrades any reported/partial claim with zero valid references to `Unable to determine from the supplied text`.
3. `synthesize_cross_paper` — Generates cross-paper synthesis strictly from the normalized matrix, preserving missing-information markers.

## 2. Literature Review Studio (`literature_review/graph.py` & `audit.py`)
Two typed LangGraph workflows plus deterministic grounding audit:
1. **Outline Graph (`OutlineGraphState`)**: `generate_outline` adapts section headings and paper mappings to the collected `evidence_pool` and user research focus.
2. **Section Draft Graph (`SectionDraftGraphState`)**: `draft_section` → `validate_citations` drafts comparative prose with inline citations and validates all references against `evidence_pool`.
3. **Grounding Audit (`audit.py`)**: Deterministically checks missing citations, invalid chunk/doc/version references, external-collection references, lexical quote presence, and unverified quantitative claims.
