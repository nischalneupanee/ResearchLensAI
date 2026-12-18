"""Deterministic M4 evaluation runner for Multi-Paper Comparison & Literature Review."""
import json
import uuid
from pathlib import Path
from app.modules.comparison.schemas import COMPARISON_DIMENSIONS, ComparisonStatus
from app.modules.literature_review.audit import run_deterministic_grounding_audit
from app.modules.literature_review.export import export_review_markdown
from app.modules.literature_review.models import (
    LiteratureReview,
    LiteratureReviewSection,
    LiteratureReviewSource,
)
from app.modules.retrieval.service import RetrievedChunk
from app.modules.workflows.provenance import validate_evidence_references


def run_m4_eval(dataset_path: Path) -> dict:
    data = json.loads(dataset_path.read_text(encoding="utf-8"))
    doc_a, ver_a = uuid.uuid4(), uuid.uuid4()
    doc_b, ver_b = uuid.uuid4(), uuid.uuid4()

    c_a = RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=doc_a,
        document_title="Paper A",
        document_version_id=ver_a,
        chunk_index=0,
        section_name="Results",
        page_start=4,
        page_end=4,
        content="Paper A achieved 0.88 Recall@10 on SciFact-Lite.",
    )
    c_b = RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=doc_b,
        document_title="Paper B",
        document_version_id=ver_b,
        chunk_index=0,
        section_name="Results",
        page_start=5,
        page_end=5,
        content="Paper B achieved 0.72 Recall@10; sample size not reported.",
    )
    allowed = {str(c_a.chunk_id): c_a, str(c_b.chunk_id): c_b}

    # 1. Comparison provenance & invalid-citation downgrade check
    valid_prov = validate_evidence_references(
        [{"chunk_id": str(c_a.chunk_id), "page_number": 4, "quote": "0.88 Recall@10"}],
        allowed,
        expected_version_id=ver_a,
    )
    invalid_prov = validate_evidence_references(
        [{"chunk_id": str(uuid.uuid4()), "page_number": 1, "quote": "invented"}],
        allowed,
        expected_version_id=ver_a,
    )

    # 2. Literature review grounding audit checks
    sec_good = LiteratureReviewSection(
        id=uuid.uuid4(),
        review_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        section_order=0,
        heading="Synthesis",
        content="Paper A reported 0.88 Recall@10 while Paper B reported 0.72 Recall@10.",
        citations_json=[
            ref.model_dump(mode="json") for ref in valid_prov.valid_references
        ],
    )
    sec_bad = LiteratureReviewSection(
        id=uuid.uuid4(),
        review_id=sec_good.review_id,
        user_id=sec_good.user_id,
        section_order=1,
        heading="Gaps",
        content="Claiming 99% accuracy without citation.",
        citations_json=[],
    )

    audit_good = run_deterministic_grounding_audit(
        sections=[sec_good],
        allowed_chunks=allowed,
        allowed_doc_ids={doc_a, doc_b},
        allowed_version_ids={ver_a, ver_b},
    )
    audit_bad = run_deterministic_grounding_audit(
        sections=[sec_bad],
        allowed_chunks=allowed,
        allowed_doc_ids={doc_a, doc_b},
        allowed_version_ids={ver_a, ver_b},
    )

    # 3. Export missing-metadata preservation check
    rev = LiteratureReview(
        id=sec_good.review_id,
        user_id=sec_good.user_id,
        title="M4 Eval Review",
        topic="RAG",
        research_question="How do Paper A and B compare?",
    )
    src = LiteratureReviewSource(
        id=uuid.uuid4(),
        review_id=rev.id,
        document_id=doc_b,
        document_version_id=ver_b,
        document_title="Paper B",
        authors_json=[],
        publication_year=None,
        venue=None,
        position=0,
    )
    md = export_review_markdown(rev, [src], [sec_good])

    return {
        "dataset_version": data["dataset_version"],
        "evaluation_mode": "deterministic_m4_pipeline_checks",
        "live_provider_evaluated": False,
        "comparison_dimensions_count": len(COMPARISON_DIMENSIONS),
        "comparison_valid_ref_passed": len(valid_prov.valid_references) == 1
        and valid_prov.valid_references[0].quote_verified,
        "comparison_invalid_ref_rejected": invalid_prov.rejected_count == 1,
        "audit_passed_on_grounded_section": audit_good.passed,
        "audit_caught_ungrounded_section": not audit_bad.passed
        and any(f.category == "missing_citations" for f in audit_bad.findings)
        and any(f.category == "unverified_quantitative_claim" for f in audit_bad.findings),
        "export_preserves_missing_metadata": (
            "Authors not reported" in md and "Year not reported" in md
        ),
    }


if __name__ == "__main__":
    path = Path("/evals/dataset_v1/m4_eval.json")
    if not path.exists():
        path = (
            Path(__file__).resolve().parents[4]
            / "evals"
            / "dataset_v1"
            / "m4_eval.json"
        )
    print(json.dumps(run_m4_eval(path), indent=2))
