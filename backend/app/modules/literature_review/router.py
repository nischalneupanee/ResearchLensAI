import uuid
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.literature_review.schemas import (
    LiteratureReviewCreateRequest,
    LiteratureReviewRead,
    OutlineUpdateRequest,
    SectionUpdateRequest,
)
from app.modules.literature_review.service import LiteratureReviewService

router = APIRouter(prefix="/literature-reviews", tags=["Literature Reviews"])


def get_lit_review_service(
    db: AsyncSession = Depends(get_db),
) -> LiteratureReviewService:
    return LiteratureReviewService(db)


@router.get(
    "",
    response_model=list[LiteratureReviewRead],
    status_code=status.HTTP_200_OK,
)
async def list_literature_reviews(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    service: LiteratureReviewService = Depends(get_lit_review_service),
) -> list[LiteratureReviewRead]:
    return await service.list_reviews(current_user.id, limit=limit, offset=offset)


@router.post(
    "",
    response_model=LiteratureReviewRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_literature_review(
    payload: LiteratureReviewCreateRequest,
    current_user: User = Depends(get_current_user),
    service: LiteratureReviewService = Depends(get_lit_review_service),
) -> LiteratureReviewRead:
    return await service.create_review(current_user.id, payload)


@router.get(
    "/{review_id}",
    response_model=LiteratureReviewRead,
    status_code=status.HTTP_200_OK,
)
async def get_literature_review(
    review_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: LiteratureReviewService = Depends(get_lit_review_service),
) -> LiteratureReviewRead:
    return await service.get_review(review_id, current_user.id)


@router.post(
    "/{review_id}/outline",
    response_model=LiteratureReviewRead,
    status_code=status.HTTP_200_OK,
)
async def generate_outline(
    review_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: LiteratureReviewService = Depends(get_lit_review_service),
) -> LiteratureReviewRead:
    return await service.generate_outline(review_id, current_user.id)


@router.put(
    "/{review_id}/outline",
    response_model=LiteratureReviewRead,
    status_code=status.HTTP_200_OK,
)
async def update_outline(
    review_id: uuid.UUID,
    payload: OutlineUpdateRequest,
    current_user: User = Depends(get_current_user),
    service: LiteratureReviewService = Depends(get_lit_review_service),
) -> LiteratureReviewRead:
    return await service.update_outline(review_id, current_user.id, payload)


@router.post(
    "/{review_id}/sections/{section_index}/draft",
    response_model=LiteratureReviewRead,
    status_code=status.HTTP_200_OK,
)
async def draft_section(
    review_id: uuid.UUID,
    section_index: int,
    current_user: User = Depends(get_current_user),
    service: LiteratureReviewService = Depends(get_lit_review_service),
) -> LiteratureReviewRead:
    return await service.draft_section(review_id, section_index, current_user.id)


@router.put(
    "/{review_id}/sections/{section_id}",
    response_model=LiteratureReviewRead,
    status_code=status.HTTP_200_OK,
)
async def update_section(
    review_id: uuid.UUID,
    section_id: uuid.UUID,
    payload: SectionUpdateRequest,
    current_user: User = Depends(get_current_user),
    service: LiteratureReviewService = Depends(get_lit_review_service),
) -> LiteratureReviewRead:
    return await service.update_section(
        review_id, section_id, current_user.id, payload
    )


@router.post(
    "/{review_id}/audit",
    response_model=LiteratureReviewRead,
    status_code=status.HTTP_200_OK,
)
async def run_grounding_audit(
    review_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: LiteratureReviewService = Depends(get_lit_review_service),
) -> LiteratureReviewRead:
    return await service.run_audit(review_id, current_user.id)


@router.get("/{review_id}/export/markdown", status_code=status.HTTP_200_OK)
async def export_markdown(
    review_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: LiteratureReviewService = Depends(get_lit_review_service),
) -> Response:
    md, filename = await service.export_markdown(review_id, current_user.id)
    return Response(
        content=md,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{review_id}/export/docx", status_code=status.HTTP_200_OK)
async def export_docx(
    review_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: LiteratureReviewService = Depends(get_lit_review_service),
) -> Response:
    data, filename = await service.export_docx(review_id, current_user.id)
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/{review_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_literature_review(
    review_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: LiteratureReviewService = Depends(get_lit_review_service),
) -> None:
    await service.delete_review(review_id, current_user.id)
