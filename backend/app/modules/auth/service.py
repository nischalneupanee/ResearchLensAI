import uuid
from datetime import UTC, datetime, timedelta
import jwt
from fastapi import status
from redis.asyncio import Redis
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import (
    create_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.auth.schemas import AuthResponse, UserRead


class AuthService:
    """Business logic for user registration, login, token refresh, and logout."""

    def __init__(
        self,
        repo: UserRepository,
        redis_client: Redis | None = None,
    ) -> None:
        self.repo = repo
        self.redis = redis_client
        self.settings = get_settings()

    def _build_auth_response(self, user: User) -> AuthResponse:
        access_token, _, access_ttl = create_token(
            user.id,
            "access",
            timedelta(minutes=self.settings.access_token_expire_minutes),
        )
        refresh_token, _, _ = create_token(
            user.id,
            "refresh",
            timedelta(days=self.settings.refresh_token_expire_days),
        )
        return AuthResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=access_ttl,
            user=UserRead.model_validate(user),
        )

    async def _is_revoked(self, jti: str) -> bool:
        if not self.redis:
            return False
        try:
            return bool(await self.redis.exists(f"revoked_refresh:{jti}"))
        except Exception:
            return False

    async def _revoke_jti(self, jti: str, exp_timestamp: int) -> None:
        if not self.redis:
            return
        ttl = max(1, exp_timestamp - int(datetime.now(UTC).timestamp()))
        try:
            await self.redis.setex(f"revoked_refresh:{jti}", ttl, "1")
        except Exception:
            pass

    async def register(
        self,
        *,
        email: str,
        password: str,
        full_name: str | None = None,
    ) -> AuthResponse:
        existing = await self.repo.get_by_email(email)
        if existing is not None:
            raise AppError(
                code="EMAIL_ALREADY_REGISTERED",
                message="An account with this email already exists.",
                status_code=status.HTTP_409_CONFLICT,
            )
        user = await self.repo.create(
            email=email,
            password_hash=hash_password(password),
            full_name=full_name,
        )
        return self._build_auth_response(user)

    async def login(self, *, email: str, password: str) -> AuthResponse:
        user = await self.repo.get_by_email(email)
        if user is None or not verify_password(password, user.password_hash):
            raise AppError(
                code="INVALID_CREDENTIALS",
                message="Invalid email or password.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        if not user.is_active:
            raise AppError(
                code="ACCOUNT_DISABLED",
                message="This user account is disabled.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return self._build_auth_response(user)

    async def refresh(self, *, refresh_token: str) -> AuthResponse:
        try:
            payload = decode_token(refresh_token, expected_type="refresh")
        except jwt.PyJWTError as exc:
            raise AppError(
                code="INVALID_REFRESH_TOKEN",
                message="Refresh token is invalid or expired.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            ) from exc

        jti = payload.get("jti", "")
        if jti and await self._is_revoked(jti):
            raise AppError(
                code="TOKEN_REVOKED",
                message="Refresh token has been revoked.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        user_id = uuid.UUID(payload["sub"])
        user = await self.repo.get_by_id(user_id)
        if user is None or not user.is_active:
            raise AppError(
                code="INVALID_REFRESH_TOKEN",
                message="User no longer exists or is inactive.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        if jti and "exp" in payload:
            await self._revoke_jti(jti, int(payload["exp"]))

        return self._build_auth_response(user)

    async def logout(self, *, refresh_token: str | None) -> None:
        if not refresh_token:
            return
        try:
            payload = decode_token(refresh_token, expected_type="refresh")
        except jwt.PyJWTError:
            return
        jti = payload.get("jti")
        exp = payload.get("exp")
        if jti and exp:
            await self._revoke_jti(jti, int(exp))
