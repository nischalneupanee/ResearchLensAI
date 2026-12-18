import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch
import fitz
import pytest
from httpx import AsyncClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from app.core.config import get_settings
from app.modules.documents.models import DocumentChunk
from app.modules.ingestion.tasks import process_document_version_sync


def _build_pdf_bytes(text: str | None) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    if text:
        page.insert_text((72, 72), text)
    doc.set_metadata({"title": "Integration Test Paper", "author": "Grace Hopper"})
    data = doc.tobytes()
    doc.close()
    return data


async def _register_and_create_lib(
    client: AsyncClient, email: str, lib_name: str
) -> tuple[dict[str, str], str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Tester"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    lib = await client.post(
        "/api/v1/libraries", json={"name": lib_name}, headers=headers
    )
    assert lib.status_code == 201
    return headers, lib.json()["id"]


@pytest.mark.asyncio
async def test_pdf_upload_ingestion_idempotency_download_and_delete(
    client: AsyncClient, tmp_path: Path, test_db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PDF_STORAGE_DIR", str(tmp_path))
    get_settings.cache_clear()

    sync_url = test_db_url.replace("+asyncpg", "+psycopg")
    sync_engine = create_engine(sync_url)
    SyncSession = sessionmaker(bind=sync_engine, expire_on_commit=False)

    alice_headers, lib_id = await _register_and_create_lib(
        client, "alice.m2@example.edu", "M2 Papers"
    )
    bob_headers, _ = await _register_and_create_lib(
        client, "bob.m2@example.edu", "Bob Papers"
    )

    pdf_bytes = _build_pdf_bytes(
        "Abstract\n\nThis paper evaluates structured PDF ingestion and page-level chunking.\n\n"
        "1. Introduction\n\nReliable research tools preserve source pages and ownership boundaries."
    )

    # Bob cannot upload into Alice's library
    bob_upload = await client.post(
        f"/api/v1/libraries/{lib_id}/documents",
        files={"file": ("paper.pdf", pdf_bytes, "application/pdf")},
        headers=bob_headers,
    )
    assert bob_upload.status_code == 404

    # Alice uploads valid PDF (mock Celery .delay so we invoke sync processor deterministically)
    with patch("app.modules.documents.service.ingest_document_version_task") as mock_task:
        mock_task.delay.return_value = MagicMock(id="task-123")
        up = await client.post(
            f"/api/v1/libraries/{lib_id}/documents",
            files={"file": ("paper.pdf", pdf_bytes, "application/pdf")},
            headers=alice_headers,
        )
    assert up.status_code == 202
    payload = up.json()
    doc_id = payload["document"]["id"]
    ver_id = payload["version"]["id"]
    job_id = payload["job"]["id"]
    assert payload["version"]["status"] == "queued"

    # Duplicate upload in same library rejected
    with patch("app.modules.documents.service.ingest_document_version_task"):
        dup = await client.post(
            f"/api/v1/libraries/{lib_id}/documents",
            files={"file": ("paper_copy.pdf", pdf_bytes, "application/pdf")},
            headers=alice_headers,
        )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "DUPLICATE_DOCUMENT"

    # Execute ingestion synchronously
    with SyncSession() as session:
        res1 = process_document_version_sync(
            session, version_id=uuid.UUID(ver_id), job_id=uuid.UUID(job_id)
        )
        assert res1 == "completed"
        # Idempotent second call
        res2 = process_document_version_sync(
            session, version_id=uuid.UUID(ver_id), job_id=uuid.UUID(job_id)
        )
        assert res2 == "already_completed"
        chunks = session.execute(
            select(DocumentChunk).where(
                DocumentChunk.document_version_id == uuid.UUID(ver_id)
            )
        ).scalars().all()
        assert len(chunks) >= 1

    # Alice inspects detail, chunks, and downloads PDF
    detail = await client.get(f"/api/v1/documents/{doc_id}", headers=alice_headers)
    assert detail.status_code == 200
    assert detail.json()["latest_version"]["status"] == "completed"
    assert detail.json()["latest_version"]["page_count"] == 1
    assert detail.json()["chunk_count"] >= 1

    chunks_resp = await client.get(
        f"/api/v1/documents/{doc_id}/chunks", headers=alice_headers
    )
    assert chunks_resp.status_code == 200
    assert chunks_resp.json()["total"] >= 1

    dl = await client.get(f"/api/v1/documents/{doc_id}/file", headers=alice_headers)
    assert dl.status_code == 200
    assert dl.headers["content-type"].startswith("application/pdf")
    assert dl.content.startswith(b"%PDF-")

    # Cross-user access denied for Bob
    for method, url in [
        ("GET", f"/api/v1/documents/{doc_id}"),
        ("GET", f"/api/v1/documents/{doc_id}/status"),
        ("GET", f"/api/v1/documents/{doc_id}/chunks"),
        ("GET", f"/api/v1/documents/{doc_id}/file"),
        ("POST", f"/api/v1/documents/{doc_id}/retry"),
        ("DELETE", f"/api/v1/documents/{doc_id}"),
    ]:
        r = await client.request(method, url, headers=bob_headers)
        assert r.status_code == 404

    # Alice deletes document and file is cleaned up
    stored_files = list(tmp_path.rglob("*.pdf"))
    assert len(stored_files) == 1
    del_resp = await client.delete(f"/api/v1/documents/{doc_id}", headers=alice_headers)
    assert del_resp.status_code == 204
    assert list(tmp_path.rglob("*.pdf")) == []

    sync_engine.dispose()
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_scanned_pdf_failure_and_retry(
    client: AsyncClient, tmp_path: Path, test_db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PDF_STORAGE_DIR", str(tmp_path))
    get_settings.cache_clear()

    sync_url = test_db_url.replace("+asyncpg", "+psycopg")
    sync_engine = create_engine(sync_url)
    SyncSession = sessionmaker(bind=sync_engine, expire_on_commit=False)

    headers, lib_id = await _register_and_create_lib(
        client, "scan.tester@example.edu", "Scan Lab"
    )
    blank_pdf = _build_pdf_bytes(None)

    with patch("app.modules.documents.service.ingest_document_version_task") as mock_task:
        mock_task.delay.return_value = MagicMock(id="task-scan")
        up = await client.post(
            f"/api/v1/libraries/{lib_id}/documents",
            files={"file": ("scanned.pdf", blank_pdf, "application/pdf")},
            headers=headers,
        )
    assert up.status_code == 202
    doc_id = up.json()["document"]["id"]
    ver_id = up.json()["version"]["id"]
    job_id = up.json()["job"]["id"]

    with SyncSession() as session:
        res = process_document_version_sync(
            session, version_id=uuid.UUID(ver_id), job_id=uuid.UUID(job_id)
        )
        assert res == "failed"

    st = await client.get(f"/api/v1/documents/{doc_id}/status", headers=headers)
    assert st.status_code == 200
    assert st.json()["status"] == "failed"
    assert st.json()["error_code"] == "PDF_SCANNED_NO_TEXT"

    with patch("app.modules.documents.service.ingest_document_version_task") as mock_task:
        mock_task.delay.return_value = MagicMock(id="task-retry")
        retry_resp = await client.post(
            f"/api/v1/documents/{doc_id}/retry", headers=headers
        )
    assert retry_resp.status_code == 202
    assert retry_resp.json()["status"] == "queued"

    sync_engine.dispose()
    get_settings.cache_clear()
