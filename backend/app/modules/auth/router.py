from fastapi import APIRouter, Depends, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.rate_limit import rate_limit_auth
from app.modules.auth.dependencies import get_current_user, get_redis_client
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.auth.schemas import (
    AuthResponse,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    UserRead,
)
from app.modules.auth.service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _get_auth_service(
    db: AsyncSession = Depends(get_db),
    redis_client: Redis | None = Depends(get_redis_client),
) -> AuthService:
    return AuthService(UserRepository(db), redis_client=redis_client)


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_auth())],
)
async def register(
    payload: RegisterRequest,
    service: AuthService = Depends(_get_auth_service),
) -> AuthResponse:
    return await service.register(
        email=payload.email,
        password=payload.password,
        full_name=payload.full_name,
    )


@router.post(
    "/login",
    response_model=AuthResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(rate_limit_auth())],
)
async def login(
    payload: LoginRequest,
    service: AuthService = Depends(_get_auth_service),
) -> AuthResponse:
    return await service.login(email=payload.email, password=payload.password)


@router.post("/refresh", response_model=AuthResponse, status_code=status.HTTP_200_OK)
async def refresh_token(
    payload: RefreshRequest,
    service: AuthService = Depends(_get_auth_service),
) -> AuthResponse:
    return await service.refresh(refresh_token=payload.refresh_token)


@router.post("/logout", status_code=status.HTTP_200_OK)
async def logout(
    payload: LogoutRequest,
    service: AuthService = Depends(_get_auth_service),
) -> dict[str, str]:
    await service.logout(refresh_token=payload.refresh_token)
    return {"status": "logged_out"}


@router.get("/me", response_model=UserRead, status_code=status.HTTP_200_OK)
async def get_me(current_user: User = Depends(get_current_user)) -> UserRead:
    return UserRead.model_validate(current_user)
