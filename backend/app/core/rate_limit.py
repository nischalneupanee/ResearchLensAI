from fastapi import Request, status
from redis.asyncio import Redis
from app.core.config import get_settings
from app.core.errors import AppError


async def enforce_rate_limit(
    request: Request,
    *,
    bucket: str,
    limit_per_minute: int,
    subject: str | None = None,
) -> None:
    """Fixed-window 60s Redis rate limiter. Fails open if Redis is unreachable."""
    settings = get_settings()
    if not settings.rate_limit_enabled or limit_per_minute <= 0:
        return

    client_ip = request.client.host if request.client else "unknown"
    key = f"rl:{bucket}:{subject or client_ip}"

    redis_client: Redis | None = None
    try:
        redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
        count = await redis_client.incr(key)
        if count == 1:
            await redis_client.expire(key, 60)
        if count > limit_per_minute:
            raise AppError(
                code="RATE_LIMIT_EXCEEDED",
                message="Too many requests. Please wait a minute and try again.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )
    except AppError:
        raise
    except Exception:
        # Do not block requests if Redis is temporarily unavailable
        return
    finally:
        if redis_client is not None:
            await redis_client.aclose()


def rate_limit_auth():
    async def _dep(request: Request) -> None:
        settings = get_settings()
        await enforce_rate_limit(
            request,
            bucket="auth",
            limit_per_minute=settings.rate_limit_auth_per_minute,
        )

    return _dep


def rate_limit_ai():
    async def _dep(request: Request) -> None:
        settings = get_settings()
        await enforce_rate_limit(
            request,
            bucket="ai",
            limit_per_minute=settings.rate_limit_ai_per_minute,
        )

    return _dep
