# Chunking Strategy (M2)

`backend/app/modules/ingestion/chunker.py` splits extracted `PageContent[]` into section-aware, page-indexed `TextChunk`s without model calls:

1. **Section Detection**: Deterministic regex matching on short paragraph-leading lines identifies standard academic headings (`Abstract`, `Introduction`, `Background`, `Related Work`, `Methodology`, `Experiments`, `Results`, `Discussion`, `Conclusion`, `References`, `Appendix`).
2. **Paragraph & Sentence Boundaries**: Paragraphs are accumulated up to `CHUNK_TARGET_TOKENS` (`450`). Oversized paragraphs are split on sentence boundaries.
3. **Overlap & Minimum Size**: Within the same section, trailing segments up to `CHUNK_OVERLAP_TOKENS` (`75`) are carried into the next chunk. Small trailing fragments (`< CHUNK_MIN_TOKENS` = `40`) in the same section are merged into the previous chunk.
4. **Traceability**: Every persisted `DocumentChunk` records `chunk_index`, `section_name`, `page_start`, `page_end`, `char_start`, `char_end`, and `token_count`. Embeddings are deferred to M3.
