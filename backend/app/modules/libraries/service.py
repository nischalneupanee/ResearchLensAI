import uuid
from fastapi import status
from app.core.errors import AppError
from app.modules.libraries.models import Library
from app.modules.libraries.repository import LibraryRepository
from app.modules.libraries.schemas import LibraryCreate, LibraryRead, LibraryUpdate


class LibraryService:
    """Ownership-enforced business logic for research libraries."""

    def __init__(self, repo: LibraryRepository) -> None:
        self.repo = repo

    @staticmethod
    def _to_read(library: Library, doc_count: int) -> LibraryRead:
        return LibraryRead(
            id=library.id,
            user_id=library.user_id,
            name=library.name,
            description=library.description,
            document_count=doc_count,
            created_at=library.created_at,
            updated_at=library.updated_at,
        )

    async def list_libraries(self, user_id: uuid.UUID) -> list[LibraryRead]:
        rows = await self.repo.list_for_user(user_id)
        return [self._to_read(lib, count) for lib, count in rows]

    async def get_library(
        self, library_id: uuid.UUID, user_id: uuid.UUID
    ) -> LibraryRead:
        row = await self.repo.get_for_user(library_id, user_id)
        if row is None:
            raise AppError(
                code="LIBRARY_NOT_FOUND",
                message="Research library not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        library, count = row
        return self._to_read(library, count)

    async def create_library(
        self, user_id: uuid.UUID, payload: LibraryCreate
    ) -> LibraryRead:
        existing = await self.repo.get_by_name_for_user(payload.name, user_id)
        if existing is not None:
            raise AppError(
                code="LIBRARY_NAME_EXISTS",
                message="A library with this name already exists.",
                status_code=status.HTTP_409_CONFLICT,
            )
        library = await self.repo.create(
            user_id=user_id,
            name=payload.name,
            description=payload.description,
        )
        return self._to_read(library, 0)

    async def update_library(
        self, library_id: uuid.UUID, user_id: uuid.UUID, payload: LibraryUpdate
    ) -> LibraryRead:
        row = await self.repo.get_for_user(library_id, user_id)
        if row is None:
            raise AppError(
                code="LIBRARY_NOT_FOUND",
                message="Research library not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        library, count = row
        if payload.name is not None and payload.name.strip() != library.name:
            duplicate = await self.repo.get_by_name_for_user(payload.name, user_id)
            if duplicate is not None:
                raise AppError(
                    code="LIBRARY_NAME_EXISTS",
                    message="A library with this name already exists.",
                    status_code=status.HTTP_409_CONFLICT,
                )
        updated = await self.repo.update(
            library, name=payload.name, description=payload.description
        )
        return self._to_read(updated, count)

    async def delete_library(self, library_id: uuid.UUID, user_id: uuid.UUID) -> None:
        row = await self.repo.get_for_user(library_id, user_id)
        if row is None:
            raise AppError(
                code="LIBRARY_NOT_FOUND",
                message="Research library not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        library, _ = row
        await self.repo.delete(library)
