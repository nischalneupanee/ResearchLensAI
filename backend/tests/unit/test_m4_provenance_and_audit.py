import uuid
from app.modules.literature_review.audit import run_deterministic_grounding_audit
from app.modules.literature_review.export import export_review_markdown
from app.modules.literature_review.models import (
    LiteratureReview,
    LiteratureReviewSection,
    LiteratureReviewSource,
)
from app.modules.retrieval.service import RetrievedChunk
from app.modules.workflows.provenance import validate_evidence_references


def _chunk(doc_id: uuid.UUID, ver_id: uuid.UUID, content: str, page: int = 3) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=doc_id,
        document_title="Paper A",
        document_version_id=ver_id,
        chunk_index=0,
        section_name="Results",
        page_start=page,
        page_end=page,
        content=content,
    )


def test_provenance_validator_separates_reference_validity_from_quote_presence() -> None:
    doc_id, ver_id = uuid.uuid4(), uuid.uuid4()
    ch = _chunk(doc_id, ver_id, "Hybrid RRF achieved 0.89 Recall@10 on SciFact-Lite.")
    allowed = {str(ch.chunk_id): ch}

    res = validate_evidence_references(
        [
            {"chunk_id": str(ch.chunk_id), "page_number": 3, "quote": "0.89 Recall@10"},
            {"chunk_id": str(ch.chunk_id), "page_number": 99, "quote": "bad page"},
            {"chunk_id": str(uuid.uuid4()), "page_number": 3, "quote": "fake chunk"},
        ],
        allowed,
        expected_version_id=ver_id,
    )
    assert len(res.valid_references) == 1
    assert res.valid_references[0].quote_verified is True
    assert res.rejected_count == 2


def test_grounding_audit_flags_missing_citations_external_refs_and_quant_claims() -> None:
    doc_id, ver_id = uuid.uuid4(), uuid.uuid4()
    other_doc_id = uuid.uuid4()
    ch = _chunk(doc_id, ver_id, "Baseline reached 78% accuracy on the test split.", page=4)
    allowed = {str(ch.chunk_id): ch}

    sec_no_cit = LiteratureReviewSection(
        id=uuid.uuid4(),
        review_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        section_order=0,
        heading="Introduction",
        content="This section claims 95% accuracy without any citation.",
        citations_json=[],
    )
    sec_ext = LiteratureReviewSection(
        id=uuid.uuid4(),
        review_id=sec_no_cit.review_id,
        user_id=sec_no_cit.user_id,
        section_order=1,
        heading="Comparison",
        content="External paper comparison.",
        citations_json=[
            {
                "document_id": str(other_doc_id),
                "document_version_id": str(uuid.uuid4()),
                "chunk_id": str(uuid.uuid4()),
                "page_number": 1,
                "quote": "external",
            }
        ],
    )

    report = run_deterministic_grounding_audit(
        sections=[sec_no_cit, sec_ext],
        allowed_chunks=allowed,
        allowed_doc_ids={doc_id},
        allowed_version_ids={ver_id},
    )
    assert report.passed is False
    categories = {f.category for f in report.findings}
    assert "missing_citations" in categories
    assert "unverified_quantitative_claim" in categories
    assert "external_source_reference" in categories
    assert "invalid_source_reference" in categories


def test_markdown_export_preserves_missing_bibliographic_metadata() -> None:
    rev = LiteratureReview(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        title="Test Review",
        topic="RAG",
        research_question="How does RAG perform?",
    )
    src = LiteratureReviewSource(
        id=uuid.uuid4(),
        review_id=rev.id,
        document_id=uuid.uuid4(),
        document_version_id=uuid.uuid4(),
        document_title="Untitled Paper",
        authors_json=[],
        publication_year=None,
        venue=None,
        position=0,
    )
    sec = LiteratureReviewSection(
        id=uuid.uuid4(),
        review_id=rev.id,
        user_id=rev.user_id,
        section_order=0,
        heading="Synthesis",
        content="Grounded synthesis text.",
        citations_json=[],
    )
    md = export_review_markdown(rev, [src], [sec])
    assert "Authors not reported" in md
    assert "Year not reported" in md
    assert "Venue not reported" in md
