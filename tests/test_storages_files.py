"""Интеграционные тесты хранилищ, папок и файлов."""

from __future__ import annotations

from httpx import AsyncClient

from tests.conftest import auth_headers, register


async def _make_storage(client: AsyncClient, headers: dict, **payload) -> str:
    payload.setdefault("name", "Storage")
    resp = await client.post("/storages", headers=headers, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def test_create_storage_is_shared(client: AsyncClient):
    headers = await auth_headers(client, "u1@ex.com")
    resp = await client.post("/storages", headers=headers, json={"name": "Team"})
    assert resp.status_code == 201
    assert resp.json()["type"] == "shared"


async def test_folder_create_and_list(client: AsyncClient):
    headers = await auth_headers(client, "u2@ex.com")
    sid = await _make_storage(client, headers)
    resp = await client.post(f"/storages/{sid}/folders", headers=headers, json={"name": "docs"})
    assert resp.status_code == 201
    folder_id = resp.json()["id"]

    # вложенная папка
    resp = await client.post(
        f"/storages/{sid}/folders",
        headers=headers,
        json={"name": "sub", "parent_folder_id": folder_id},
    )
    assert resp.status_code == 201

    resp = await client.get(f"/storages/{sid}/folders", headers=headers)
    assert resp.status_code == 200
    assert len(resp.json()) == 1  # только корневой уровень

    resp = await client.get(
        f"/storages/{sid}/folders", headers=headers, params={"parent_folder_id": folder_id}
    )
    assert len(resp.json()) == 1


async def test_upload_download_delete_restore(client: AsyncClient, backend):
    headers = await auth_headers(client, "u3@ex.com")
    sid = await _make_storage(client, headers)

    files = {"upload": ("note.txt", b"hello world", "text/plain")}
    resp = await client.post(f"/storages/{sid}/files", headers=headers, files=files)
    assert resp.status_code == 201
    file_id = resp.json()["id"]
    assert resp.json()["size_bytes"] == 11
    assert len(backend.objects) == 1

    # download → redirect на presigned URL
    resp = await client.get(f"/files/{file_id}", headers=headers)
    assert resp.status_code == 307
    assert resp.headers["location"].startswith("memory://")

    # soft delete
    resp = await client.delete(f"/files/{file_id}", headers=headers)
    assert resp.status_code == 204

    # удалённый файл не скачать
    resp = await client.get(f"/files/{file_id}", headers=headers)
    assert resp.status_code == 404

    # restore
    resp = await client.post(f"/files/{file_id}/restore", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["deleted_at"] is None


async def test_extension_whitelist_blocks(client: AsyncClient):
    headers = await auth_headers(client, "u4@ex.com")
    sid = await _make_storage(client, headers, allowed_extensions=["txt"])
    files = {"upload": ("bad.exe", b"MZ", "application/octet-stream")}
    resp = await client.post(f"/storages/{sid}/files", headers=headers, files=files)
    assert resp.status_code == 422


async def test_mime_whitelist_blocks(client: AsyncClient):
    headers = await auth_headers(client, "u5@ex.com")
    sid = await _make_storage(client, headers, allowed_mime_types=["image/png"])
    files = {"upload": ("note.txt", b"hi", "text/plain")}
    resp = await client.post(f"/storages/{sid}/files", headers=headers, files=files)
    assert resp.status_code == 422


async def test_storage_quota_enforced(client: AsyncClient, backend):
    headers = await auth_headers(client, "u6@ex.com")
    sid = await _make_storage(client, headers, storage_limit_bytes=10)
    files = {"upload": ("big.txt", b"x" * 20, "text/plain")}
    resp = await client.post(f"/storages/{sid}/files", headers=headers, files=files)
    assert resp.status_code == 413
    # объект не должен остаться в бэкенде (compensation/abort)
    assert len(backend.objects) == 0


async def test_trash_purge(client: AsyncClient, backend):
    headers = await auth_headers(client, "u7@ex.com")
    sid = await _make_storage(client, headers)
    files = {"upload": ("a.txt", b"data", "text/plain")}
    file_id = (await client.post(f"/storages/{sid}/files", headers=headers, files=files)).json()[
        "id"
    ]
    await client.delete(f"/files/{file_id}", headers=headers)

    resp = await client.delete("/trash", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["purged"] == 1
    # удаление объекта из MinIO поставлено в фоновую задачу
    assert backend.enqueued == ["k"] or len(backend.enqueued) == 1


async def test_delete_storage_removes_everything(client: AsyncClient, backend):
    headers = await auth_headers(client, "del-owner@ex.com")
    sid = await _make_storage(client, headers)

    # папка, файл, публичная ссылка и грант другому пользователю
    assert (
        await client.post(f"/storages/{sid}/folders", headers=headers, json={"name": "docs"})
    ).status_code == 201
    files = {"upload": ("a.txt", b"data", "text/plain")}
    file_id = (await client.post(f"/storages/{sid}/files", headers=headers, files=files)).json()[
        "id"
    ]
    link = await client.post(f"/files/{file_id}/link", headers=headers, json={})
    assert link.status_code == 201
    token = link.json()["token"]
    guest_id = await register(client, "del-guest@ex.com")
    assert (
        await client.post(
            f"/storages/{sid}/access",
            headers=headers,
            json={"user_id": guest_id, "permission": "read"},
        )
    ).status_code == 201
    assert len(backend.objects) == 1

    # полное удаление
    assert (await client.delete(f"/storages/{sid}", headers=headers)).status_code == 204

    # всё, что было связано с хранилищем, недоступно
    assert (await client.get(f"/storages/{sid}", headers=headers)).status_code == 404
    assert (await client.get(f"/files/{file_id}", headers=headers)).status_code == 404
    assert (await client.get(f"/public/{token}")).status_code == 404
    # объект MinIO поставлен в фоновую очередь на удаление
    assert len(backend.enqueued) == 1
    # у гостя хранилище больше не числится
    guest = await auth_headers(client, "del-guest@ex.com")
    listed = (await client.get("/storages", headers=guest)).json()
    assert all(s["id"] != sid for s in listed)


async def test_delete_personal_storage_forbidden(client: AsyncClient):
    headers = await auth_headers(client, "personal@ex.com")
    storages = (await client.get("/storages", headers=headers)).json()
    personal_id = next(s["id"] for s in storages if s["type"] == "personal")
    resp = await client.delete(f"/storages/{personal_id}", headers=headers)
    assert resp.status_code == 422


async def test_delete_storage_requires_full_permission(client: AsyncClient):
    owner = await auth_headers(client, "del-owner2@ex.com")
    sid = await _make_storage(client, owner)
    intruder = await auth_headers(client, "intruder2@ex.com")
    assert (await client.delete(f"/storages/{sid}", headers=intruder)).status_code == 403


async def test_isolation_between_users(client: AsyncClient):
    owner = await auth_headers(client, "owner@ex.com")
    sid = await _make_storage(client, owner)
    intruder = await auth_headers(client, "intruder@ex.com")
    assert (await client.get(f"/storages/{sid}", headers=intruder)).status_code == 403
    files = {"upload": ("a.txt", b"data", "text/plain")}
    resp = await client.post(f"/storages/{sid}/files", headers=intruder, files=files)
    assert resp.status_code == 403
