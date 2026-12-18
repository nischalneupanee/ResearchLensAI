import re
import uuid
from fastapi import status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.llm import get_chat_provider_config
from app.modules.documents.models import Document, DocumentChunk, DocumentVersion
from app.modules.embeddings.service import EmbedderFn, call_litellm_embeddings, embed_query_text
from app.modules.literature_review.audit import run_deterministic_grounding_audit
from app.modules.literature_review.export import (
    export_review_docx,
    export_review_markdown,
)
from app.modules.literature_review.graph import (
    build_outline_graph,
    build_section_draft_graph,
)
from app.modules.literature_review.models import (
    LiteratureReview,
    LiteratureReviewSection,
    LiteratureReviewSource,
)
from app.modules.literature_review.prompts import LIT_REVIEW_PROMPT_VERSION
from app.modules.literature_review.schemas import (
    LiteratureReviewCreateRequest,
    LiteratureReviewRead,
    LiteratureReviewSectionRead,
    LiteratureReviewSourceRead,
    OutlineUpdateRequest,
    SectionUpdateRequest,
)
from app.modules.qa.models import AnalysisRun
from app.modules.qa.service import ChatCompleterFn, call_litellm_chat_json
from app.modules.retrieval.service import HybridRetriever, RetrievedChunk


class LiteratureReviewService:
    """Ownership-enforced staged Literature Review Studio service."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        settings: Settings | None = None,
        embedder: EmbedderFn | None = None,
        completer: ChatCompleterFn | None = None,
    ) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self.retriever = HybridRetriever(session, self.settings)
        self.embedder = embedder or call_litellm_embeddings
        self.completer = completer or call_litellm_chat_json

    async def _require_review(
        self, review_id: uuid.UUID, user_id: uuid.UUID
    ) -> LiteratureReview:
        review = (
            await self.session.execute(
                select(LiteratureReview).where(
                    LiteratureReview.id == review_id,
                    LiteratureReview.user_id == user_id,
                )
            )
        ).scalar_one_or_none()
        if review is None:
            raise AppError(
                code="LITERATURE_REVIEW_NOT_FOUND",
                message="Literature review not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return review

    async def _load_sources(
        self, review_id: uuid.UUID
    ) -> list[LiteratureReviewSource]:
        return list(
            (
                await self.session.execute(
                    select(LiteratureReviewSource)
                    .where(LiteratureReviewSource.review_id == review_id)
                    .order_by(LiteratureReviewSource.position.asc())
                )
            )
            .scalars()
            .all()
        )

    async def _load_sections(
        self, review_id: uuid.UUID
    ) -> list[LiteratureReviewSection]:
        return list(
            (
                await self.session.execute(
                    select(LiteratureReviewSection)
                    .where(LiteratureReviewSection.review_id == review_id)
                    .order_by(LiteratureReviewSection.section_order.asc())
                )
            )
            .scalars()
            .all()
        )

    @staticmethod
    def _to_read(
        review: LiteratureReview,
        sources: list[LiteratureReviewSource],
        sections: list[LiteratureReviewSection],
    ) -> LiteratureReviewRead:
        return LiteratureReviewRead(
            id=review.id,
            title=review.title,
            library_id=review.library_id,
            analysis_run_id=review.analysis_run_id,
            topic=review.topic,
            research_question=review.research_question,
            scope_notes=review.scope_notes,
            target_length=review.target_length,
            status=review.status,
            sources=[LiteratureReviewSourceRead.model_validate(s) for s in sources],
            outline_json=review.outline_json or [],
            evidence_count=len(review.evidence_pool_json or []),
            sections=[
                LiteratureReviewSectionRead.model_validate(sec) for sec in sections
            ],
            grounding_audit_json=review.grounding_audit_json or {},
            error_message=review.error_message,
            created_at=review.created_at,
            updated_at=review.updated_at,
        )

    async def _resolve_owned_ready_papers(
        self, user_id: uuid.UUID, document_ids: list[uuid.UUID]
    ) -> list[tuple[Document, DocumentVersion]]:
        unique_ids = list(dict.fromkeys(document_ids))
        if len(unique_ids) < self.settings.literature_review_min_papers:
            raise AppError(
                code="TOO_FEW_PAPERS",
                message=f"Select at least {self.settings.literature_review_min_papers} papers.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if len(unique_ids) > self.settings.literature_review_max_papers:
            raise AppError(
                code="TOO_MANY_PAPERS",
                message=f"Select at most {self.settings.literature_review_max_papers} papers.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        rows = (
            await self.session.execute(
                select(Document, DocumentVersion)
                .join(
                    DocumentVersion,
                    DocumentVersion.id == Document.current_version_id,
                )
                .where(
                    Document.id.in_(unique_ids),
                    Document.user_id == user_id,
                    DocumentVersion.user_id == user_id,
                )
            )
        ).all()
        by_id = {d.id: (d, v) for d, v in rows}
        ordered: list[tuple[Document, DocumentVersion]] = []
        for did in unique_ids:
            pair = by_id.get(did)
            if pair is None:
                raise AppError(
                    code="DOCUMENT_NOT_FOUND",
                    message="One or more selected documents were not found.",
                    status_code=status.HTTP_404_NOT_FOUND,
                )
            doc, ver = pair
            if ver.status != "completed":
                raise AppError(
                    code="DOCUMENT_NOT_READY",
                    message=f'Document "{doc.title}" is not yet processed ({ver.status}).',
                    status_code=status.HTTP_409_CONFLICT,
                )
            ordered.append((doc, ver))
        return ordered

    async def _collect_evidence_pool(
        self,
        *,
        user_id: uuid.UUID,
        query_text: str,
        pairs: list[tuple[Document, DocumentVersion]],
    ) -> list[RetrievedChunk]:
        version_ids = [ver.id for _, ver in pairs]
        query_vec: list[float] | None = None
        embed_model: str | None = None
        if self.settings.embedding_api_key:
            query_vec, embed_model = embed_query_text(
                query_text, settings=self.settings, embedder=self.embedder
            )
        retrieved = await self.retriever.retrieve(
            user_id=user_id,
            query=query_text,
            query_vector=query_vec,
            version_ids=version_ids,
            embedding_model=embed_model,
        )
        if retrieved:
            return retrieved

        # Fallback to top chunks per paper when lexical query is broad or unembedded
        fallback: list[RetrievedChunk] = []
        for doc, ver in pairs:
            rows = list(
                (
                    await self.session.execute(
                        select(DocumentChunk)
                        .where(
                            DocumentChunk.document_version_id == ver.id,
                            DocumentChunk.user_id == user_id,
                        )
                        .order_by(DocumentChunk.chunk_index.asc())
                        .limit(4)
                    )
                )
                .scalars()
                .all()
            )
            for c in rows:
                fallback.append(
                    RetrievedChunk(
                        chunk_id=c.id,
                        document_id=doc.id,
                        document_title=doc.title,
                        document_version_id=ver.id,
                        chunk_index=c.chunk_index,
                        section_name=c.section_name,
                        page_start=c.page_start,
                        page_end=c.page_end,
                        content=c.content,
                    )
                )
        return fallback

    @staticmethod
    def _pool_to_retrieved(pool_json: list[dict]) -> list[RetrievedChunk]:
        return [
            RetrievedChunk(
                chunk_id=uuid.UUID(item["chunk_id"]),
                document_id=uuid.UUID(item["document_id"]),
                document_title=item["document_title"],
                document_version_id=uuid.UUID(item["document_version_id"]),
                chunk_index=int(item.get("chunk_index", 0)),
                section_name=item["section_name"],
                page_start=int(item["page_start"]),
                page_end=int(item["page_end"]),
                content=item["content"],
            )
            for item in pool_json
        ]

    async def create_review(
        self, user_id: uuid.UUID, payload: LiteratureReviewCreateRequest
    ) -> LiteratureReviewRead:
        pairs = await self._resolve_owned_ready_papers(user_id, payload.document_ids)
        evidence = await self._collect_evidence_pool(
            user_id=user_id,
            query_text=f"{payload.topic} {payload.research_question}",
            pairs=pairs,
        )
        if not evidence:
            raise AppError(
                code="INSUFFICIENT_EVIDENCE",
                message="No usable text chunks were found in the selected papers.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        review = LiteratureReview(
            user_id=user_id,
            library_id=payload.library_id,
            title=payload.title.strip(),
            topic=payload.topic.strip(),
            research_question=payload.research_question.strip(),
            scope_notes=payload.scope_notes.strip() if payload.scope_notes else None,
            target_length=payload.target_length,
            status="evidence_collected",
            evidence_pool_json=[
                {
                    "chunk_id": str(c.chunk_id),
                    "document_id": str(c.document_id),
                    "document_title": c.document_title,
                    "document_version_id": str(c.document_version_id),
                    "chunk_index": c.chunk_index,
                    "section_name": c.section_name,
                    "page_start": c.page_start,
                    "page_end": c.page_end,
                    "content": c.content,
                }
                for c in evidence
            ],
        )
        self.session.add(review)
        await self.session.flush()

        sources: list[LiteratureReviewSource] = []
        for pos, (doc, ver) in enumerate(pairs):
            src = LiteratureReviewSource(
                review_id=review.id,
                document_id=doc.id,
                document_version_id=ver.id,
                document_title=doc.title,
                authors_json=doc.authors or [],
                publication_year=doc.publication_year,
                venue=doc.venue,
                position=pos,
            )
            self.session.add(src)
            sources.append(src)

        await self.session.commit()
        await self.session.refresh(review)
        return self._to_read(review, sources, [])

    async def list_reviews(
        self, user_id: uuid.UUID, *, limit: int = 20, offset: int = 0
    ) -> list[LiteratureReviewRead]:
        reviews = list(
            (
                await self.session.execute(
                    select(LiteratureReview)
                    .where(LiteratureReview.user_id == user_id)
                    .order_by(LiteratureReview.created_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )
            .scalars()
            .all()
        )
        out: list[LiteratureReviewRead] = []
        for r in reviews:
            sources = await self._load_sources(r.id)
            sections = await self._load_sections(r.id)
            out.append(self._to_read(r, sources, sections))
        return out

    async def get_review(
        self, review_id: uuid.UUID, user_id: uuid.UUID
    ) -> LiteratureReviewRead:
        review = await self._require_review(review_id, user_id)
        sources = await self._load_sources(review.id)
        sections = await self._load_sections(review.id)
        return self._to_read(review, sources, sections)

    async def generate_outline(
        self, review_id: uuid.UUID, user_id: uuid.UUID
    ) -> LiteratureReviewRead:
        review = await self._require_review(review_id, user_id)
        sources = await self._load_sources(review.id)
        chat_cfg = get_chat_provider_config(self.settings)
        evidence_chunks = self._pool_to_retrieved(review.evidence_pool_json or [])

        graph = build_outline_graph(self.completer)
        state = graph.invoke(
            {
                "topic": review.topic,
                "research_question": review.research_question,
                "scope_notes": review.scope_notes,
                "target_length": review.target_length,
                "sources": [
                    {
                        "document_id": str(s.document_id),
                        "document_title": s.document_title,
                    }
                    for s in sources
                ],
                "evidence_chunks": evidence_chunks,
                "model_name": chat_cfg.model,
                "api_key": chat_cfg.api_key,
                "api_base": chat_cfg.api_base,
                "outline": [],
                "input_tokens": 0,
                "output_tokens": 0,
            }
        )

        run = AnalysisRun(
            user_id=user_id,
            workflow_type="literature_review_outline",
            model_name=chat_cfg.model,
            prompt_version=LIT_REVIEW_PROMPT_VERSION,
            input_tokens=state.get("input_tokens", 0),
            output_tokens=state.get("output_tokens", 0),
            status="completed",
            metadata_json={"review_id": str(review.id)},
        )
        self.session.add(run)
        await self.session.flush()

        review.analysis_run_id = run.id
        review.outline_json = state["outline"]
        review.status = "outlined"

        # Reset sections to match new outline
        await self.session.execute(
            delete(LiteratureReviewSection).where(
                LiteratureReviewSection.review_id == review.id
            )
        )
        new_sections: list[LiteratureReviewSection] = []
        for idx, item in enumerate(state["outline"]):
            sec = LiteratureReviewSection(
                review_id=review.id,
                user_id=user_id,
                section_order=idx,
                heading=item["heading"],
                content="",
                citations_json=[],
            )
            self.session.add(sec)
            new_sections.append(sec)

        await self.session.commit()
        await self.session.refresh(review)
        return self._to_read(review, sources, new_sections)

    async def update_outline(
        self, review_id: uuid.UUID, user_id: uuid.UUID, payload: OutlineUpdateRequest
    ) -> LiteratureReviewRead:
        review = await self._require_review(review_id, user_id)
        sources = await self._load_sources(review.id)
        outline_data = [item.model_dump(mode="json") for item in payload.outline]
        review.outline_json = outline_data
        review.status = "outlined"

        existing_sections = await self._load_sections(review.id)
        existing_by_heading = {s.heading: s for s in existing_sections}

        await self.session.execute(
            delete(LiteratureReviewSection).where(
                LiteratureReviewSection.review_id == review.id
            )
        )
        updated_sections: list[LiteratureReviewSection] = []
        for idx, item in enumerate(outline_data):
            prev = existing_by_heading.get(item["heading"])
            sec = LiteratureReviewSection(
                review_id=review.id,
                user_id=user_id,
                section_order=idx,
                heading=item["heading"],
                content=prev.content if prev else "",
                citations_json=prev.citations_json if prev else [],
                is_user_edited=prev.is_user_edited if prev else False,
            )
            self.session.add(sec)
            updated_sections.append(sec)

        await self.session.commit()
        await self.session.refresh(review)
        return self._to_read(review, sources, updated_sections)

    async def draft_section(
        self, review_id: uuid.UUID, section_index: int, user_id: uuid.UUID
    ) -> LiteratureReviewRead:
        review = await self._require_review(review_id, user_id)
        sources = await self._load_sources(review.id)
        sections = await self._load_sections(review.id)
        if section_index < 0 or section_index >= len(sections):
            raise AppError(
                code="SECTION_NOT_FOUND",
                message="Outline section not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        chat_cfg = get_chat_provider_config(self.settings)
        evidence_chunks = self._pool_to_retrieved(review.evidence_pool_json or [])
        outline_item = (
            review.outline_json[section_index]
            if section_index < len(review.outline_json)
            else {}
        )
        sec = sections[section_index]

        graph = build_section_draft_graph(self.completer)
        state = graph.invoke(
            {
                "topic": review.topic,
                "research_question": review.research_question,
                "section_heading": sec.heading,
                "section_description": str(outline_item.get("description") or ""),
                "target_length": review.target_length,
                "evidence_chunks": evidence_chunks,
                "model_name": chat_cfg.model,
                "api_key": chat_cfg.api_key,
                "api_base": chat_cfg.api_base,
                "raw_content": "",
                "raw_citations": [],
                "validated_citations": [],
                "input_tokens": 0,
                "output_tokens": 0,
            }
        )

        sec.content = state["raw_content"]
        sec.citations_json = state["validated_citations"]
        sec.is_user_edited = False
        review.status = "drafted"

        await self.session.commit()
        await self.session.refresh(review)
        sections = await self._load_sections(review.id)
        return self._to_read(review, sources, sections)

    async def update_section(
        self,
        review_id: uuid.UUID,
        section_id: uuid.UUID,
        user_id: uuid.UUID,
        payload: SectionUpdateRequest,
    ) -> LiteratureReviewRead:
        review = await self._require_review(review_id, user_id)
        sec = (
            await self.session.execute(
                select(LiteratureReviewSection).where(
                    LiteratureReviewSection.id == section_id,
                    LiteratureReviewSection.review_id == review.id,
                    LiteratureReviewSection.user_id == user_id,
                )
            )
        ).scalar_one_or_none()
        if sec is None:
            raise AppError(
                code="SECTION_NOT_FOUND",
                message="Literature review section not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        if payload.heading is not None:
            sec.heading = payload.heading.strip()
        sec.content = payload.content.strip()
        sec.is_user_edited = True
        await self.session.commit()

        sources = await self._load_sources(review.id)
        sections = await self._load_sections(review.id)
        return self._to_read(review, sources, sections)

    async def run_audit(
        self, review_id: uuid.UUID, user_id: uuid.UUID
    ) -> LiteratureReviewRead:
        review = await self._require_review(review_id, user_id)
        sources = await self._load_sources(review.id)
        sections = await self._load_sections(review.id)
        evidence_chunks = self._pool_to_retrieved(review.evidence_pool_json or [])
        allowed_chunks = {str(c.chunk_id): c for c in evidence_chunks}

        report = run_deterministic_grounding_audit(
            sections=sections,
            allowed_chunks=allowed_chunks,
            allowed_doc_ids={s.document_id for s in sources},
            allowed_version_ids={s.document_version_id for s in sources},
        )
        review.grounding_audit_json = report.model_dump(mode="json")
        review.status = "audited"
        await self.session.commit()
        await self.session.refresh(review)
        return self._to_read(review, sources, sections)

    async def export_markdown(
        self, review_id: uuid.UUID, user_id: uuid.UUID
    ) -> tuple[str, str]:
        review = await self._require_review(review_id, user_id)
        sources = await self._load_sources(review.id)
        sections = await self._load_sections(review.id)
        md = export_review_markdown(review, sources, sections)
        safe_stem = re.sub(r"[^A-Za-z0-9._-]", "_", review.title[:50].strip()) or "literature_review"
        return md, f"{safe_stem}.md"

    async def export_docx(
        self, review_id: uuid.UUID, user_id: uuid.UUID
    ) -> tuple[bytes, str]:
        review = await self._require_review(review_id, user_id)
        sources = await self._load_sources(review.id)
        sections = await self._load_sections(review.id)
        data = export_review_docx(review, sources, sections)
        safe_stem = re.sub(r"[^A-Za-z0-9._-]", "_", review.title[:50].strip()) or "literature_review"
        return data, f"{safe_stem}.docx"

    async def delete_review(
        self, review_id: uuid.UUID, user_id: uuid.UUID
    ) -> None:
        review = await self._require_review(review_id, user_id)
        await self.session.delete(review)
        await self.session.commit()
