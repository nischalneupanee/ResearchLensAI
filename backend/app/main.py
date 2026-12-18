import uuid
from fastapi import APIRouter, Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
import structlog
from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.modules.auth.router import router as auth_router
from app.modules.comparison.router import router as comparison_router
from app.modules.documents.router import router as documents_router
from app.modules.embeddings.router import router as embeddings_router
from app.modules.libraries.router import router as libraries_router
from app.modules.literature_review.router import router as literature_review_router
from app.modules.qa.router import router as qa_router

logger = structlog.get_logger(__name__)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            request_id=request_id,
            method=request.method,
            path=request.url.path,
        )
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    register_exception_handlers(app)

    @app.get("/health", tags=["Health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready", tags=["Health"])
    async def readiness(db: AsyncSession = Depends(get_db)) -> JSONResponse:
        checks: dict[str, str] = {"database": "error", "pgvector": "error", "redis": "error"}
        try:
            await db.execute(text("SELECT 1"))
            checks["database"] = "ok"
            ext = await db.execute(
                text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
            )
            checks["pgvector"] = "ok" if ext.scalar_one_or_none() == 1 else "missing"
        except Exception as exc:
            logger.warning("readiness_db_failed", error=str(exc))

        redis_client = None
        try:
            redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
            if await redis_client.ping():
                checks["redis"] = "ok"
        except Exception as exc:
            logger.warning("readiness_redis_failed", error=str(exc))
        finally:
            if redis_client is not None:
                await redis_client.aclose()

        all_ok = all(v == "ok" for v in checks.values())
        return JSONResponse(
            status_code=status.HTTP_200_OK if all_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "ready" if all_ok else "degraded", "checks": checks},
        )

    api_v1 = APIRouter(prefix=settings.api_v1_prefix)
    api_v1.include_router(auth_router)
    api_v1.include_router(libraries_router)
    api_v1.include_router(documents_router)
    api_v1.include_router(embeddings_router)
    api_v1.include_router(qa_router)
    api_v1.include_router(comparison_router)
    api_v1.include_router(literature_review_router)
    app.include_router(api_v1)

    return app


app = create_app()
