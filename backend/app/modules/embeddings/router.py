import uuid
from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.errors import AppError
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.documents.repository import DocumentRepository
from app.modules.embeddings.service import EmbeddingManagementService
from app.modules.embeddings.tasks import embed_document_version_task

router = APIRouter(prefix="/documents", tags=["Embeddings"])


@router.get("/{document_id}/embeddings/status", status_code=status.HTTP_200_OK)
async def get_embedding_status(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await EmbeddingManagementService(db).get_status(
        document_id, current_user.id
    )


@router.post("/{document_id}/embeddings/retry", status_code=status.HTTP_202_ACCEPTED)
async def retry_embeddings(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    repo = DocumentRepository(db)
    doc = await repo.get_for_user(document_id, current_user.id)
    if doc is None:
        raise AppError(
            code="DOCUMENT_NOT_FOUND",
            message="Research document not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    ver = await repo.get_latest_version_for_document(document_id, current_user.id)
    if ver is None or ver.status != "completed":
        raise AppError(
            code="VERSION_NOT_READY",
            message="Document text extraction must be completed before embedding.",
            status_code=status.HTTP_409_CONFLICT,
        )
    if ver.embedding_status not in ("failed", "pending"):
        raise AppError(
            code="RETRY_NOT_ELIGIBLE",
            message="Embeddings are already completed or in progress.",
            status_code=status.HTTP_409_CONFLICT,
        )
    ver.embedding_status = "pending"
    ver.embedding_error = None
    await db.commit()
    embed_document_version_task.delay(str(ver.id), force=False)
    return {"document_id": str(document_id), "version_id": str(ver.id), "status": "queued"}


@router.post("/{document_id}/embeddings/reembed", status_code=status.HTTP_202_ACCEPTED)
async def reembed_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    repo = DocumentRepository(db)
    doc = await repo.get_for_user(document_id, current_user.id)
    if doc is None:
        raise AppError(
            code="DOCUMENT_NOT_FOUND",
            message="Research document not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    ver = await repo.get_latest_version_for_document(document_id, current_user.id)
    if ver is None or ver.status != "completed":
        raise AppError(
            code="VERSION_NOT_READY",
            message="Document text extraction must be completed before re-embedding.",
            status_code=status.HTTP_409_CONFLICT,
        )
    ver.embedding_status = "pending"
    ver.embedding_error = None
    await db.commit()
    embed_document_version_task.delay(str(ver.id), force=True)
    return {"document_id": str(document_id), "version_id": str(ver.id), "status": "queued"}
