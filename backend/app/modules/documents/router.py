import uuid
from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.storage import get_storage_backend
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.documents.repository import DocumentRepository
from app.modules.documents.schemas import (
    DocumentDetailRead,
    DocumentStatusRead,
    DocumentUploadResponse,
    DocumentVersionRead,
    PaginatedChunksResponse,
)
from app.modules.documents.service import DocumentService
from app.modules.libraries.repository import LibraryRepository

router = APIRouter(prefix="/documents", tags=["Documents"])


def get_document_service(db: AsyncSession = Depends(get_db)) -> DocumentService:
    return DocumentService(
        doc_repo=DocumentRepository(db),
        lib_repo=LibraryRepository(db),
        storage=get_storage_backend(),
    )


@router.get(
    "/{document_id}",
    response_model=DocumentDetailRead,
    status_code=status.HTTP_200_OK,
)
async def get_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
) -> DocumentDetailRead:
    return await service.get_document_detail(document_id, current_user.id)


@router.get(
    "/{document_id}/status",
    response_model=DocumentStatusRead,
    status_code=status.HTTP_200_OK,
)
async def get_document_status(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
) -> DocumentStatusRead:
    return await service.get_document_status(document_id, current_user.id)


@router.get(
    "/{document_id}/versions",
    response_model=list[DocumentVersionRead],
    status_code=status.HTTP_200_OK,
)
async def list_document_versions(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
) -> list[DocumentVersionRead]:
    return await service.list_versions(document_id, current_user.id)


@router.post(
    "/{document_id}/versions",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_document_version(
    document_id: uuid.UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
) -> DocumentUploadResponse:
    return await service.upload_new_version(
        document_id=document_id, user_id=current_user.id, file=file
    )


@router.get(
    "/{document_id}/chunks",
    response_model=PaginatedChunksResponse,
    status_code=status.HTTP_200_OK,
)
async def list_document_chunks(
    document_id: uuid.UUID,
    version_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
) -> PaginatedChunksResponse:
    return await service.list_chunks(
        document_id, current_user.id, version_id=version_id, limit=limit, offset=offset
    )


@router.get("/{document_id}/file", status_code=status.HTTP_200_OK)
async def download_document_pdf(
    document_id: uuid.UUID,
    version_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
) -> FileResponse:
    file_path, filename = await service.get_pdf_file_for_download(
        document_id, current_user.id, version_id=version_id
    )
    return FileResponse(
        path=file_path,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post(
    "/{document_id}/retry",
    response_model=DocumentStatusRead,
    status_code=status.HTTP_202_ACCEPTED,
)
async def retry_document_processing(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
) -> DocumentStatusRead:
    return await service.retry_failed_document(document_id, current_user.id)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
) -> None:
    await service.delete_document(document_id, current_user.id)
