import pytest
from httpx import AsyncClient


async def _register_user(
    client: AsyncClient, email: str, password: str = "ResearchPass123!"
) -> dict:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": "Researcher"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_health_endpoint(client: AsyncClient) -> None:
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_auth_register_login_me_refresh_and_protected_guard(
    client: AsyncClient,
) -> None:
    # Unauthenticated access is rejected
    unauth = await client.get("/api/v1/auth/me")
    assert unauth.status_code == 401
    assert unauth.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"

    # Register
    reg = await _register_user(client, "alice@example.edu")
    assert reg["user"]["email"] == "alice@example.edu"
    access_token = reg["access_token"]
    refresh_token = reg["refresh_token"]

    # Duplicate email rejected
    dup = await client.post(
        "/api/v1/auth/register",
        json={"email": "alice@example.edu", "password": "ResearchPass123!"},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"

    # Me endpoint
    me = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {access_token}"}
    )
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.edu"

    # Wrong password rejected
    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.edu", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    # Valid login
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.edu", "password": "ResearchPass123!"},
    )
    assert login.status_code == 200
    assert "access_token" in login.json()

    # Refresh token flow
    refreshed = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh_token}
    )
    assert refreshed.status_code == 200
    assert refreshed.json()["user"]["email"] == "alice@example.edu"


@pytest.mark.asyncio
async def test_library_crud_and_user_ownership_isolation(
    client: AsyncClient,
) -> None:
    alice = await _register_user(client, "alice.lib@example.edu")
    bob = await _register_user(client, "bob.lib@example.edu")
    alice_headers = {"Authorization": f"Bearer {alice['access_token']}"}
    bob_headers = {"Authorization": f"Bearer {bob['access_token']}"}

    # Alice creates a library
    create_resp = await client.post(
        "/api/v1/libraries",
        json={"name": "RAG Evaluation", "description": "Papers on RAG benchmarks"},
        headers=alice_headers,
    )
    assert create_resp.status_code == 201
    lib_id = create_resp.json()["id"]
    assert create_resp.json()["document_count"] == 0

    # Duplicate library name for Alice rejected
    dup_resp = await client.post(
        "/api/v1/libraries",
        json={"name": "RAG Evaluation"},
        headers=alice_headers,
    )
    assert dup_resp.status_code == 409

    # Bob cannot list, read, update, delete, or list documents of Alice's library
    bob_list = await client.get("/api/v1/libraries", headers=bob_headers)
    assert bob_list.status_code == 200
    assert bob_list.json() == []

    bob_get = await client.get(f"/api/v1/libraries/{lib_id}", headers=bob_headers)
    assert bob_get.status_code == 404

    bob_patch = await client.patch(
        f"/api/v1/libraries/{lib_id}",
        json={"name": "Hijacked"},
        headers=bob_headers,
    )
    assert bob_patch.status_code == 404

    bob_docs = await client.get(
        f"/api/v1/libraries/{lib_id}/documents", headers=bob_headers
    )
    assert bob_docs.status_code == 404

    bob_del = await client.delete(f"/api/v1/libraries/{lib_id}", headers=bob_headers)
    assert bob_del.status_code == 404

    # Alice can update and list documents (empty in M1) and delete
    alice_docs = await client.get(
        f"/api/v1/libraries/{lib_id}/documents", headers=alice_headers
    )
    assert alice_docs.status_code == 200
    assert alice_docs.json()["items"] == []
    assert alice_docs.json()["total"] == 0

    alice_patch = await client.patch(
        f"/api/v1/libraries/{lib_id}",
        json={"name": "RAG Evaluation 2025"},
        headers=alice_headers,
    )
    assert alice_patch.status_code == 200
    assert alice_patch.json()["name"] == "RAG Evaluation 2025"

    alice_del = await client.delete(
        f"/api/v1/libraries/{lib_id}", headers=alice_headers
    )
    assert alice_del.status_code == 204
