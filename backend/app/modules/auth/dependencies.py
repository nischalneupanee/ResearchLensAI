import uuid
import jwt
from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.core.security import decode_token
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository

bearer_scheme = HTTPBearer(auto_error=False)


async def get_redis_client() -> Redis | None:
    """Return an async Redis client or None if Redis is not reachable."""
    settings = get_settings()
    try:
        client = Redis.from_url(settings.redis_url, decode_responses=True)
        return client
    except Exception:
        return None


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Authenticate Bearer JWT access token and return the active User."""
    if credentials is None or not credentials.credentials:
        raise AppError(
            code="AUTHENTICATION_REQUIRED",
            message="Authentication credentials were not provided.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    try:
        payload = decode_token(credentials.credentials, expected_type="access")
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError) as exc:
        raise AppError(
            code="INVALID_ACCESS_TOKEN",
            message="Access token is invalid or expired.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc

    repo = UserRepository(db)
    user = await repo.get_by_id(user_id)
    if user is None or not user.is_active:
        raise AppError(
            code="INVALID_ACCESS_TOKEN",
            message="User account not found or inactive.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    return user
