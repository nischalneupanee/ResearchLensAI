import uuid
from dataclasses import dataclass
from sqlalchemy import Select, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import Settings, get_settings
from app.modules.documents.models import Document, DocumentChunk, DocumentVersion


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    document_version_id: uuid.UUID
    chunk_index: int
    section_name: str
    page_start: int
    page_end: int
    content: str
    dense_score: float | None = None
    lexical_score: float | None = None
    rrf_score: float = 0.0


def reciprocal_rank_fusion(
    dense_hits: list[RetrievedChunk],
    lexical_hits: list[RetrievedChunk],
    *,
    rrf_k: int = 60,
    final_top_k: int = 8,
) -> list[RetrievedChunk]:
    """Merge dense and lexical ranked lists using Reciprocal Rank Fusion."""
    scores: dict[uuid.UUID, float] = {}
    dense_map: dict[uuid.UUID, float | None] = {}
    lexical_map: dict[uuid.UUID, float | None] = {}
    chunk_map: dict[uuid.UUID, RetrievedChunk] = {}

    for rank, hit in enumerate(dense_hits, start=1):
        scores[hit.chunk_id] = scores.get(hit.chunk_id, 0.0) + 1.0 / (rrf_k + rank)
        dense_map[hit.chunk_id] = hit.dense_score
        chunk_map[hit.chunk_id] = hit

    for rank, hit in enumerate(lexical_hits, start=1):
        scores[hit.chunk_id] = scores.get(hit.chunk_id, 0.0) + 1.0 / (rrf_k + rank)
        lexical_map[hit.chunk_id] = hit.lexical_score
        if hit.chunk_id not in chunk_map:
            chunk_map[hit.chunk_id] = hit

    ranked_ids = sorted(scores.keys(), key=lambda cid: scores[cid], reverse=True)
    results: list[RetrievedChunk] = []
    for cid in ranked_ids[:final_top_k]:
        base = chunk_map[cid]
        results.append(
            RetrievedChunk(
                chunk_id=base.chunk_id,
                document_id=base.document_id,
                document_title=base.document_title,
                document_version_id=base.document_version_id,
                chunk_index=base.chunk_index,
                section_name=base.section_name,
                page_start=base.page_start,
                page_end=base.page_end,
                content=base.content,
                dense_score=dense_map.get(cid, base.dense_score),
                lexical_score=lexical_map.get(cid, base.lexical_score),
                rrf_score=round(scores[cid], 6),
            )
        )
    return results


class HybridRetriever:
    """Ownership-scoped hybrid pgvector + PostgreSQL FTS retriever."""

    def __init__(
        self, session: AsyncSession, settings: Settings | None = None
    ) -> None:
        self.session = session
        self.settings = settings or get_settings()

    async def resolve_scoped_versions(
        self,
        *,
        user_id: uuid.UUID,
        library_id: uuid.UUID | None = None,
        document_ids: list[uuid.UUID] | None = None,
    ) -> list[uuid.UUID]:
        """Return completed DocumentVersion IDs owned by user_id matching scope."""
        filters = [
            Document.user_id == user_id,
            DocumentVersion.user_id == user_id,
            DocumentVersion.status == "completed",
            Document.current_version_id == DocumentVersion.id,
        ]
        if library_id is not None:
            filters.append(Document.library_id == library_id)
        if document_ids:
            filters.append(Document.id.in_(document_ids))

        stmt = select(DocumentVersion.id).join(
            Document, Document.id == DocumentVersion.document_id
        ).where(and_(*filters))
        return list((await self.session.execute(stmt)).scalars().all())

    async def retrieve(
        self,
        *,
        user_id: uuid.UUID,
        query: str,
        query_vector: list[float] | None,
        version_ids: list[uuid.UUID],
        embedding_model: str | None = None,
    ) -> list[RetrievedChunk]:
        if not version_ids or not query.strip():
            return []

        dense_hits: list[RetrievedChunk] = []
        if query_vector is not None:
            target_model = embedding_model or self.settings.embedding_model
            similarity = (
                1.0 - DocumentChunk.embedding.cosine_distance(query_vector)
            ).label("dense_score")
            dense_stmt: Select = (
                select(
                    DocumentChunk,
                    Document.id.label("doc_id"),
                    Document.title.label("doc_title"),
                    similarity,
                )
                .join(
                    DocumentVersion,
                    DocumentVersion.id == DocumentChunk.document_version_id,
                )
                .join(Document, Document.id == DocumentVersion.document_id)
                .where(
                    DocumentChunk.user_id == user_id,
                    DocumentChunk.document_version_id.in_(version_ids),
                    DocumentChunk.embedding_status == "embedded",
                    DocumentChunk.embedding_model == target_model,
                    DocumentChunk.embedding.is_not(None),
                )
                .order_by(DocumentChunk.embedding.cosine_distance(query_vector))
                .limit(self.settings.retrieval_dense_top_k)
            )
            rows = (await self.session.execute(dense_stmt)).all()
            for ch, doc_id, doc_title, score in rows:
                sim_val = float(score) if score is not None else 0.0
                if sim_val >= self.settings.retrieval_min_dense_similarity:
                    dense_hits.append(
                        RetrievedChunk(
                            chunk_id=ch.id,
                            document_id=doc_id,
                            document_title=doc_title,
                            document_version_id=ch.document_version_id,
                            chunk_index=ch.chunk_index,
                            section_name=ch.section_name,
                            page_start=ch.page_start,
                            page_end=ch.page_end,
                            content=ch.content,
                            dense_score=round(sim_val, 4),
                        )
                    )

        ts_query = func.websearch_to_tsquery("english", query.strip())
        lex_rank = func.ts_rank_cd(DocumentChunk.search_tsv, ts_query).label(
            "lexical_score"
        )
        lex_stmt: Select = (
            select(
                DocumentChunk,
                Document.id.label("doc_id"),
                Document.title.label("doc_title"),
                lex_rank,
            )
            .join(
                DocumentVersion,
                DocumentVersion.id == DocumentChunk.document_version_id,
            )
            .join(Document, Document.id == DocumentVersion.document_id)
            .where(
                DocumentChunk.user_id == user_id,
                DocumentChunk.document_version_id.in_(version_ids),
                DocumentChunk.search_tsv.op("@@")(ts_query),
            )
            .order_by(lex_rank.desc())
            .limit(self.settings.retrieval_lexical_top_k)
        )
        lex_rows = (await self.session.execute(lex_stmt)).all()
        lexical_hits: list[RetrievedChunk] = []
        for ch, doc_id, doc_title, rank_val in lex_rows:
            score_val = float(rank_val) if rank_val is not None else 0.0
            if score_val >= self.settings.retrieval_min_lexical_rank:
                lexical_hits.append(
                    RetrievedChunk(
                        chunk_id=ch.id,
                        document_id=doc_id,
                        document_title=doc_title,
                        document_version_id=ch.document_version_id,
                        chunk_index=ch.chunk_index,
                        section_name=ch.section_name,
                        page_start=ch.page_start,
                        page_end=ch.page_end,
                        content=ch.content,
                        lexical_score=round(score_val, 4),
                    )
                )

        return reciprocal_rank_fusion(
            dense_hits,
            lexical_hits,
            rrf_k=self.settings.retrieval_rrf_k,
            final_top_k=self.settings.retrieval_final_top_k,
        )
