import uuid
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.errors import AppError
from app.core.rate_limit import rate_limit_ai
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.qa.models import AnalysisRun, QAMessage, QAThread
from app.modules.qa.schemas import (
    AnalysisRunRead,
    AskQuestionRequest,
    QAAnswerResponse,
    QAMessageRead,
    QAThreadRead,
)
from app.modules.qa.service import ResearchQAService

router = APIRouter(prefix="/qa", tags=["Research Q&A"])


def get_qa_service(db: AsyncSession = Depends(get_db)) -> ResearchQAService:
    return ResearchQAService(db)


@router.post(
    "/ask",
    response_model=QAAnswerResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(rate_limit_ai())],
)
async def ask_research_question(
    payload: AskQuestionRequest,
    current_user: User = Depends(get_current_user),
    service: ResearchQAService = Depends(get_qa_service),
) -> QAAnswerResponse:
    return await service.ask(user_id=current_user.id, payload=payload)


@router.get(
    "/runs/{run_id}",
    response_model=AnalysisRunRead,
    status_code=status.HTTP_200_OK,
)
async def get_analysis_run(
    run_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AnalysisRunRead:
    run = (
        await db.execute(
            select(AnalysisRun).where(
                AnalysisRun.id == run_id, AnalysisRun.user_id == current_user.id
            )
        )
    ).scalar_one_or_none()
    if run is None:
        raise AppError(
            code="ANALYSIS_RUN_NOT_FOUND",
            message="Analysis run not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return AnalysisRunRead.model_validate(run)


@router.get(
    "/threads",
    response_model=list[QAThreadRead],
    status_code=status.HTTP_200_OK,
)
async def list_qa_threads(
    library_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[QAThreadRead]:
    stmt = select(QAThread).where(QAThread.user_id == current_user.id)
    if library_id is not None:
        stmt = stmt.where(QAThread.library_id == library_id)
    stmt = stmt.order_by(QAThread.created_at.desc()).limit(limit).offset(offset)
    rows = list((await db.execute(stmt)).scalars().all())
    return [QAThreadRead.model_validate(r) for r in rows]


@router.get(
    "/threads/{thread_id}/messages",
    response_model=list[QAMessageRead],
    status_code=status.HTTP_200_OK,
)
async def list_thread_messages(
    thread_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[QAMessageRead]:
    thread = (
        await db.execute(
            select(QAThread).where(
                QAThread.id == thread_id, QAThread.user_id == current_user.id
            )
        )
    ).scalar_one_or_none()
    if thread is None:
        raise AppError(
            code="THREAD_NOT_FOUND",
            message="Q&A thread not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    rows = list(
        (
            await db.execute(
                select(QAMessage)
                .where(
                    QAMessage.thread_id == thread_id,
                    QAMessage.user_id == current_user.id,
                )
                .order_by(QAMessage.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    return [QAMessageRead.model_validate(r) for r in rows]
