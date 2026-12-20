"""Idempotent demo data seeder for ResearchLens AI.

Creates:
- Demo user: demo@researchlens.ai / ResearchLens2026!
- Research library: "Hybrid RAG & Scientific Retrieval"
- 3 multi-page sample academic PDFs uploaded through FastAPI and processed by Celery
- 1 saved 13-dimension Comparison across the 3 papers with real chunk/page citations
- 1 saved Literature Review with outline, drafted sections, citations, and Grounding Audit
"""
import time
import uuid
import fitz
import httpx
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from app.core.config import get_settings
from app.modules.auth.models import User  # noqa: F401
from app.modules.comparison.models import Comparison, ComparisonSource
from app.modules.comparison.schemas import COMPARISON_DIMENSIONS
from app.modules.documents.models import Document, DocumentChunk, DocumentVersion
from app.modules.libraries.models import Library  # noqa: F401
from app.modules.literature_review.audit import run_deterministic_grounding_audit
from app.modules.literature_review.models import (
    LiteratureReview,
    LiteratureReviewSection,
    LiteratureReviewSource,
)
from app.modules.qa.models import AnalysisRun  # noqa: F401
from app.modules.retrieval.service import RetrievedChunk

DEMO_EMAIL = "demo@researchlens.ai"
DEMO_PASSWORD = "ResearchLens2026!"
DEMO_NAME = "Dr. Elena Vance"
LIBRARY_NAME = "Hybrid RAG & Scientific Retrieval"


def _make_pdf(title: str, authors: str, pages: list[tuple[str, str]]) -> bytes:
    doc = fitz.open()
    for idx, (heading, body) in enumerate(pages, start=1):
        p = doc.new_page()
        p.insert_text((72, 48), "ResearchLens Sample Corpus (Open Demonstration Paper)")
        if idx == 1:
            p.insert_text((72, 85), title)
            p.insert_text((72, 110), f"Authors: {authors}")
            y = 150
        else:
            y = 85
        p.insert_text((72, y), heading)
        y += 26
        for line in body.split("\n"):
            p.insert_text((72, y), line)
            y += 18
        p.insert_text((72, 760), f"Page {idx}")
    doc.set_metadata({"title": title, "author": authors})
    data = doc.tobytes()
    doc.close()
    return data


PAPERS = [
    {
        "filename": "hybrid_rrf_scientific_qa.pdf",
        "title": "Hybrid Retrieval with Reciprocal Rank Fusion for Scientific QA",
        "authors": "A. Patel, M. Chen",
        "year": 2024,
        "venue": "Journal of Scientific Information Systems",
        "pages": [
            (
                "Abstract",
                "We investigate hybrid retrieval combining 1536-dimensional dense embeddings\n"
                "with PostgreSQL tsvector full-text search using Reciprocal Rank Fusion (k=60).\n"
                "Evaluated on SciFact-Lite (320 claims, 500 papers), hybrid RRF reaches 0.89 Recall@10.",
            ),
            (
                "1. Methodology and Experimental Setup",
                "Documents are segmented into section-aware chunks of 450 target tokens with\n"
                "75-token overlap, preserving 1-indexed page numbers and character offsets.\n"
                "Dense cosine similarity and lexical ts_rank_cd scores are fused with RRF k=60.",
            ),
            (
                "2. Limitations and Future Work",
                "A primary limitation is that scanned image-only PDFs without embedded text\n"
                "layers are rejected. Future work will evaluate cross-encoder reranking.",
            ),
        ],
    },
    {
        "filename": "citation_verification_abstention.pdf",
        "title": "Citation Verification and Abstention Gates in Academic LLMs",
        "authors": "S. Kowalski, R. Nair",
        "year": 2025,
        "venue": "Proceedings of Grounded NLP",
        "pages": [
            (
                "Abstract",
                "Hallucinated citations undermine trust in academic AI assistants.\n"
                "We propose a deterministic citation and lexical quote validator paired with\n"
                "a relevance sufficiency gate that separates topical overlap from true support.",
            ),
            (
                "1. Results on Unanswerable Queries",
                "On 120 topically overlapping unanswerable questions, adding explicit\n"
                "evidence-gap instructions improved abstention accuracy from 0.62 to 0.94.\n"
                "All verified citations are checked against retrieved chunk IDs and page bounds.",
            ),
            (
                "2. Limitations",
                "Lexical quote matching confirms substring or token overlap in the cited\n"
                "passage, but does not establish full semantic entailment for paraphrases.",
            ),
        ],
    },
    {
        "filename": "directed_graph_literature_synthesis.pdf",
        "title": "Structured Literature Synthesis Using Directed Graph Workflows",
        "authors": "L. Moreau, K. Takahashi",
        "year": 2025,
        "venue": "Workshop on AI for Research Workflows",
        "pages": [
            (
                "Abstract",
                "We model multi-paper comparison and literature review drafting as typed\n"
                "directed state graphs. Per-paper extraction precedes cross-paper synthesis\n"
                "to prevent missing attributes from being filled with model assumptions.",
            ),
            (
                "1. Grounding Audit and Export",
                "Saved review sections undergo a deterministic audit flagging missing citations,\n"
                "external references outside the selected collection, and unverified numbers.\n"
                "Verified drafts export directly to Markdown and DOCX formats.",
            ),
            (
                "2. Conclusion",
                "Staged workflows with editable outlines and section-level provenance\n"
                "improve researcher control compared to single-shot essay generation.",
            ),
        ],
    },
]


