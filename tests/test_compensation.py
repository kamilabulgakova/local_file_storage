"""Тест компенсации: при сбое сохранения метаданных объект удаляется из MinIO."""

from __future__ import annotations

import io

import pytest
from fastapi import UploadFile
from starlette.datastructures import Headers

from app.filebackend.memory import InMemoryBackend
from app.models.storage import Storage, StorageType
from app.models.user import User, UserRole
from app.repositories.file import FileRepository
from app.repositories.folder import FolderRepository
from app.repositories.grant import GrantRepository
from app.repositories.storage import StorageRepository
from app.services.file import FileService
from app.services.permissions import PermissionService


async def test_upload_compensates_on_db_failure(session_factory):
    backend = InMemoryBackend()
    async with session_factory() as s:
        owner = User(email="o@e.com", hashed_password="x", role=UserRole.user)
        s.add(owner)
        await s.flush()
        storage = Storage(name="S", owner_id=owner.id, type=StorageType.personal)
        s.add(storage)
        await s.commit()
        owner_id, storage_id = owner.id, storage.id

    async with session_factory() as s:
        file_repo = FileRepository(s)
        perms = PermissionService(StorageRepository(s), FolderRepository(s), GrantRepository(s))
        service = FileService(s, file_repo, perms, backend)

        # Метаданные не сохранятся, а компенсация без брокера упадёт в прямое удаление.
        async def fail_add(_instance):
            raise RuntimeError("DB down")

        file_repo.add = fail_add

        def no_broker(_keys):
            raise RuntimeError("no broker")

        service._enqueue_delete = staticmethod(no_broker)

        owner = await s.get(User, owner_id)
        upload = UploadFile(
            filename="x.txt",
            file=io.BytesIO(b"payload"),
            headers=Headers({"content-type": "text/plain"}),
        )
        with pytest.raises(RuntimeError):
            await service.upload(owner, storage_id, upload)

    # Объект-сирота должен быть удалён компенсацией.
    assert backend.objects == {}
