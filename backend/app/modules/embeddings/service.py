import hashlib
import uuid
from datetime import UTC, datetime
from typing import Callable
import litellm
import structlog
from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.llm import LLMProviderConfigError, get_embedding_provider_config
from app.modules.documents.models import DocumentChunk, DocumentVersion
from app.modules.documents.repository import DocumentRepository

logger = structlog.get_logger(__name__)

EmbedderFn = Callable[[list[str], str, str, str | None, int], list[list[float]]]


def compute_content_sha256(content: str) -> str:
    """Compute SHA-256 hex digest of chunk text for idempotent embedding checks."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def call_litellm_embeddings(
    texts: list[str],
    model: str,
    api_key: str,
    api_base: str | None,
    dimensions: int,
) -> list[list[float]]:
    """Invoke LiteLLM embedding API and validate response count and dimensions."""
    if not texts:
        return []
    kwargs: dict = {
        "model": model,
        "input": texts,
        "api_key": api_key,
        "dimensions": dimensions,
    }
    if api_base:
        kwargs["api_base"] = api_base

    response = litellm.embedding(**kwargs)
    items = sorted(response.data, key=lambda d: d["index"])
    vectors = [item["embedding"] for item in items]

    if len(vectors) != len(texts):
        raise ValueError(
            f"Embedding count mismatch: expected {len(texts)}, got {len(vectors)}."
        )
    for vec in vectors:
        if len(vec) != dimensions:
            raise ValueError(
                f"Embedding dimension mismatch: expected {dimensions}, got {len(vec)}."
            )
    return vectors


def embed_query_text(
    query: str,
    settings: Settings | None = None,
    embedder: EmbedderFn = call_litellm_embeddings,
) -> tuple[list[float], str]:
    """Embed a single user query using the configured embedding provider."""
    cleaned = query.strip()
    if not cleaned:
        raise AppError(
            code="EMPTY_QUERY",
            message="Question must not be empty.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    cfg = get_embedding_provider_config(settings)
    vectors = embedder(
        [cleaned],
        cfg.model,
        cfg.api_key,
        cfg.api_base,
        cfg.dimensions or 1536,
    )
    return vectors[0], cfg.model


def embed_document_version_sync(
    session: Session,
    *,
    version_id: uuid.UUID,
    force: bool = False,
    settings: Settings | None = None,
    embedder: EmbedderFn = call_litellm_embeddings,
) -> str:
    """Idempotently embed all pending or outdated chunks for a DocumentVersion."""
    cfg_settings = settings or get_settings()
    version = session.execute(
        select(DocumentVersion)
        .where(DocumentVersion.id == version_id)
        .with_for_update()
    ).scalar_one_or_none()

    if version is None:
        return "missing"

    if version.status != "completed":
        return "not_ready"

    try:
        provider = get_embedding_provider_config(cfg_settings)
    except LLMProviderConfigError as exc:
        version.embedding_status = "failed"
        version.embedding_error = exc.message
        session.commit()
        return "config_missing"

    expected_dims = provider.dimensions or 1536
    chunks = list(
        session.execute(
            select(DocumentChunk)
            .where(DocumentChunk.document_version_id == version.id)
            .order_by(DocumentChunk.chunk_index.asc())
        ).scalars().all()
    )

    if not chunks:
        version.embedding_status = "completed"
        version.embedding_error = None
        session.commit()
        return "completed"

    pending_chunks: list[DocumentChunk] = []
    for ch in chunks:
        sha = compute_content_sha256(ch.content)
        already_valid = (
            not force
            and ch.embedding_status == "embedded"
            and ch.embedding is not None
            and ch.embedding_model == provider.model
            and ch.content_sha256 == sha
        )
        if not already_valid:
            pending_chunks.append(ch)

    if not pending_chunks:
        version.embedding_status = "completed"
        version.embedding_error = None
        session.commit()
        return "already_embedded"

    version.embedding_status = "processing"
    version.embedding_error = None
    version.embedding_model = provider.model
    version.embedding_dimensions = expected_dims
    session.commit()

    batch_size = max(1, cfg_settings.embedding_batch_size)
    try:
        for i in range(0, len(pending_chunks), batch_size):
            batch = pending_chunks[i : i + batch_size]
            texts = [c.content for c in batch]
            vectors = embedder(
                texts,
                provider.model,
                provider.api_key,
                provider.api_base,
                expected_dims,
            )
            if len(vectors) != len(batch):
                raise ValueError("Batch embedding count mismatch.")
            now = datetime.now(UTC)
            for chunk, vec in zip(batch, vectors, strict=True):
                if len(vec) != expected_dims:
                    raise ValueError(
                        f"Vector dimension mismatch: expected {expected_dims}, got {len(vec)}"
                    )
                chunk.content_sha256 = compute_content_sha256(chunk.content)
                chunk.embedding = vec
                chunk.embedding_model = provider.model
                chunk.embedding_status = "embedded"
                chunk.embedding_error = None
                chunk.embedded_at = now
            session.commit()

        version.embedding_status = "completed"
        version.embedding_error = None
        session.commit()
        logger.info(
            "embedding_completed",
            version_id=str(version.id),
            embedded_count=len(pending_chunks),
            model=provider.model,
        )
        return "completed"
    except Exception as exc:
        session.rollback()
        err_msg = str(exc)[:500]
        for ch in pending_chunks:
            if ch.embedding_status != "embedded":
                ch.embedding_status = "failed"
                ch.embedding_error = err_msg
        version.embedding_status = "failed"
        version.embedding_error = err_msg
        session.commit()
        logger.warning(
            "embedding_failed",
            version_id=str(version.id),
            error=err_msg,
        )
        raise


class EmbeddingManagementService:
    """Ownership-scoped async service for inspecting and retrying embeddings."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.doc_repo = DocumentRepository(session)

    async def get_status(self, document_id: uuid.UUID, user_id: uuid.UUID) -> dict:
        doc = await self.doc_repo.get_for_user(document_id, user_id)
        if doc is None:
            raise AppError(
                code="DOCUMENT_NOT_FOUND",
                message="Research document not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        ver = await self.doc_repo.get_latest_version_for_document(
            document_id, user_id
        )
        if ver is None:
            raise AppError(
                code="VERSION_NOT_FOUND",
                message="No version found for document.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        chunks, total = await self.doc_repo.list_chunks_for_version(
            ver.id, user_id, limit=500, offset=0
        )
        embedded_count = sum(1 for c in chunks if c.embedding_status == "embedded")
        failed_count = sum(1 for c in chunks if c.embedding_status == "failed")
        return {
            "document_id": str(document_id),
            "version_id": str(ver.id),
            "embedding_model": ver.embedding_model,
            "embedding_dimensions": ver.embedding_dimensions,
            "embedding_status": ver.embedding_status,
            "embedding_error": ver.embedding_error,
            "total_chunks": total,
            "embedded_chunks": embedded_count,
            "failed_chunks": failed_count,
        }
