import hashlib
import uuid
from unittest.mock import MagicMock, patch
import pytest
from httpx import AsyncClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from app.core.config import Settings, get_settings
from app.modules.documents.models import Document, DocumentChunk, DocumentVersion
from app.modules.embeddings.service import embed_document_version_sync
from app.modules.libraries.models import Library


def _fake_embedder(
    texts: list[str], model: str, api_key: str, api_base: str | None, dims: int
) -> list[list[float]]:
    vectors: list[list[float]] = []
    for txt in texts:
        vec = [0.0] * dims
        for tok in txt.lower().split():
            idx = int(hashlib.sha256(tok.encode()).hexdigest(), 16) % dims
            vec[idx] += 1.0
        norm = sum(v * v for v in vec) ** 0.5 or 1.0
        vectors.append([v / norm for v in vec])
    return vectors


@pytest.mark.asyncio
async def test_m3_embedding_idempotency_hybrid_qa_ownership_and_abstention(
    client: AsyncClient, test_db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EMBEDDING_API_KEY", "test-embed-key")
    monkeypatch.setenv("CHAT_API_KEY", "test-chat-key")
    get_settings.cache_clear()

    # Register Alice and Bob
    alice = await client.post(
        "/api/v1/auth/register",
        json={"email": "alice.m3@example.edu", "password": "StrongPassword123!"},
    )
    bob = await client.post(
        "/api/v1/auth/register",
        json={"email": "bob.m3@example.edu", "password": "StrongPassword123!"},
    )
    alice_id = uuid.UUID(alice.json()["user"]["id"])
    alice_h = {"Authorization": f"Bearer {alice.json()['access_token']}"}
    bob_h = {"Authorization": f"Bearer {bob.json()['access_token']}"}

    # Seed Alice's library, completed document, and 2 chunks via sync session
    sync_engine = create_engine(test_db_url.replace("+asyncpg", "+psycopg"))
    SyncSession = sessionmaker(bind=sync_engine, expire_on_commit=False)

    with SyncSession() as session:
        lib = Library(id=uuid.uuid4(), user_id=alice_id, name="M3 RAG Papers")
        doc = Document(
            id=uuid.uuid4(),
            user_id=alice_id,
            library_id=lib.id,
            title="Grounded RAG Systems",
        )
        ver = DocumentVersion(
            id=uuid.uuid4(),
            user_id=alice_id,
            document_id=doc.id,
            version_number=1,
            original_filename="rag.pdf",
            storage_key="eval/rag.pdf",
            file_size_bytes=100,
            sha256_hash="a" * 64,
            page_count=5,
            status="completed",
        )
        c1 = DocumentChunk(
            id=uuid.uuid4(),
            user_id=alice_id,
            document_version_id=ver.id,
            chunk_index=0,
            section_name="Methodology",
            page_start=3,
            page_end=3,
            char_start=0,
            char_end=90,
            content="We use hybrid retrieval with Reciprocal Rank Fusion k=60 and 1536-dim embeddings.",
            token_count=15,
        )
        c2 = DocumentChunk(
            id=uuid.uuid4(),
            user_id=alice_id,
            document_version_id=ver.id,
            chunk_index=1,
            section_name="Results",
            page_start=5,
            page_end=5,
            char_start=91,
            char_end=180,
            content="Evaluation on SciFact-Lite achieved 0.89 Recall@10.",
            token_count=9,
        )
        session.add(lib)
        session.flush()
        session.add(doc)
        session.flush()
        session.add(ver)
        session.flush()
        session.add_all([c1, c2])
        doc.current_version_id = ver.id
        session.commit()

        cfg = Settings(
            embedding_api_key="test-embed-key",
            embedding_model="openai/text-embedding-3-small",
            embedding_dimensions=1536,
        )
        # First embed succeeds
        res1 = embed_document_version_sync(
            session, version_id=ver.id, settings=cfg, embedder=_fake_embedder
        )
        assert res1 == "completed"

        # Second embed is idempotent (skips already embedded chunks)
        mock_embedder = MagicMock(side_effect=_fake_embedder)
        res2 = embed_document_version_sync(
            session, version_id=ver.id, settings=cfg, embedder=mock_embedder
        )
        assert res2 == "already_embedded"
        mock_embedder.assert_not_called()

        c1_id = str(c1.id)
        doc_id = str(doc.id)
        lib_id = str(lib.id)

    # Check embedding status endpoint
    emb_status = await client.get(
        f"/api/v1/documents/{doc_id}/embeddings/status", headers=alice_h
    )
    assert emb_status.status_code == 200
    assert emb_status.json()["embedded_chunks"] == 2

    # Bob cannot access Alice's embedding status or ask against Alice's library
    bob_emb = await client.get(
        f"/api/v1/documents/{doc_id}/embeddings/status", headers=bob_h
    )
    assert bob_emb.status_code == 404
    bob_qa = await client.post(
        "/api/v1/qa/ask",
        json={"library_id": lib_id, "question": "What RRF k was used?"},
        headers=bob_h,
    )
    assert bob_qa.status_code == 404

    # Alice asks grounded question (mock LiteLLM completion & embedding)
    mock_chat = MagicMock(
        return_value=(
            {
                "insufficient_evidence": False,
                "answer_summary": "The system uses hybrid retrieval with RRF k=60.",
                "source_supported_facts": [
                    {
                        "statement": "Hybrid retrieval uses Reciprocal Rank Fusion with k=60.",
                        "citations": [
                            {
                                "chunk_id": c1_id,
                                "page_number": 3,
                                "quote": "Reciprocal Rank Fusion k=60",
                            }
                        ],
                    }
                ],
                "interpretation": "RRF combines dense and lexical signals.",
            },
            120,
            45,
        )
    )
    with (
        patch("app.modules.qa.service.embed_query_text", return_value=(_fake_embedder(["Reciprocal Rank Fusion k=60"], "openai/text-embedding-3-small", "k", None, 1536)[0], "openai/text-embedding-3-small")),
        patch("app.modules.qa.service.call_litellm_chat_json", side_effect=mock_chat),
    ):
        qa_resp = await client.post(
            "/api/v1/qa/ask",
            json={
                "library_id": lib_id,
                "question": "What RRF k was used in hybrid retrieval?",
                "document_ids": [doc_id],
            },
            headers=alice_h,
        )
    assert qa_resp.status_code == 200, qa_resp.text
    qa_data = qa_resp.json()
    assert qa_data["insufficient_evidence"] is False
    assert len(qa_data["citations"]) == 1
    assert qa_data["citations"][0]["page_number"] == 3
    assert qa_data["citations"][0]["document_id"] == doc_id

    # AnalysisRun is retrievable by Alice, hidden from Bob
    run_id = qa_data["analysis_run_id"]
    run_resp = await client.get(f"/api/v1/qa/runs/{run_id}", headers=alice_h)
    assert run_resp.status_code == 200
    assert run_resp.json()["status"] == "completed"
    assert (
        await client.get(f"/api/v1/qa/runs/{run_id}", headers=bob_h)
    ).status_code == 404

    # Out-of-scope question triggers insufficient_evidence abstention without chat call
    with patch(
        "app.modules.qa.service.embed_query_text",
        return_value=([0.0] * 1536, "openai/text-embedding-3-small"),
    ):
        abs_resp = await client.post(
            "/api/v1/qa/ask",
            json={
                "library_id": lib_id,
                "question": "What was the quantum entanglement temperature in Kelvin?",
            },
            headers=alice_h,
        )
    assert abs_resp.status_code == 200
    assert abs_resp.json()["insufficient_evidence"] is True
    assert abs_resp.json()["citations"] == []

    # Topically related question (retrieves c1 via shared "embeddings"/"hybrid"),
    # but requested detail (GPU hardware/batch size) is absent -> model abstains cleanly.
    mock_topical_abstain = MagicMock(
        return_value=(
            {
                "insufficient_evidence": True,
                "answer_summary": "The retrieved passages discuss hybrid retrieval but do not report GPU hardware or batch size.",
                "evidence_gaps": "Missing GPU model and training batch size.",
                "source_supported_facts": [],
                "interpretation": None,
            },
            95,
            30,
        )
    )
    with (
        patch(
            "app.modules.qa.service.embed_query_text",
            return_value=(
                _fake_embedder(
                    ["hybrid retrieval 1536-dim embeddings"],
                    "openai/text-embedding-3-small",
                    "k",
                    None,
                    1536,
                )[0],
                "openai/text-embedding-3-small",
            ),
        ),
        patch(
            "app.modules.qa.service.call_litellm_chat_json",
            side_effect=mock_topical_abstain,
        ),
    ):
        top_resp = await client.post(
            "/api/v1/qa/ask",
            json={
                "library_id": lib_id,
                "question": "What GPU hardware and batch size were used for the 1536-dim embeddings?",
            },
            headers=alice_h,
        )
    assert top_resp.status_code == 200
    top_data = top_resp.json()
    assert top_data["insufficient_evidence"] is True
    assert top_data["source_supported_facts"] == []
    assert len(top_data["supporting_evidence"]) >= 1

    sync_engine.dispose()
    get_settings.cache_clear()
