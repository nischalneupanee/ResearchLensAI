import uuid
from unittest.mock import patch
import pytest
from httpx import AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.config import get_settings
from app.modules.documents.models import Document, DocumentChunk, DocumentVersion
from app.modules.libraries.models import Library


def _seed_two_papers(test_db_url: str, user_id: uuid.UUID):
    sync_engine = create_engine(test_db_url.replace("+asyncpg", "+psycopg"))
    SyncSession = sessionmaker(bind=sync_engine, expire_on_commit=False)
    with SyncSession() as session:
        lib = Library(id=uuid.uuid4(), user_id=user_id, name="M4 Eval Lib")
        session.add(lib)
        session.flush()

        d1 = Document(
            id=uuid.uuid4(),
            user_id=user_id,
            library_id=lib.id,
            title="Paper Alpha",
            authors=["Alice Smith"],
            publication_year=2024,
        )
        d2 = Document(
            id=uuid.uuid4(),
            user_id=user_id,
            library_id=lib.id,
            title="Paper Beta",
            authors=[],
            publication_year=None,
        )
        session.add_all([d1, d2])
        session.flush()

        v1 = DocumentVersion(
            id=uuid.uuid4(),
            user_id=user_id,
            document_id=d1.id,
            version_number=1,
            original_filename="alpha.pdf",
            storage_key="m4/alpha.pdf",
            file_size_bytes=100,
            sha256_hash="1" * 64,
            page_count=4,
            status="completed",
        )
        v2 = DocumentVersion(
            id=uuid.uuid4(),
            user_id=user_id,
            document_id=d2.id,
            version_number=1,
            original_filename="beta.pdf",
            storage_key="m4/beta.pdf",
            file_size_bytes=100,
            sha256_hash="2" * 64,
            page_count=6,
            status="completed",
        )
        session.add_all([v1, v2])
        session.flush()
        d1.current_version_id = v1.id
        d2.current_version_id = v2.id

        c1 = DocumentChunk(
            id=uuid.uuid4(),
            user_id=user_id,
            document_version_id=v1.id,
            chunk_index=0,
            section_name="Methodology",
            page_start=2,
            page_end=2,
            char_start=0,
            char_end=90,
            content="Paper Alpha evaluates dense retrieval on SciFact-Lite achieving 0.85 Recall@10.",
            token_count=14,
        )
        c2 = DocumentChunk(
            id=uuid.uuid4(),
            user_id=user_id,
            document_version_id=v2.id,
            chunk_index=0,
            section_name="Methodology",
            page_start=3,
            page_end=3,
            char_start=0,
            char_end=90,
            content="Paper Beta uses hybrid RRF retrieval and reports 0.91 Recall@10 without sample size.",
            token_count=15,
        )
        session.add_all([c1, c2])
        session.commit()
        ids = {
            "lib_id": str(lib.id),
            "d1_id": str(d1.id),
            "d2_id": str(d2.id),
            "v1_id": str(v1.id),
            "v2_id": str(v2.id),
            "c1_id": str(c1.id),
            "c2_id": str(c2.id),
        }
    sync_engine.dispose()
    return ids


