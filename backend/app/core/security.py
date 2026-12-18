import uuid
from datetime import UTC, datetime, timedelta
import jwt
from pwdlib import PasswordHash
from app.core.config import get_settings

password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against its stored Argon2id hash."""
    return password_hasher.verify(password, password_hash)


def create_token(
    user_id: uuid.UUID,
    token_type: str,
    expires_delta: timedelta,
) -> tuple[str, str, int]:
    """Create a signed JWT access or refresh token.

    Returns (encoded_token, jti, ttl_seconds).
    """
    settings = get_settings()
    now = datetime.now(UTC)
    exp = now + expires_delta
    jti = str(uuid.uuid4())
    payload = {
        "sub": str(user_id),
        "type": token_type,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    return token, jti, int(expires_delta.total_seconds())


def decode_token(token: str, expected_type: str) -> dict:
    """Decode and validate a JWT token, enforcing expected token type."""
    settings = get_settings()
    payload = jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
    )
    if payload.get("type") != expected_type:
        raise jwt.InvalidTokenError("Unexpected token type.")
    if not payload.get("sub"):
        raise jwt.InvalidTokenError("Missing subject claim.")
    return payload
