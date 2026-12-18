import uuid
from datetime import timedelta
import jwt
import pytest
from app.core.config import Settings
from app.core.llm import (
    LLMProviderConfigError,
    get_chat_provider_config,
    get_embedding_provider_config,
)
from app.core.security import (
    create_token,
    decode_token,
    hash_password,
    verify_password,
)


def test_password_hashing_and_verification() -> None:
    hashed = hash_password("StrongPass123!")
    assert hashed != "StrongPass123!"
    assert verify_password("StrongPass123!", hashed) is True
    assert verify_password("WrongPass!", hashed) is False


def test_jwt_access_and_refresh_type_enforcement() -> None:
    user_id = uuid.uuid4()
    access, _, _ = create_token(user_id, "access", timedelta(minutes=15))
    refresh, _, _ = create_token(user_id, "refresh", timedelta(days=7))

    decoded_access = decode_token(access, expected_type="access")
    assert decoded_access["sub"] == str(user_id)

    with pytest.raises(jwt.InvalidTokenError):
        decode_token(access, expected_type="refresh")

    with pytest.raises(jwt.InvalidTokenError):
        decode_token(refresh, expected_type="access")


def test_llm_provider_config_separation_and_missing_keys() -> None:
    settings = Settings(
        chat_model="openai/gpt-4o-mini",
        chat_api_key=None,
        embedding_model="openai/text-embedding-3-small",
        embedding_dimensions=1536,
        embedding_api_key=None,
    )
    with pytest.raises(LLMProviderConfigError, match="CHAT_API_KEY"):
        get_chat_provider_config(settings)

    with pytest.raises(LLMProviderConfigError, match="EMBEDDING_API_KEY"):
        get_embedding_provider_config(settings)

    configured = Settings(
        chat_model="openai/gpt-4o-mini",
        chat_api_key="test-chat-key",
        embedding_model="openai/text-embedding-3-small",
        embedding_dimensions=1536,
        embedding_api_key="test-embed-key",
    )
    chat_cfg = get_chat_provider_config(configured)
    embed_cfg = get_embedding_provider_config(configured)
    assert chat_cfg.api_key == "test-chat-key"
    assert embed_cfg.api_key == "test-embed-key"
    assert embed_cfg.dimensions == 1536
    assert embed_cfg.model == "openai/text-embedding-3-small"
