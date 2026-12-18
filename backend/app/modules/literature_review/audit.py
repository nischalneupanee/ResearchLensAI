import re
import uuid
from app.modules.literature_review.models import LiteratureReviewSection
from app.modules.literature_review.schemas import AuditFinding, GroundingAuditReport
from app.modules.retrieval.service import RetrievedChunk
from app.modules.workflows.provenance import validate_evidence_references

_QUANT_PATTERN = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:%|percent\b|samples?\b|papers?\b|epochs?\b|ms\b|gb\b|mb\b)",
    re.I,
)


def run_deterministic_grounding_audit(
    *,
    sections: list[LiteratureReviewSection],
    allowed_chunks: dict[str, RetrievedChunk],
    allowed_doc_ids: set[uuid.UUID],
    allowed_version_ids: set[uuid.UUID],
) -> GroundingAuditReport:
    """Run deterministic grounding and provenance audit on saved review sections.

    Explicitly separates deterministic reference/quote/quantitative checks from
    semantic entailment (which requires an LLM judge or human review).
    """
    findings: list[AuditFinding] = []
    total_citations = 0
    valid_refs = 0
    quote_verified = 0

    for sec in sections:
        text = (sec.content or "").strip()
        raw_cits = sec.citations_json or []
        total_citations += len(raw_cits)

        if not text:
            findings.append(
                AuditFinding(
                    severity="warning",
                    category="empty_section",
                    section_heading=sec.heading,
                    message="Section has no drafted content yet.",
                    check_type="deterministic",
                )
            )
            continue

        if not raw_cits:
            findings.append(
                AuditFinding(
                    severity="error",
                    category="missing_citations",
                    section_heading=sec.heading,
                    message="Section contains prose without any attached source citations.",
                    check_type="deterministic",
                )
            )

        prov = validate_evidence_references(raw_cits, allowed_chunks)
        valid_refs += len(prov.valid_references)
        quote_verified += prov.quote_verified_count

        if prov.rejected_count > 0:
            findings.append(
                AuditFinding(
                    severity="error",
                    category="invalid_source_reference",
                    section_heading=sec.heading,
                    message=(
                        f"{prov.rejected_count} citation(s) failed chunk/version/page "
                        "validation against the selected paper collection."
                    ),
                    check_type="deterministic",
                )
            )

        if prov.quote_unverified_count > 0:
            findings.append(
                AuditFinding(
                    severity="warning",
                    category="quote_not_found_in_chunk",
                    section_heading=sec.heading,
                    message=(
                        f"{prov.quote_unverified_count} citation quote(s) could not be "
                        "lexically matched in the cited chunk text."
                    ),
                    check_type="deterministic",
                )
            )

        # Check for external references outside selected collection
        for raw in raw_cits:
            if not isinstance(raw, dict):
                continue
            doc_id_str = raw.get("document_id")
            ver_id_str = raw.get("document_version_id")
            try:
                if doc_id_str and uuid.UUID(str(doc_id_str)) not in allowed_doc_ids:
                    findings.append(
                        AuditFinding(
                            severity="error",
                            category="external_source_reference",
                            section_heading=sec.heading,
                            message="Reference points to a document outside the selected collection.",
                            check_type="deterministic",
                        )
                    )
                if ver_id_str and uuid.UUID(str(ver_id_str)) not in allowed_version_ids:
                    findings.append(
                        AuditFinding(
                            severity="error",
                            category="invalid_document_version",
                            section_heading=sec.heading,
                            message="Reference points to a document version outside the selected collection.",
                            check_type="deterministic",
                        )
                    )
            except ValueError:
                pass

        # Quantitative statements check: if numbers/metrics appear, require >= 1 quote-verified citation
        if _QUANT_PATTERN.search(text) and prov.quote_verified_count == 0:
            findings.append(
                AuditFinding(
                    severity="warning",
                    category="unverified_quantitative_claim",
                    section_heading=sec.heading,
                    message=(
                        "Section contains quantitative metrics/numbers without a "
                        "quote-verified source citation."
                    ),
                    check_type="deterministic",
                )
            )

    has_errors = any(f.severity == "error" for f in findings)
    return GroundingAuditReport(
        passed=not has_errors and len(sections) > 0,
        deterministic_checks_run=[
            "missing_citations",
            "chunk_and_page_reference_validity",
            "selected_collection_boundary",
            "lexical_quote_presence",
            "quantitative_claim_citation_presence",
        ],
        semantic_review_performed=False,
        total_sections_audited=len(sections),
        total_citations_checked=total_citations,
        valid_reference_count=valid_refs,
        quote_verified_count=quote_verified,
        findings=findings,
        limitation_note=(
            "Deterministic audit verifies reference existence, collection boundaries, "
            "page ranges, and lexical quote presence. It does not prove full semantic entailment."
        ),
    )
