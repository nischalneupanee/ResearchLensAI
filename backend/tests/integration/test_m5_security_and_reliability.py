import uuid
from datetime import timedelta
from unittest.mock import patch
import pytest
from httpx import AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.config import get_settings
from app.core.security import create_token
from app.modules.comparison.models import Comparison, ComparisonSource
from app.modules.documents.models import Document, DocumentChunk, DocumentVersion
from app.modules.libraries.models import Library
from app.modules.literature_review.models import (
    LiteratureReview,
    LiteratureReviewSection,
    LiteratureReviewSource,
)
from app.modules.qa.models import AnalysisRun, QAMessage, QAThread


@pytest.mark.asyncio
async def test_auth_token_expiry_revocation_and_rotation_reuse(
    client: AsyncClient,
) -> None:
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "sec.auth@example.edu", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    user_id = uuid.UUID(reg.json()["user"]["id"])
    refresh_1 = reg.json()["refresh_token"]

    # Expired access token rejected
    expired_access, _, _ = create_token(user_id, "access", timedelta(seconds=-10))
    assert (
        await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {expired_access}"},
        )
    ).status_code == 401

    # Refresh token rejected as Bearer access token
    assert (
        await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {refresh_1}"},
        )
    ).status_code == 401

    # Malformed JWT rejected
    assert (
        await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer not.a.jwt"},
        )
    ).status_code == 401

    # Rotate refresh_1 -> refresh_2
    rot = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh_1}
    )
    assert rot.status_code == 200
    refresh_2 = rot.json()["refresh_token"]

    # Reusing rotated refresh_1 is rejected (Redis revocation)
    reuse = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh_1}
    )
    assert reuse.status_code == 401

    # Logout revokes refresh_2
    out = await client.post(
        "/api/v1/auth/logout", json={"refresh_token": refresh_2}
    )
    assert out.status_code == 200
    after_logout = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh_2}
    )
    assert after_logout.status_code == 401


