from dataclasses import dataclass
from fastapi import status
from app.core.config import Settings, get_settings
from app.core.errors import AppError


@dataclass(frozen=True)
class ProviderConfig:
    """Resolved LiteLLM provider configuration for either chat or embeddings."""

    model: str
    api_key: str
    api_base: str | None = None
    dimensions: int | None = None


class LLMProviderConfigError(AppError):
    """Raised when a live AI feature is invoked without valid provider credentials."""

    def __init__(self, target: str, message: str) -> None:
        super().__init__(
            code="AI_PROVIDER_NOT_CONFIGURED",
            message=f"{target} provider configuration error: {message}",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


def get_chat_provider_config(settings: Settings | None = None) -> ProviderConfig:
    """Validate and return chat model settings without making a network call."""
    cfg = settings or get_settings()
    if not cfg.chat_api_key:
        raise LLMProviderConfigError("Chat", "CHAT_API_KEY is not configured.")
    return ProviderConfig(
        model=cfg.chat_model,
        api_key=cfg.chat_api_key,
        api_base=cfg.chat_api_base,
    )


def get_embedding_provider_config(settings: Settings | None = None) -> ProviderConfig:
    """Validate and return embedding model settings without making a network call."""
    cfg = settings or get_settings()
    if not cfg.embedding_api_key:
        raise LLMProviderConfigError("Embedding", "EMBEDDING_API_KEY is not configured.")
    if cfg.embedding_dimensions <= 0:
        raise LLMProviderConfigError("Embedding", "EMBEDDING_DIMENSIONS must be positive.")
    return ProviderConfig(
        model=cfg.embedding_model,
        api_key=cfg.embedding_api_key,
        api_base=cfg.embedding_api_base,
        dimensions=cfg.embedding_dimensions,
    )
