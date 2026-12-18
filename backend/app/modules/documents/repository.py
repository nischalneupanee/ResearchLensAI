import uuid
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.documents.models import (
    Document,
    DocumentChunk,
    DocumentVersion,
    ProcessingJob,
)


class DocumentRepository:
    """Ownership-scoped data access for documents, versions, chunks, and jobs."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def find_version_by_sha256_in_library(
        self, library_id: uuid.UUID, user_id: uuid.UUID, sha256_hash: str
    ) -> DocumentVersion | None:
        stmt = (
            select(DocumentVersion)
            .join(Document, Document.id == DocumentVersion.document_id)
            .where(
                Document.library_id == library_id,
                Document.user_id == user_id,
                DocumentVersion.sha256_hash == sha256_hash,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_version_by_sha256_for_document(
        self, document_id: uuid.UUID, user_id: uuid.UUID, sha256_hash: str
    ) -> DocumentVersion | None:
        stmt = select(DocumentVersion).where(
            DocumentVersion.document_id == document_id,
            DocumentVersion.user_id == user_id,
            DocumentVersion.sha256_hash == sha256_hash,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_library_for_user(
        self,
        library_id: uuid.UUID,
        user_id: uuid.UUID,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Document], int]:
        total_stmt = select(func.count(Document.id)).where(
            Document.library_id == library_id, Document.user_id == user_id
        )
        total = (await self.session.execute(total_stmt)).scalar_one()

        stmt = (
            select(Document)
            .where(Document.library_id == library_id, Document.user_id == user_id)
            .order_by(Document.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def get_for_user(
        self, document_id: uuid.UUID, user_id: uuid.UUID
    ) -> Document | None:
        stmt = select(Document).where(
            Document.id == document_id, Document.user_id == user_id
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_latest_version_for_document(
        self, document_id: uuid.UUID, user_id: uuid.UUID
    ) -> DocumentVersion | None:
        stmt = (
            select(DocumentVersion)
            .where(
                DocumentVersion.document_id == document_id,
                DocumentVersion.user_id == user_id,
            )
            .order_by(DocumentVersion.version_number.desc())
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_version_for_user(
        self, version_id: uuid.UUID, document_id: uuid.UUID, user_id: uuid.UUID
    ) -> DocumentVersion | None:
        stmt = select(DocumentVersion).where(
            DocumentVersion.id == version_id,
            DocumentVersion.document_id == document_id,
            DocumentVersion.user_id == user_id,
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_versions_for_document(
        self, document_id: uuid.UUID, user_id: uuid.UUID
    ) -> list[DocumentVersion]:
        stmt = (
            select(DocumentVersion)
            .where(
                DocumentVersion.document_id == document_id,
                DocumentVersion.user_id == user_id,
            )
            .order_by(DocumentVersion.version_number.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_latest_job_for_version(
        self, version_id: uuid.UUID, user_id: uuid.UUID
    ) -> ProcessingJob | None:
        stmt = (
            select(ProcessingJob)
            .where(
                ProcessingJob.document_version_id == version_id,
                ProcessingJob.user_id == user_id,
            )
            .order_by(ProcessingJob.created_at.desc())
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_chunks_for_version(
        self,
        version_id: uuid.UUID,
        user_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[DocumentChunk], int]:
        total_stmt = select(func.count(DocumentChunk.id)).where(
            DocumentChunk.document_version_id == version_id,
            DocumentChunk.user_id == user_id,
        )
        total = (await self.session.execute(total_stmt)).scalar_one()

        stmt = (
            select(DocumentChunk)
            .where(
                DocumentChunk.document_version_id == version_id,
                DocumentChunk.user_id == user_id,
            )
            .order_by(DocumentChunk.chunk_index.asc())
            .limit(limit)
            .offset(offset)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total
