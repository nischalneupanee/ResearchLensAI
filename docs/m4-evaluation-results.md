# M4 Evaluation Results (`evals/dataset_v1/m4_eval.json`)

## Methodology
- **Dataset**: `evals/dataset_v1/m4_eval.json` (`m4_v1.0`), covering multi-paper comparison edge cases (missing dimensions, contradictory findings, invalid chunk citations) and literature review grounding audit cases (missing citations, external references, unverified quantitative claims, missing bibliographic metadata).
- **Execution Mode**: Automated unit and FastAPI/PostgreSQL integration tests using deterministic mocked LLM outputs (`call_litellm_chat_json` mocked). Live OpenAI provider calls were **not** executed because API keys are absent in the local environment.

## Verified Results (Deterministic & Integration Tests)
- **Comparison Provenance Downgrade**: Verified that claims citing non-existent `chunk_id`s are deterministically downgraded to `Unable to determine from the supplied text`.
- **Missing Information Preservation**: Verified `Not reported` status and missing bibliographic fields (`Authors not reported`, `Year not reported`, `Venue not reported`) are preserved in both comparison matrices and Markdown/DOCX exports.
- **Grounding Audit Checks**: Verified deterministic detection of `missing_citations`, `invalid_source_reference`, `external_source_reference`, and `unverified_quantitative_claim`.
- **Ownership & Version Isolation**: Verified `404 Not Found` on cross-user comparison/review reads and creation attempts against another user's documents.

## Limitations
- Live LLM semantic quality for comparison extraction, synthesis, and section drafting remains pending until `CHAT_API_KEY` and `EMBEDDING_API_KEY` are configured.
- Deterministic quote and reference checks do not prove semantic entailment.
