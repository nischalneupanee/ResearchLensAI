import re
import uuid
from pydantic import BaseModel, Field
from app.modules.retrieval.service import RetrievedChunk


class VerifiedCitation(BaseModel):
    document_id: uuid.UUID
    document_title: str
    document_version_id: uuid.UUID
    chunk_id: uuid.UUID
    section_name: str
    page_start: int
    page_end: int
    page_number: int
    quote: str


class VerifiedFact(BaseModel):
    statement: str
    citations: list[VerifiedCitation]


class ValidatedQAResult(BaseModel):
    insufficient_evidence: bool
    answer_summary: str
    evidence_gaps: str | None = None
    source_supported_facts: list[VerifiedFact] = Field(default_factory=list)
    interpretation: str | None = None
    citations: list[VerifiedCitation] = Field(default_factory=list)
    rejected_citation_count: int = 0
    excluded_claim_count: int = 0


def _normalize_for_match(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _quote_supported_in_chunk(quote: str, chunk_content: str) -> bool:
    """Heuristic check that a proposed quote exists in the cited chunk text.

    Note: This verifies lexical quote presence, not full semantic entailment.
    """
    norm_quote = _normalize_for_match(quote)
    if not norm_quote or len(norm_quote) < 6:
        return False
    norm_content = _normalize_for_match(chunk_content)
    if norm_quote in norm_content:
        return True
    # Allow minor punctuation differences via alphanumeric token overlap (>= 80%)
    q_tokens = set(re.findall(r"[a-z0-9]+", norm_quote))
    c_tokens = set(re.findall(r"[a-z0-9]+", norm_content))
    if not q_tokens:
        return False
    return (len(q_tokens & c_tokens) / len(q_tokens)) >= 0.80


def validate_qa_output(
    raw_payload: dict,
    retrieved_chunks: list[RetrievedChunk],
) -> ValidatedQAResult:
    """Deterministically validate LLM-proposed citations and quotes against retrieved chunks."""
    insufficient_proposed = bool(raw_payload.get("insufficient_evidence", False))
    answer_summary = str(raw_payload.get("answer_summary") or "").strip()
    raw_gaps = raw_payload.get("evidence_gaps")
    evidence_gaps = str(raw_gaps).strip() if raw_gaps else None

    if insufficient_proposed:
        if not answer_summary:
            answer_summary = (
                evidence_gaps
                or "The retrieved passages do not contain sufficient evidence to answer this question."
            )
        return ValidatedQAResult(
            insufficient_evidence=True,
            answer_summary=answer_summary,
            evidence_gaps=evidence_gaps,
            source_supported_facts=[],
            interpretation=None,
            citations=[],
            rejected_citation_count=0,
            excluded_claim_count=len(raw_payload.get("source_supported_facts") or []),
        )

    chunk_lookup: dict[str, RetrievedChunk] = {
        str(ch.chunk_id): ch for ch in retrieved_chunks
    }

    raw_facts = raw_payload.get("source_supported_facts") or []
    verified_facts: list[VerifiedFact] = []
    all_citations: list[VerifiedCitation] = []
    seen_citation_keys: set[tuple[str, int]] = set()
    rejected_count = 0
    excluded_claim_count = 0

    for item in raw_facts:
        if not isinstance(item, dict):
            continue
        statement = str(item.get("statement") or "").strip()
        if not statement:
            continue

        valid_for_fact: list[VerifiedCitation] = []
        for raw_cit in item.get("citations") or []:
            if not isinstance(raw_cit, dict):
                rejected_count += 1
                continue
            cid_str = str(raw_cit.get("chunk_id") or "").strip()
            chunk = chunk_lookup.get(cid_str)
            if chunk is None:
                rejected_count += 1
                continue

            try:
                page_num = int(raw_cit.get("page_number", chunk.page_start))
            except (TypeError, ValueError):
                rejected_count += 1
                continue

            if not (chunk.page_start <= page_num <= chunk.page_end):
                rejected_count += 1
                continue

            quote = str(raw_cit.get("quote") or "").strip()[:350]
            if not _quote_supported_in_chunk(quote, chunk.content):
                rejected_count += 1
                continue

            verified = VerifiedCitation(
                document_id=chunk.document_id,
                document_title=chunk.document_title,
                document_version_id=chunk.document_version_id,
                chunk_id=chunk.chunk_id,
                section_name=chunk.section_name,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                page_number=page_num,
                quote=quote,
            )
            valid_for_fact.append(verified)
            key = (cid_str, page_num)
            if key not in seen_citation_keys:
                seen_citation_keys.add(key)
                all_citations.append(verified)

        if valid_for_fact:
            verified_facts.append(
                VerifiedFact(statement=statement, citations=valid_for_fact)
            )
        else:
            excluded_claim_count += 1

    insufficient = False
    interpretation = raw_payload.get("interpretation")
    interpretation_str = str(interpretation).strip() if interpretation else None

    if not verified_facts:
        insufficient = True
        if not answer_summary or excluded_claim_count > 0:
            answer_summary = (
                "The uploaded documents do not provide enough verified evidence "
                "to support a factual answer to this question."
            )
        interpretation_str = None

    return ValidatedQAResult(
        insufficient_evidence=insufficient,
        answer_summary=answer_summary,
        evidence_gaps=evidence_gaps,
        source_supported_facts=verified_facts,
        interpretation=interpretation_str,
        citations=all_citations,
        rejected_citation_count=rejected_count,
        excluded_claim_count=excluded_claim_count,
    )
