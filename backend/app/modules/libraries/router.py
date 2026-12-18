import uuid
from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.documents.router import get_document_service
from app.modules.documents.schemas import (
    DocumentUploadResponse,
    PaginatedDocumentsResponse,
)
from app.modules.documents.service import DocumentService
from app.modules.libraries.repository import LibraryRepository
from app.modules.libraries.schemas import LibraryCreate, LibraryRead, LibraryUpdate
from app.modules.libraries.service import LibraryService

router = APIRouter(prefix="/libraries", tags=["Libraries"])


def _get_library_service(db: AsyncSession = Depends(get_db)) -> LibraryService:
    return LibraryService(LibraryRepository(db))


@router.get("", response_model=list[LibraryRead], status_code=status.HTTP_200_OK)
async def list_libraries(
    current_user: User = Depends(get_current_user),
    service: LibraryService = Depends(_get_library_service),
) -> list[LibraryRead]:
    return await service.list_libraries(current_user.id)


@router.post("", response_model=LibraryRead, status_code=status.HTTP_201_CREATED)
async def create_library(
    payload: LibraryCreate,
    current_user: User = Depends(get_current_user),
    service: LibraryService = Depends(_get_library_service),
) -> LibraryRead:
    return await service.create_library(current_user.id, payload)


@router.get(
    "/{library_id}", response_model=LibraryRead, status_code=status.HTTP_200_OK
)
async def get_library(
    library_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: LibraryService = Depends(_get_library_service),
) -> LibraryRead:
    return await service.get_library(library_id, current_user.id)


@router.patch(
    "/{library_id}", response_model=LibraryRead, status_code=status.HTTP_200_OK
)
async def update_library(
    library_id: uuid.UUID,
    payload: LibraryUpdate,
    current_user: User = Depends(get_current_user),
    service: LibraryService = Depends(_get_library_service),
) -> LibraryRead:
    return await service.update_library(library_id, current_user.id, payload)


@router.delete("/{library_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_library(
    library_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: LibraryService = Depends(_get_library_service),
) -> None:
    await service.delete_library(library_id, current_user.id)


@router.get(
    "/{library_id}/documents",
    response_model=PaginatedDocumentsResponse,
    status_code=status.HTTP_200_OK,
)
async def list_library_documents(
    library_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    doc_service: DocumentService = Depends(get_document_service),
) -> PaginatedDocumentsResponse:
    return await doc_service.list_library_documents(
        library_id=library_id, user_id=current_user.id, limit=limit, offset=offset
    )


@router.post(
    "/{library_id}/documents",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_library_document(
    library_id: uuid.UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    doc_service: DocumentService = Depends(get_document_service),
) -> DocumentUploadResponse:
    return await doc_service.upload_new_document(
        library_id=library_id, user_id=current_user.id, file=file
    )
