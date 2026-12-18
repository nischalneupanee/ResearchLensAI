import time
import uuid
from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.llm import get_chat_provider_config
from app.modules.comparison.graph import build_comparison_graph
from app.modules.comparison.models import Comparison, ComparisonSource
from app.modules.comparison.prompts import COMPARISON_PROMPT_VERSION
from app.modules.comparison.schemas import (
    COMPARISON_DIMENSIONS,
    ComparisonCreateRequest,
    ComparisonRead,
    ComparisonSourceRead,
)
from app.modules.documents.models import Document, DocumentChunk, DocumentVersion
from app.modules.qa.models import AnalysisRun
from app.modules.qa.service import ChatCompleterFn, call_litellm_chat_json
from app.modules.retrieval.service import RetrievedChunk


class ComparisonService:
    """Ownership-enforced multi-paper comparison service backed by LangGraph."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        settings: Settings | None = None,
        completer: ChatCompleterFn | None = None,
    ) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self.completer = completer or call_litellm_chat_json

    async def _resolve_owned_ready_papers(
        self, user_id: uuid.UUID, document_ids: list[uuid.UUID]
    ) -> list[tuple[Document, DocumentVersion]]:
        unique_ids = list(dict.fromkeys(document_ids))
        if len(unique_ids) < self.settings.comparison_min_papers:
            raise AppError(
                code="TOO_FEW_PAPERS",
                message=f"Select at least {self.settings.comparison_min_papers} papers to compare.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if len(unique_ids) > self.settings.comparison_max_papers:
            raise AppError(
                code="TOO_MANY_PAPERS",
                message=f"Select at most {self.settings.comparison_max_papers} papers per comparison.",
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

        by_doc_id = {doc.id: (doc, ver) for doc, ver in rows}
        ordered: list[tuple[Document, DocumentVersion]] = []
        for did in unique_ids:
            pair = by_doc_id.get(did)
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

    async def _load_chunks_for_versions(
        self, user_id: uuid.UUID, pairs: list[tuple[Document, DocumentVersion]]
    ) -> dict[str, list[RetrievedChunk]]:
        chunks_by_ver: dict[str, list[RetrievedChunk]] = {}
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
                        .limit(25)
                    )
                )
                .scalars()
                .all()
            )
            chunks_by_ver[str(ver.id)] = [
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
                for c in rows
            ]
        return chunks_by_ver

    @staticmethod
    def _to_read(
        comp: Comparison, sources: list[ComparisonSource]
    ) -> ComparisonRead:
        return ComparisonRead(
            id=comp.id,
            title=comp.title,
            library_id=comp.library_id,
            analysis_run_id=comp.analysis_run_id,
            status=comp.status,
            sources=[ComparisonSourceRead.model_validate(s) for s in sources],
            dimensions=[
                {"key": k, "label": lbl} for k, lbl in COMPARISON_DIMENSIONS
            ],
            matrix_data=comp.matrix_data or {},
            synthesis_data=comp.synthesis_data or {},
            error_message=comp.error_message,
            created_at=comp.created_at,
            updated_at=comp.updated_at,
        )

    async def create_comparison(
        self, user_id: uuid.UUID, payload: ComparisonCreateRequest
    ) -> ComparisonRead:
        pairs = await self._resolve_owned_ready_papers(user_id, payload.document_ids)
        comp = Comparison(
            user_id=user_id,
            library_id=payload.library_id,
            title=payload.title.strip(),
            status="draft",
        )
        self.session.add(comp)
        await self.session.flush()

        sources: list[ComparisonSource] = []
        for pos, (doc, ver) in enumerate(pairs):
            src = ComparisonSource(
                comparison_id=comp.id,
                document_id=doc.id,
                document_version_id=ver.id,
                document_title=doc.title,
                position=pos,
            )
            self.session.add(src)
            sources.append(src)
        await self.session.commit()
        await self.session.refresh(comp)

        if payload.run_immediately:
            return await self.run_comparison(comp.id, user_id)
        return self._to_read(comp, sources)

    async def run_comparison(
        self, comparison_id: uuid.UUID, user_id: uuid.UUID
    ) -> ComparisonRead:
        comp = (
            await self.session.execute(
                select(Comparison).where(
                    Comparison.id == comparison_id, Comparison.user_id == user_id
                )
            )
        ).scalar_one_or_none()
        if comp is None:
            raise AppError(
                code="COMPARISON_NOT_FOUND",
                message="Comparison not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        sources = list(
            (
                await self.session.execute(
                    select(ComparisonSource)
                    .where(ComparisonSource.comparison_id == comp.id)
                    .order_by(ComparisonSource.position.asc())
                )
            )
            .scalars()
            .all()
        )
        pairs = await self._resolve_owned_ready_papers(
            user_id, [s.document_id for s in sources]
        )
        chat_cfg = get_chat_provider_config(self.settings)
        chunks_by_ver = await self._load_chunks_for_versions(user_id, pairs)

        t0 = time.monotonic()
        comp.status = "running"
        comp.error_message = None
        await self.session.commit()

        try:
            graph = build_comparison_graph(self.completer)
            final_state = graph.invoke(
                {
                    "papers": [
                        {
                            "document_id": str(doc.id),
                            "document_version_id": str(ver.id),
                            "document_title": doc.title,
                        }
                        for doc, ver in pairs
                    ],
                    "chunks_by_version": chunks_by_ver,
                    "model_name": chat_cfg.model,
                    "api_key": chat_cfg.api_key,
                    "api_base": chat_cfg.api_base,
                    "raw_extractions": {},
                    "validated_matrix": {},
                    "synthesis_data": {},
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "error": None,
                }
            )
            latency_ms = int((time.monotonic() - t0) * 1000)
            run = AnalysisRun(
                user_id=user_id,
                workflow_type="comparison",
                model_name=chat_cfg.model,
                prompt_version=COMPARISON_PROMPT_VERSION,
                input_tokens=final_state.get("input_tokens", 0),
                output_tokens=final_state.get("output_tokens", 0),
                latency_ms=latency_ms,
                status="completed",
                metadata_json={"paper_count": len(pairs)},
            )
            self.session.add(run)
            await self.session.flush()

            comp.analysis_run_id = run.id
            comp.matrix_data = final_state["validated_matrix"]
            comp.synthesis_data = final_state["synthesis_data"]
            comp.status = "completed"
            await self.session.commit()
            await self.session.refresh(comp)
            return self._to_read(comp, sources)
        except Exception as exc:
            comp.status = "failed"
            comp.error_message = str(exc)[:500]
            await self.session.commit()
            if isinstance(exc, AppError):
                raise
            raise AppError(
                code="COMPARISON_FAILED",
                message="Multi-paper comparison workflow failed.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            ) from exc

    async def list_comparisons(
        self, user_id: uuid.UUID, *, limit: int = 20, offset: int = 0
    ) -> list[ComparisonRead]:
        comps = list(
            (
                await self.session.execute(
                    select(Comparison)
                    .where(Comparison.user_id == user_id)
                    .order_by(Comparison.created_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )
            .scalars()
            .all()
        )
        results: list[ComparisonRead] = []
        for c in comps:
            sources = list(
                (
                    await self.session.execute(
                        select(ComparisonSource)
                        .where(ComparisonSource.comparison_id == c.id)
                        .order_by(ComparisonSource.position.asc())
                    )
                )
                .scalars()
                .all()
            )
            results.append(self._to_read(c, sources))
        return results

    async def get_comparison(
        self, comparison_id: uuid.UUID, user_id: uuid.UUID
    ) -> ComparisonRead:
        comp = (
            await self.session.execute(
                select(Comparison).where(
                    Comparison.id == comparison_id, Comparison.user_id == user_id
                )
            )
        ).scalar_one_or_none()
        if comp is None:
            raise AppError(
                code="COMPARISON_NOT_FOUND",
                message="Comparison not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        sources = list(
            (
                await self.session.execute(
                    select(ComparisonSource)
                    .where(ComparisonSource.comparison_id == comp.id)
                    .order_by(ComparisonSource.position.asc())
                )
            )
            .scalars()
            .all()
        )
        return self._to_read(comp, sources)

    async def delete_comparison(
        self, comparison_id: uuid.UUID, user_id: uuid.UUID
    ) -> None:
        comp = (
            await self.session.execute(
                select(Comparison).where(
                    Comparison.id == comparison_id, Comparison.user_id == user_id
                )
            )
        ).scalar_one_or_none()
        if comp is None:
            raise AppError(
                code="COMPARISON_NOT_FOUND",
                message="Comparison not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        await self.session.delete(comp)
        await self.session.commit()
