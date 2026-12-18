from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "ResearchLens AI"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"

    # Database
    database_url: str = "postgresql+asyncpg://researchlens:researchlens@localhost:5432/researchlens"
    database_sync_url: str = "postgresql+psycopg://researchlens:researchlens@localhost:5432/researchlens"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Auth / Security
    jwt_secret_key: str = Field(default="dev-insecure-change-me-in-production")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # CORS
    allowed_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    # AI / LiteLLM Provider Configuration (Chat & Embedding kept separate)
    chat_model: str = "openai/gpt-4o-mini"
    chat_api_key: str | None = None
    chat_api_base: str | None = None

    embedding_model: str = "openai/text-embedding-3-small"
    embedding_dimensions: int = 1536
    embedding_api_key: str | None = None
    embedding_api_base: str | None = None

    # Optional Observability
    langfuse_enabled: bool = False

    # PDF Storage & Ingestion (M2)
    pdf_storage_dir: str = "/data/pdfs"
    max_upload_size_mb: int = 50
    max_pdf_pages: int = 150
    min_chars_per_page: int = 40
    min_total_chars: int = 100
    chunk_target_tokens: int = 450
    chunk_overlap_tokens: int = 75
    chunk_min_tokens: int = 40

    # Embeddings & Hybrid Retrieval (M3)
    embedding_batch_size: int = 64
    retrieval_dense_top_k: int = 20
    retrieval_lexical_top_k: int = 20
    retrieval_final_top_k: int = 8
    retrieval_rrf_k: int = 60
    retrieval_min_dense_similarity: float = 0.20
    retrieval_min_lexical_rank: float = 0.01

    # Comparison & Literature Review (M4)
    comparison_min_papers: int = 2
    comparison_max_papers: int = 5
    literature_review_min_papers: int = 2
    literature_review_max_papers: int = 8

    # Rate Limiting (M5)
    rate_limit_enabled: bool = True
    rate_limit_auth_per_minute: int = 30
    rate_limit_ai_per_minute: int = 20

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
