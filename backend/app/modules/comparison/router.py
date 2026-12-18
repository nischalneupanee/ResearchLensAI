import uuid
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.rate_limit import rate_limit_ai
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.comparison.schemas import ComparisonCreateRequest, ComparisonRead
from app.modules.comparison.service import ComparisonService

router = APIRouter(prefix="/comparisons", tags=["Comparisons"])


def get_comparison_service(db: AsyncSession = Depends(get_db)) -> ComparisonService:
    return ComparisonService(db)


@router.get("", response_model=list[ComparisonRead], status_code=status.HTTP_200_OK)
async def list_comparisons(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    service: ComparisonService = Depends(get_comparison_service),
) -> list[ComparisonRead]:
    return await service.list_comparisons(
        current_user.id, limit=limit, offset=offset
    )


@router.post(
    "",
    response_model=ComparisonRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_ai())],
)
async def create_comparison(
    payload: ComparisonCreateRequest,
    current_user: User = Depends(get_current_user),
    service: ComparisonService = Depends(get_comparison_service),
) -> ComparisonRead:
    return await service.create_comparison(current_user.id, payload)


@router.get(
    "/{comparison_id}",
    response_model=ComparisonRead,
    status_code=status.HTTP_200_OK,
)
async def get_comparison(
    comparison_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: ComparisonService = Depends(get_comparison_service),
) -> ComparisonRead:
    return await service.get_comparison(comparison_id, current_user.id)


@router.post(
    "/{comparison_id}/run",
    response_model=ComparisonRead,
    status_code=status.HTTP_200_OK,
)
async def run_comparison(
    comparison_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: ComparisonService = Depends(get_comparison_service),
) -> ComparisonRead:
    return await service.run_comparison(comparison_id, current_user.id)


@router.delete("/{comparison_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comparison(
    comparison_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: ComparisonService = Depends(get_comparison_service),
) -> None:
    await service.delete_comparison(comparison_id, current_user.id)
