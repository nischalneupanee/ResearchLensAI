import uuid
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.documents.models import Document
from app.modules.libraries.models import Library


class LibraryRepository:
    """Ownership-scoped data access for research libraries."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_for_user(self, user_id: uuid.UUID) -> list[tuple[Library, int]]:
        stmt = (
            select(Library, func.count(Document.id))
            .outerjoin(
                Document,
                (Document.library_id == Library.id) & (Document.user_id == user_id),
            )
            .where(Library.user_id == user_id)
            .group_by(Library.id)
            .order_by(Library.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.all())

    async def get_for_user(
        self, library_id: uuid.UUID, user_id: uuid.UUID
    ) -> tuple[Library, int] | None:
        stmt = (
            select(Library, func.count(Document.id))
            .outerjoin(
                Document,
                (Document.library_id == Library.id) & (Document.user_id == user_id),
            )
            .where(Library.id == library_id, Library.user_id == user_id)
            .group_by(Library.id)
        )
        result = await self.session.execute(stmt)
        return result.one_or_none()

    async def get_by_name_for_user(
        self, name: str, user_id: uuid.UUID
    ) -> Library | None:
        stmt = select(Library).where(
            Library.user_id == user_id, Library.name == name.strip()
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(
        self, *, user_id: uuid.UUID, name: str, description: str | None
    ) -> Library:
        library = Library(
            user_id=user_id,
            name=name.strip(),
            description=description.strip() if description else None,
        )
        self.session.add(library)
        await self.session.commit()
        await self.session.refresh(library)
        return library

    async def update(
        self,
        library: Library,
        *,
        name: str | None = None,
        description: str | None = None,
    ) -> Library:
        if name is not None:
            library.name = name.strip()
        if description is not None:
            library.description = description.strip() or None
        await self.session.commit()
        await self.session.refresh(library)
        return library

    async def delete(self, library: Library) -> None:
        await self.session.delete(library)
        await self.session.commit()
