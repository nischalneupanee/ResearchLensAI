# Deterministic Citation Validation (M3)

`validate_qa_output` (`backend/app/modules/qa/citation_validator.py`) enforces strict citation integrity on every Q&A response:

1. **Chunk Existence**: Every `chunk_id` proposed by the model must exist in the exact `retrieved_chunks` list supplied to that request. Unknown or fabricated UUIDs are rejected.
2. **Page Bounds**: Every proposed `page_number` must satisfy `chunk.page_start <= page_number <= chunk.page_end`. Out-of-bounds pages are rejected.
3. **Canonical Metadata**: `document_id`, `document_title`, `document_version_id`, `section_name`, `page_start`, and `page_end` are populated from the verified database record, never from LLM output.
4. **Fact Filtering & Abstention**: Any `source_supported_facts` entry whose citations all fail validation is dropped. If zero verified facts remain, `insufficient_evidence` is forced to `true` and `interpretation` is cleared.
