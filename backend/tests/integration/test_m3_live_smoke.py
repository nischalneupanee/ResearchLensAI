import os
import pytest
from app.core.config import get_settings
from app.modules.embeddings.service import call_litellm_embeddings
from app.modules.qa.service import call_litellm_chat_json


@pytest.mark.skipif(
    os.environ.get("RUN_LIVE_LLM_EVAL") != "1",
    reason="Live provider smoke test requires RUN_LIVE_LLM_EVAL=1 and real API keys.",
)
def test_live_provider_smoke() -> None:
    cfg = get_settings()
    if not cfg.embedding_api_key or not cfg.chat_api_key:
        pytest.skip("EMBEDDING_API_KEY and CHAT_API_KEY must both be set.")

    vecs = call_litellm_embeddings(
        ["Hybrid retrieval combines dense and lexical search."],
        cfg.embedding_model,
        cfg.embedding_api_key,
        cfg.embedding_api_base,
        cfg.embedding_dimensions,
    )
    assert len(vecs) == 1
    assert len(vecs[0]) == cfg.embedding_dimensions

    parsed, in_tok, out_tok = call_litellm_chat_json(
        "Respond with JSON {\"ok\": true}.",
        "Confirm.",
        cfg.chat_model,
        cfg.chat_api_key,
        cfg.chat_api_base,
    )
    assert isinstance(parsed, dict)
    assert in_tok > 0 and out_tok > 0