@pytest.mark.asyncio
async def test_m4_comparison_and_literature_review_end_to_end(
    client: AsyncClient, test_db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CHAT_API_KEY", "test-chat-key")
    monkeypatch.setenv("EMBEDDING_API_KEY", "")
    get_settings.cache_clear()

    alice = await client.post(
        "/api/v1/auth/register",
        json={"email": "alice.m4@example.edu", "password": "StrongPassword123!"},
    )
    bob = await client.post(
        "/api/v1/auth/register",
        json={"email": "bob.m4@example.edu", "password": "StrongPassword123!"},
    )
    alice_h = {"Authorization": f"Bearer {alice.json()['access_token']}"}
    bob_h = {"Authorization": f"Bearer {bob.json()['access_token']}"}
    ids = _seed_two_papers(test_db_url, uuid.UUID(alice.json()["user"]["id"]))

    # 1. Comparison LangGraph workflow (mocked completer)
    def fake_comp_completer(system_prompt, user_prompt, model, api_key, api_base):
        if "DIMENSIONS TO EXTRACT" in system_prompt:
            if "Paper Alpha" in user_prompt:
                return (
                    {
                        "dimensions": {
                            "datasets": {
                                "status": "Reported in source",
                                "summary": "SciFact-Lite",
                                "evidence": [
                                    {
                                        "chunk_id": ids["c1_id"],
                                        "page_number": 2,
                                        "quote": "SciFact-Lite",
                                    }
                                ],
                            },
                            "sample_size": {
                                "status": "Reported in source",
                                "summary": "Fake claim with invalid chunk",
                                "evidence": [
                                    {
                                        "chunk_id": str(uuid.uuid4()),
                                        "page_number": 1,
                                        "quote": "invented",
                                    }
                                ],
                            },
                        }
                    },
                    100,
                    50,
                )
            return (
                {
                    "dimensions": {
                        "datasets": {
                            "status": "Not reported",
                            "summary": "Not reported in the supplied passages.",
                            "evidence": [],
                        }
                    }
                },
                100,
                50,
            )
        return (
            {
                "shared_objectives": ["Evaluate retrieval recall."],
                "common_methodologies": [],
                "methodological_differences": ["Alpha uses dense; Beta uses hybrid RRF."],
                "dataset_and_setup_differences": [],
                "findings_comparison": ["Beta reports higher Recall@10."],
                "reported_limitations": [],
                "inconsistencies": [],
                "further_investigation": [],
                "evidence_limitations_note": None,
            },
            80,
            40,
        )

    with patch(
        "app.modules.comparison.service.call_litellm_chat_json",
        side_effect=fake_comp_completer,
    ):
        comp_resp = await client.post(
            "/api/v1/comparisons",
            json={
                "title": "Alpha vs Beta",
                "library_id": ids["lib_id"],
                "document_ids": [ids["d1_id"], ids["d2_id"]],
                "run_immediately": True,
            },
            headers=alice_h,
        )
    assert comp_resp.status_code == 201, comp_resp.text
    comp_data = comp_resp.json()
    assert comp_data["status"] == "completed"
    # Invalid chunk reference was downgraded to Unable to determine
    assert (
        comp_data["matrix_data"]["sample_size"][ids["v1_id"]]["status"]
        == "Unable to determine from the supplied text"
    )
    assert (
        comp_data["matrix_data"]["datasets"][ids["v1_id"]]["status"]
        == "Reported in source"
    )

    # Bob cannot access Alice's comparison or create comparison with Alice's papers
    assert (
        await client.get(f"/api/v1/comparisons/{comp_data['id']}", headers=bob_h)
    ).status_code == 404
    assert (
        await client.post(
            "/api/v1/comparisons",
            json={
                "title": "Unauthorized",
                "document_ids": [ids["d1_id"], ids["d2_id"]],
            },
            headers=bob_h,
        )
    ).status_code == 404

    # 2. Literature Review Studio staged workflow
    def fake_lit_completer(system_prompt, user_prompt, model, api_key, api_base):
        if "outline" in system_prompt.lower():
            return (
                {
                    "outline": [
                        {
                            "heading": "Introduction",
                            "description": "Scope and motivation",
                            "focus_document_ids": [ids["d1_id"], ids["d2_id"]],
                        }
                    ]
                },
                60,
                30,
            )
        return (
            {
                "content": "Paper Alpha achieved 0.85 Recall@10 while Paper Beta reached 0.91 Recall@10.",
                "citations": [
                    {
                        "chunk_id": ids["c1_id"],
                        "page_number": 2,
                        "quote": "achieving 0.85 Recall@10",
                    },
                    {
                        "chunk_id": ids["c2_id"],
                        "page_number": 3,
                        "quote": "reports 0.91 Recall@10",
                    },
                ],
            },
            90,
            45,
        )

    with patch(
        "app.modules.literature_review.service.call_litellm_chat_json",
        side_effect=fake_lit_completer,
    ):
        rev_create = await client.post(
            "/api/v1/literature-reviews",
            json={
                "title": "Retrieval Synthesis",
                "library_id": ids["lib_id"],
                "document_ids": [ids["d1_id"], ids["d2_id"]],
                "topic": "Retrieval recall",
                "research_question": "How do dense and hybrid retrieval compare?",
            },
            headers=alice_h,
        )
        assert rev_create.status_code == 201, rev_create.text
        rev_id = rev_create.json()["id"]

        out_resp = await client.post(
            f"/api/v1/literature-reviews/{rev_id}/outline", headers=alice_h
        )
        assert out_resp.status_code == 200
        assert len(out_resp.json()["outline_json"]) == 1

        draft_resp = await client.post(
            f"/api/v1/literature-reviews/{rev_id}/sections/0/draft",
            headers=alice_h,
        )
        assert draft_resp.status_code == 200
        assert len(draft_resp.json()["sections"][0]["citations_json"]) == 2

    audit_resp = await client.post(
        f"/api/v1/literature-reviews/{rev_id}/audit", headers=alice_h
    )
    assert audit_resp.status_code == 200
    assert audit_resp.json()["grounding_audit_json"]["passed"] is True

    md_resp = await client.get(
        f"/api/v1/literature-reviews/{rev_id}/export/markdown", headers=alice_h
    )
    assert md_resp.status_code == 200
    assert "Retrieval Synthesis" in md_resp.text
    assert "Paper Alpha" in md_resp.text

    docx_resp = await client.get(
        f"/api/v1/literature-reviews/{rev_id}/export/docx", headers=alice_h
    )
    assert docx_resp.status_code == 200
    assert docx_resp.content[:2] == b"PK"  # Valid DOCX zip archive

    # Bob cannot access Alice's review
    assert (
        await client.get(f"/api/v1/literature-reviews/{rev_id}", headers=bob_h)
    ).status_code == 404

    get_settings.cache_clear()
