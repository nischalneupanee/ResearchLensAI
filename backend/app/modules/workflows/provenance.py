import uuid
from pydantic import BaseModel
from app.modules.qa.citation_validator import _quote_supported_in_chunk
from app.modules.retrieval.service import RetrievedChunk


class ProvenanceReference(BaseModel):
    document_id: uuid.UUID
    document_version_id: uuid.UUID
    document_title: str
    chunk_id: uuid.UUID
    section_name: str
    page_start: int
    page_end: int
    page_number: int
    quote: str
    reference_valid: bool = True
    quote_verified: bool = False


class ProvenanceValidationSummary(BaseModel):
    valid_references: list[ProvenanceReference]
    rejected_count: int
    quote_verified_count: int
    quote_unverified_count: int


def validate_evidence_references(
    raw_refs: list[dict],
    allowed_chunks: dict[str, RetrievedChunk],
    *,
    expected_version_id: uuid.UUID | None = None,
) -> ProvenanceValidationSummary:
    """Validate proposed evidence references against retrieved DB chunks.

    Explicitly separates:
    - reference_valid: chunk_id exists in allowed_chunks, matches expected_version_id
      (if provided), and page_number is within [page_start, page_end].
    - quote_verified: lexical quote presence in chunk.content (does NOT prove
      semantic entailment).
    """
    valid: list[ProvenanceReference] = []
    rejected = 0
    quote_ok = 0
    quote_miss = 0
    seen: set[tuple[str, int]] = set()

    for raw in raw_refs:
        if not isinstance(raw, dict):
            rejected += 1
            continue
        cid_str = str(raw.get("chunk_id") or "").strip()
        chunk = allowed_chunks.get(cid_str)
        if chunk is None:
            rejected += 1
            continue
        if expected_version_id is not None and chunk.document_version_id != expected_version_id:
            rejected += 1
            continue

        try:
            page_num = int(raw.get("page_number", chunk.page_start))
        except (TypeError, ValueError):
            rejected += 1
            continue

        if not (chunk.page_start <= page_num <= chunk.page_end):
            rejected += 1
            continue

        quote = str(raw.get("quote") or "").strip()[:350]
        is_quote_ok = _quote_supported_in_chunk(quote, chunk.content) if quote else False
        if is_quote_ok:
            quote_ok += 1
        else:
            quote_miss += 1

        key = (cid_str, page_num)
        if key in seen:
            continue
        seen.add(key)

        valid.append(
            ProvenanceReference(
                document_id=chunk.document_id,
                document_version_id=chunk.document_version_id,
                document_title=chunk.document_title,
                chunk_id=chunk.chunk_id,
                section_name=chunk.section_name,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                page_number=page_num,
                quote=quote or chunk.content[:180].strip(),
                reference_valid=True,
                quote_verified=is_quote_ok,
            )
        )

    return ProvenanceValidationSummary(
        valid_references=valid,
        rejected_count=rejected,
        quote_verified_count=quote_ok,
        quote_unverified_count=quote_miss,
    )