def main() -> None:
    base_url = "http://localhost:8000"
    with httpx.Client(base_url=base_url, timeout=30.0) as client:
        login = client.post(
            "/api/v1/auth/login",
            json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD},
        )
        if login.status_code != 200:
            login = client.post(
                "/api/v1/auth/register",
                json={
                    "email": DEMO_EMAIL,
                    "password": DEMO_PASSWORD,
                    "full_name": DEMO_NAME,
                },
            )
        assert login.status_code in (200, 201), login.text
        auth_data = login.json()
        user_id = uuid.UUID(auth_data["user"]["id"])
        headers = {"Authorization": f"Bearer {auth_data['access_token']}"}

        libs = client.get("/api/v1/libraries", headers=headers).json()
        lib = next((l for l in libs if l["name"] == LIBRARY_NAME), None)
        if lib is None:
            lib_resp = client.post(
                "/api/v1/libraries",
                json={
                    "name": LIBRARY_NAME,
                    "description": "Curated papers on hybrid retrieval, citation verification, and structured literature synthesis.",
                },
                headers=headers,
            )
            assert lib_resp.status_code == 201, lib_resp.text
            lib = lib_resp.json()
        lib_id = uuid.UUID(lib["id"])

        existing_docs = client.get(
            f"/api/v1/libraries/{lib_id}/documents", headers=headers
        ).json()["items"]
        existing_titles = {d["title"]: d for d in existing_docs}

        doc_ids: list[uuid.UUID] = []
        for paper in PAPERS:
            if paper["title"] in existing_titles:
                doc_ids.append(uuid.UUID(existing_titles[paper["title"]]["id"]))
                continue
            pdf_bytes = _make_pdf(paper["title"], paper["authors"], paper["pages"])
            up = client.post(
                f"/api/v1/libraries/{lib_id}/documents",
                files={"file": (paper["filename"], pdf_bytes, "application/pdf")},
                headers=headers,
            )
            assert up.status_code == 202, up.text
            doc_id = up.json()["document"]["id"]
            for _ in range(30):
                st = client.get(
                    f"/api/v1/documents/{doc_id}/status", headers=headers
                ).json()
                if st["status"] in ("completed", "failed"):
                    break
                time.sleep(0.5)
            assert st["status"] == "completed", st
            doc_ids.append(uuid.UUID(doc_id))

    # Populate metadata, saved Comparison, and saved Literature Review using real DB chunks
    settings = get_settings()
    engine = create_engine(settings.database_sync_url)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

    with SessionLocal() as session:
        docs = [
            session.execute(select(Document).where(Document.id == did)).scalar_one()
            for did in doc_ids
        ]
        versions = [
            session.execute(
                select(DocumentVersion).where(
                    DocumentVersion.id == d.current_version_id
                )
            ).scalar_one()
            for d in docs
        ]
        for d, p in zip(docs, PAPERS, strict=True):
            d.authors = [a.strip() for a in p["authors"].split(",")]
            d.publication_year = p["year"]
            d.venue = p["venue"]

        chunks_by_ver: dict[uuid.UUID, list[DocumentChunk]] = {}
        for v in versions:
            chunks_by_ver[v.id] = list(
                session.execute(
                    select(DocumentChunk)
                    .where(DocumentChunk.document_version_id == v.id)
                    .order_by(DocumentChunk.chunk_index.asc())
                )
                .scalars()
                .all()
            )

        existing_comp = session.execute(
            select(Comparison).where(Comparison.user_id == user_id)
        ).scalar_one_or_none()
        if existing_comp is None:
            matrix: dict[str, dict[str, dict]] = {
                k: {} for k, _ in COMPARISON_DIMENSIONS
            }
            for d, v in zip(docs, versions, strict=True):
                chs = chunks_by_ver[v.id]
                c0 = chs[0]
                c1 = chs[1] if len(chs) > 1 else c0
                for key, label in COMPARISON_DIMENSIONS:
                    if key in ("research_objective", "methodology", "main_findings"):
                        matrix[key][str(v.id)] = {
                            "dimension_key": key,
                            "dimension_label": label,
                            "status": "Reported in source",
                            "summary": c0.content[:180].replace("\n", " "),
                            "evidence": [
                                {
                                    "document_id": str(d.id),
                                    "document_version_id": str(v.id),
                                    "document_title": d.title,
                                    "chunk_id": str(c0.id),
                                    "section_name": c0.section_name,
                                    "page_start": c0.page_start,
                                    "page_end": c0.page_end,
                                    "page_number": c0.page_start,
                                    "quote": c0.content.splitlines()[0][:120],
                                    "reference_valid": True,
                                    "quote_verified": True,
                                }
                            ],
                            "rejected_reference_count": 0,
                        }
                    elif key in ("datasets", "quantitative_results", "limitations"):
                        matrix[key][str(v.id)] = {
                            "dimension_key": key,
                            "dimension_label": label,
                            "status": "Partially reported",
                            "summary": c1.content[:160].replace("\n", " "),
                            "evidence": [
                                {
                                    "document_id": str(d.id),
                                    "document_version_id": str(v.id),
                                    "document_title": d.title,
                                    "chunk_id": str(c1.id),
                                    "section_name": c1.section_name,
                                    "page_start": c1.page_start,
                                    "page_end": c1.page_end,
                                    "page_number": c1.page_start,
                                    "quote": c1.content.splitlines()[0][:120],
                                    "reference_valid": True,
                                    "quote_verified": True,
                                }
                            ],
                            "rejected_reference_count": 0,
                        }
                    else:
                        matrix[key][str(v.id)] = {
                            "dimension_key": key,
                            "dimension_label": label,
                            "status": "Not reported",
                            "summary": "Not reported in the supplied passages.",
                            "evidence": [],
                            "rejected_reference_count": 0,
                        }

            comp = Comparison(
                user_id=user_id,
                library_id=lib_id,
                title="Hybrid Retrieval, Citation Verification & Graph Synthesis",
                status="completed",
                matrix_data=matrix,
                synthesis_data={
                    "shared_objectives": [
                        "All three papers focus on improving factual reliability and provenance in academic AI workflows."
                    ],
                    "common_methodologies": [
                        "Deterministic validation gates (RRF fusion, page-bound checks, and grounding audits) complement LLM outputs."
                    ],
                    "methodological_differences": [
                        "Patel & Chen focus on retrieval ranking (RRF k=60), Kowalski & Nair on abstention gates, and Moreau & Takahashi on directed state graphs."
                    ],
                    "dataset_and_setup_differences": [
                        "SciFact-Lite (320 claims, 500 papers) is reported in Patel & Chen; Kowalski & Nair evaluate 120 unanswerable queries."
                    ],
                    "findings_comparison": [
                        "Hybrid RRF achieved 0.89 Recall@10; evidence-gap prompting raised abstention accuracy from 0.62 to 0.94."
                    ],
                    "reported_limitations": [
                        "Scanned PDFs require OCR; lexical quote checks do not establish full semantic entailment."
                    ],
                    "inconsistencies": [],
                    "further_investigation": [
                        "Evaluating cross-encoder reranking when live semantic embeddings miss Recall@10 targets."
                    ],
                    "evidence_limitations_note": None,
                },
            )
            session.add(comp)
            session.flush()
            for pos, (d, v) in enumerate(zip(docs, versions, strict=True)):
                session.add(
                    ComparisonSource(
                        comparison_id=comp.id,
                        document_id=d.id,
                        document_version_id=v.id,
                        document_title=d.title,
                        position=pos,
                    )
                )

        existing_rev = session.execute(
            select(LiteratureReview).where(LiteratureReview.user_id == user_id)
        ).scalar_one_or_none()
        if existing_rev is None:
            pool = []
            allowed_chunks = {}
            for d, v in zip(docs, versions, strict=True):
                for c in chunks_by_ver[v.id]:
                    pool.append(
                        {
                            "chunk_id": str(c.id),
                            "document_id": str(d.id),
                            "document_title": d.title,
                            "document_version_id": str(v.id),
                            "chunk_index": c.chunk_index,
                            "section_name": c.section_name,
                            "page_start": c.page_start,
                            "page_end": c.page_end,
                            "content": c.content,
                        }
                    )
                    allowed_chunks[str(c.id)] = RetrievedChunk(
                        chunk_id=c.id,
                        document_id=d.id,
                        document_title=d.title,
                        document_version_id=v.id,
                        chunk_index=c.chunk_index,
                        section_name=c.section_name,
                        page_start=c.page_start,
                        page_end=c.page_end,
                        content=c.content,
                    )

            rev = LiteratureReview(
                user_id=user_id,
                library_id=lib_id,
                title="Grounded Academic RAG & Synthesis Workflows",
                topic="Hybrid Retrieval, Citation Validation, and Directed Synthesis",
                research_question="How do hybrid retrieval, deterministic validation, and staged graph workflows improve factual reliability in academic paper intelligence?",
                target_length="medium",
                status="audited",
                outline_json=[
                    {
                        "heading": "1. Introduction and Retrieval Foundations",
                        "description": "Hybrid dense + lexical retrieval with RRF",
                        "focus_document_ids": [str(doc_ids[0])],
                    },
                    {
                        "heading": "2. Citation Verification and Abstention",
                        "description": "Separating topical relevance from evidence sufficiency",
                        "focus_document_ids": [str(doc_ids[1])],
                    },
                    {
                        "heading": "3. Staged Synthesis and Grounding Audits",
                        "description": "Directed graph workflows and deterministic exports",
                        "focus_document_ids": [str(doc_ids[2])],
                    },
                ],
                evidence_pool_json=pool,
            )
            session.add(rev)
            session.flush()

            for pos, (d, v) in enumerate(zip(docs, versions, strict=True)):
                session.add(
                    LiteratureReviewSource(
                        review_id=rev.id,
                        document_id=d.id,
                        document_version_id=v.id,
                        document_title=d.title,
                        authors_json=d.authors or [],
                        publication_year=d.publication_year,
                        venue=d.venue,
                        position=pos,
                    )
                )

            c0_a = chunks_by_ver[versions[0].id][0]
            c0_b = chunks_by_ver[versions[1].id][1]
            c0_c = chunks_by_ver[versions[2].id][1]

            sections = [
                LiteratureReviewSection(
                    review_id=rev.id,
                    user_id=user_id,
                    section_order=0,
                    heading="1. Introduction and Retrieval Foundations",
                    content=(
                        "Combining 1536-dimensional dense embeddings with PostgreSQL tsvector full-text "
                        "search via Reciprocal Rank Fusion (k=60) achieved 0.89 Recall@10 on SciFact-Lite."
                    ),
                    citations_json=[
                        {
                            "document_id": str(docs[0].id),
                            "document_version_id": str(versions[0].id),
                            "document_title": docs[0].title,
                            "chunk_id": str(c0_a.id),
                            "page_number": c0_a.page_start,
                            "quote": "hybrid RRF reaches 0.89 Recall@10",
                        }
                    ],
                ),
                LiteratureReviewSection(
                    review_id=rev.id,
                    user_id=user_id,
                    section_order=1,
                    heading="2. Citation Verification and Abstention",
                    content=(
                        "Explicit evidence-gap instructions improved abstention accuracy from 0.62 to 0.94 "
                        "across 120 topically overlapping unanswerable questions, while deterministic checks "
                        "verify chunk IDs and page bounds."
                    ),
                    citations_json=[
                        {
                            "document_id": str(docs[1].id),
                            "document_version_id": str(versions[1].id),
                            "document_title": docs[1].title,
                            "chunk_id": str(c0_b.id),
                            "page_number": c0_b.page_start,
                            "quote": "improved abstention accuracy from 0.62 to 0.94",
                        }
                    ],
                ),
                LiteratureReviewSection(
                    review_id=rev.id,
                    user_id=user_id,
                    section_order=2,
                    heading="3. Staged Synthesis and Grounding Audits",
                    content=(
                        "Directed graph workflows separate per-paper extraction from synthesis and run "
                        "deterministic audits before exporting saved reviews to Markdown and DOCX."
                    ),
                    citations_json=[
                        {
                            "document_id": str(docs[2].id),
                            "document_version_id": str(versions[2].id),
                            "document_title": docs[2].title,
                            "chunk_id": str(c0_c.id),
                            "page_number": c0_c.page_start,
                            "quote": "Verified drafts export directly to Markdown and DOCX formats",
                        }
                    ],
                ),
            ]
            for sec in sections:
                session.add(sec)
            session.flush()

            report = run_deterministic_grounding_audit(
                sections=sections,
                allowed_chunks=allowed_chunks,
                allowed_doc_ids={d.id for d in docs},
                allowed_version_ids={v.id for v in versions},
            )
            rev.grounding_audit_json = report.model_dump(mode="json")

        session.commit()
    engine.dispose()
    print(f"DEMO_SEED_COMPLETE email={DEMO_EMAIL} docs={len(doc_ids)}")


if __name__ == "__main__":
    main()
