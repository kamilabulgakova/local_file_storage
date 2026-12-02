"""Тесты аутентификации и профиля."""

from __future__ import annotations

from httpx import AsyncClient

from tests.conftest import auth_headers, register


async def test_register_creates_personal_storage(client: AsyncClient):
    await register(client, "alice@ex.com")
    headers = await auth_headers(client, "alice@ex.com")
    resp = await client.get("/storages", headers=headers)
    assert resp.status_code == 200
    storages = resp.json()
    assert len(storages) == 1
    assert storages[0]["type"] == "personal"


async def test_register_duplicate_email_conflict(client: AsyncClient):
    await register(client, "dup@ex.com")
    resp = await client.post(
        "/auth/register", json={"email": "dup@ex.com", "password": "secret123"}
    )
    assert resp.status_code == 409


async def test_register_email_case_insensitive(client: AsyncClient):
    await register(client, "Mixed@Ex.com")
    resp = await client.post(
        "/auth/register", json={"email": "mixed@ex.com", "password": "secret123"}
    )
    assert resp.status_code == 409


async def test_login_wrong_password(client: AsyncClient):
    await register(client, "bob@ex.com")
    resp = await client.post("/auth/login", json={"email": "bob@ex.com", "password": "WRONG"})
    assert resp.status_code == 401


async def test_me_requires_auth(client: AsyncClient):
    resp = await client.get("/users/me")
    assert resp.status_code == 401


async def test_me_and_patch(client: AsyncClient):
    headers = await auth_headers(client, "carol@ex.com")
    resp = await client.get("/users/me", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["email"] == "carol@ex.com"

    resp = await client.patch("/users/me", headers=headers, json={"full_name": "Carol Q"})
    assert resp.status_code == 200
    assert resp.json()["full_name"] == "Carol Q"


async def test_refresh_flow(client: AsyncClient):
    await register(client, "dave@ex.com")
    login = await client.post("/auth/login", json={"email": "dave@ex.com", "password": "secret123"})
    tokens = login.json()
    resp = await client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert resp.status_code == 200
    assert "access_token" in resp.json()

    # access-токен нельзя использовать как refresh
    resp = await client.post("/auth/refresh", json={"refresh_token": tokens["access_token"]})
    assert resp.status_code == 401


async def test_weak_password_rejected(client: AsyncClient):
    resp = await client.post("/auth/register", json={"email": "weak@ex.com", "password": "123"})
    assert resp.status_code == 422
