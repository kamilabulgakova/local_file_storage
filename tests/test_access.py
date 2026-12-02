"""Тесты обмена доступом и публичных ссылок."""

from __future__ import annotations

import uuid

from httpx import AsyncClient

from tests.conftest import auth_headers, register


async def _storage_with_file(client: AsyncClient, headers: dict) -> tuple[str, str]:
    sid = (await client.post("/storages", headers=headers, json={"name": "S"})).json()["id"]
    files = {"upload": ("doc.txt", b"secret", "text/plain")}
    fid = (await client.post(f"/storages/{sid}/files", headers=headers, files=files)).json()["id"]
    return sid, fid


async def test_grant_and_revoke(client: AsyncClient):
    owner = await auth_headers(client, "owner@ex.com")
    bob_id = await register(client, "bob@ex.com")
    bob = await auth_headers(client, "bob@ex.com")
    sid, fid = await _storage_with_file(client, owner)

    assert (await client.get(f"/storages/{sid}", headers=bob)).status_code == 403

    resp = await client.post(
        f"/storages/{sid}/access", headers=owner, json={"user_id": bob_id, "permission": "full"}
    )
    assert resp.status_code == 201
    assert (await client.get(f"/storages/{sid}", headers=bob)).status_code == 200
    assert (await client.get(f"/files/{fid}", headers=bob)).status_code == 307

    resp = await client.delete(f"/storages/{sid}/access/{bob_id}", headers=owner)
    assert resp.status_code == 204
    assert (await client.get(f"/storages/{sid}", headers=bob)).status_code == 403


async def test_grantee_cannot_redelegate(client: AsyncClient):
    owner = await auth_headers(client, "owner@ex.com")
    bob_id = await register(client, "bob@ex.com")
    bob = await auth_headers(client, "bob@ex.com")
    carol_id = await register(client, "carol@ex.com")
    sid, _ = await _storage_with_file(client, owner)

    await client.post(
        f"/storages/{sid}/access", headers=owner, json={"user_id": bob_id, "permission": "full"}
    )
    # bob с full пытается выдать доступ carol — запрещено (только владелец)
    resp = await client.post(
        f"/storages/{sid}/access", headers=bob, json={"user_id": carol_id, "permission": "read"}
    )
    assert resp.status_code == 403


async def test_read_permission_cannot_write(client: AsyncClient):
    owner = await auth_headers(client, "owner@ex.com")
    bob_id = await register(client, "bob@ex.com")
    bob = await auth_headers(client, "bob@ex.com")
    sid, fid = await _storage_with_file(client, owner)

    await client.post(
        f"/storages/{sid}/access", headers=owner, json={"user_id": bob_id, "permission": "read"}
    )
    # чтение разрешено
    assert (await client.get(f"/files/{fid}", headers=bob)).status_code == 307
    # запись (загрузка) запрещена
    files = {"upload": ("x.txt", b"data", "text/plain")}
    resp = await client.post(f"/storages/{sid}/files", headers=bob, files=files)
    assert resp.status_code == 403
    # удаление запрещено
    assert (await client.delete(f"/files/{fid}", headers=bob)).status_code == 403


async def test_public_link_lifecycle(client: AsyncClient):
    owner = await auth_headers(client, "owner@ex.com")
    _, fid = await _storage_with_file(client, owner)

    resp = await client.post(f"/files/{fid}/link", headers=owner, json={"expires_in_days": 7})
    assert resp.status_code == 201
    token = resp.json()["token"]

    # доступ без аутентификации
    resp = await client.get(f"/public/{token}")
    assert resp.status_code == 307
    assert resp.headers["location"].startswith("memory://")


async def test_public_link_invalid_token(client: AsyncClient):
    resp = await client.get(f"/public/{uuid.uuid4()}")
    assert resp.status_code == 404
