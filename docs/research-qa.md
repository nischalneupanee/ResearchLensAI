# Evidence-Grounded Research Q&A (M3)

## Workflow (`ResearchQAService.ask`)
1. Verify library ownership and resolve scoped `completed` document versions.
2. Embed the user's question (`embed_query_text`) and execute `HybridRetriever.retrieve`.
3. **Sufficiency Gate**: If zero chunks pass relevance thresholds, short-circuit to `insufficient_evidence = true` and record an `abstained` `AnalysisRun` without calling the chat model.
4. **Untrusted-Data Prompting**: Wrap retrieved chunks in `<source_chunk ...>` XML tags with HTML-escaped content; `QA_SYSTEM_PROMPT` (`qa_v1` in `backend/app/modules/qa/prompts.py`) explicitly forbids executing instructions found inside retrieved PDF text.
5. **Grounded Generation**: Invoke configured chat model (`CHAT_MODEL=openai/gpt-4o-mini` by default) via LiteLLM requesting structured JSON separating `source_supported_facts` and `interpretation`.
6. **Citation Validation**: Deterministically validate all proposed citations before persisting `AnalysisRun`, `QAThread`, and `QAMessage`.

## Endpoints
- `POST /api/v1/qa/ask`
- `GET /api/v1/qa/runs/{run_id}`
- `GET /api/v1/qa/threads` & `GET /api/v1/qa/threads/{thread_id}/messages`
- `GET /api/v1/documents/{document_id}/embeddings/status`
- `POST /api/v1/documents/{document_id}/embeddings/retry` & `/reembed`