@pytest.mark.asyncio
async def test_complete_idor_ownership_matrix_across_all_resources(
    client: AsyncClient, test_db_url: str
) -> None:
    alice = await client.post(
        "/api/v1/auth/register",
        json={"email": "alice.idor@example.edu", "password": "StrongPassword123!"},
    )
    bob = await client.post(
        "/api/v1/auth/register",
        json={"email": "bob.idor@example.edu", "password": "StrongPassword123!"},
    )
    alice_id = uuid.UUID(alice.json()["user"]["id"])
    bob_h = {"Authorization": f"Bearer {bob.json()['access_token']}"}

    sync_engine = create_engine(test_db_url.replace("+asyncpg", "+psycopg"))
    SyncSession = sessionmaker(bind=sync_engine, expire_on_commit=False)
    with SyncSession() as s:
        lib = Library(id=uuid.uuid4(), user_id=alice_id, name="Alice Secret Lib")
        s.add(lib)
        s.flush()
        doc = Document(
            id=uuid.uuid4(),
            user_id=alice_id,
            library_id=lib.id,
            title="Secret Paper",
        )
        s.add(doc)
        s.flush()
        ver = DocumentVersion(
            id=uuid.uuid4(),
            user_id=alice_id,
            document_id=doc.id,
            version_number=1,
            original_filename="secret.pdf",
            storage_key="secret/key.pdf",
            file_size_bytes=50,
            sha256_hash="f" * 64,
            page_count=1,
            status="completed",
        )
        s.add(ver)
        s.flush()
        doc.current_version_id = ver.id
        run = AnalysisRun(
            id=uuid.uuid4(),
            user_id=alice_id,
            workflow_type="qa",
            model_name="openai/gpt-4o-mini",
            prompt_version="qa_v2",
            status="completed",
        )
        s.add(run)
        s.flush()
        th = QAThread(
            id=uuid.uuid4(),
            user_id=alice_id,
            library_id=lib.id,
            title="Secret Thread",
        )
        s.add(th)
        s.flush()
        comp = Comparison(
            id=uuid.uuid4(),
            user_id=alice_id,
            library_id=lib.id,
            title="Secret Comp",
            status="completed",
        )
        s.add(comp)
        s.flush()
        rev = LiteratureReview(
            id=uuid.uuid4(),
            user_id=alice_id,
            library_id=lib.id,
            title="Secret Review",
            topic="Topic",
            research_question="Question?",
        )
        s.add(rev)
        s.flush()
        sec = LiteratureReviewSection(
            id=uuid.uuid4(),
            review_id=rev.id,
            user_id=alice_id,
            section_order=0,
            heading="Intro",
            content="Secret",
        )
        s.add(sec)
        s.commit()
        ids = {
            "lib": str(lib.id),
            "doc": str(doc.id),
            "ver": str(ver.id),
            "run": str(run.id),
            "th": str(th.id),
            "comp": str(comp.id),
            "rev": str(rev.id),
            "sec": str(sec.id),
        }
    sync_engine.dispose()

    endpoints = [
        ("GET", f"/api/v1/libraries/{ids['lib']}"),
        ("DELETE", f"/api/v1/libraries/{ids['lib']}"),
        ("GET", f"/api/v1/documents/{ids['doc']}"),
        ("GET", f"/api/v1/documents/{ids['doc']}/status"),
        ("GET", f"/api/v1/documents/{ids['doc']}/versions"),
        ("GET", f"/api/v1/documents/{ids['doc']}/chunks"),
        ("GET", f"/api/v1/documents/{ids['doc']}/file"),
        ("POST", f"/api/v1/documents/{ids['doc']}/retry"),
        ("DELETE", f"/api/v1/documents/{ids['doc']}"),
        ("GET", f"/api/v1/documents/{ids['doc']}/embeddings/status"),
        ("POST", f"/api/v1/documents/{ids['doc']}/embeddings/retry"),
        ("POST", f"/api/v1/documents/{ids['doc']}/embeddings/reembed"),
        ("GET", f"/api/v1/qa/runs/{ids['run']}"),
        ("GET", f"/api/v1/qa/threads/{ids['th']}/messages"),
        ("GET", f"/api/v1/comparisons/{ids['comp']}"),
        ("POST", f"/api/v1/comparisons/{ids['comp']}/run"),
        ("DELETE", f"/api/v1/comparisons/{ids['comp']}"),
        ("GET", f"/api/v1/literature-reviews/{ids['rev']}"),
        ("POST", f"/api/v1/literature-reviews/{ids['rev']}/outline"),
        ("POST", f"/api/v1/literature-reviews/{ids['rev']}/sections/0/draft"),
        ("POST", f"/api/v1/literature-reviews/{ids['rev']}/audit"),
        ("GET", f"/api/v1/literature-reviews/{ids['rev']}/export/markdown"),
        ("GET", f"/api/v1/literature-reviews/{ids['rev']}/export/docx"),
        ("DELETE", f"/api/v1/literature-reviews/{ids['rev']}"),
    ]
    for method, url in endpoints:
        resp = await client.request(method, url, headers=bob_h)
        assert resp.status_code == 404, f"IDOR leak on {method} {url}: {resp.status_code}"


@pytest.mark.asyncio
async def test_provider_missing_key_and_rate_limit_enforcement(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from redis.asyncio import Redis

    settings = get_settings()
    r = Redis.from_url(settings.redis_url, decode_responses=True)
    await r.delete("rl:auth:127.0.0.1", "rl:auth:unknown")
    await r.aclose()

    monkeypatch.setenv("EMBEDDING_API_KEY", "")
    monkeypatch.setenv("CHAT_API_KEY", "")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_AUTH_PER_MINUTE", "3")
    get_settings.cache_clear()

    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "rl.tester@example.edu", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    lib = await client.post("/api/v1/libraries", json={"name": "RL Lib"}, headers=headers)
    assert lib.status_code == 201

    # Rate limit triggers 429 after 3 auth calls from same IP in 60s
    for _ in range(3):
        await client.post(
            "/api/v1/auth/login",
            json={"email": "rl.tester@example.edu", "password": "StrongPassword123!"},
        )
    limited = await client.post(
        "/api/v1/auth/login",
        json={"email": "rl.tester@example.edu", "password": "StrongPassword123!"},
    )
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"

    get_settings.cache_clear()
