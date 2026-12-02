"""Тесты фоновых задач Celery (асинхронные реализации)."""

from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy import select

from app.filebackend.memory import InMemoryBackend
from app.models.file import File
from app.models.storage import Storage, StorageType
from app.models.user import User, UserRole
from app.tasks.jobs import _cleanup_trash, _delete_keys


async def _seed(session_factory):
    async with session_factory() as s:
        user = User(email="u@e.com", hashed_password="x", role=UserRole.user)
        s.add(user)
        await s.flush()
        storage = Storage(name="S", owner_id=user.id, type=StorageType.personal)
        s.add(storage)
        await s.flush()
        now = dt.datetime.now(dt.UTC)
        s.add_all(
            [
                File(
                    storage_id=storage.id,
                    owner_id=user.id,
                    original_name="old.txt",
                    size_bytes=1,
                    mime_type="text/plain",
                    s3_key="k_old",
                    deleted_at=now - dt.timedelta(days=40),
                ),
                File(
                    storage_id=storage.id,
                    owner_id=user.id,
                    original_name="recent.txt",
                    size_bytes=1,
                    mime_type="text/plain",
                    s3_key="k_recent",
                    deleted_at=now - dt.timedelta(days=5),
                ),
                File(
                    storage_id=storage.id,
                    owner_id=user.id,
                    original_name="active.txt",
                    size_bytes=1,
                    mime_type="text/plain",
                    s3_key="k_active",
                    deleted_at=None,
                ),
            ]
        )
        await s.commit()


async def test_cleanup_trash_removes_only_expired(session_factory):
    await _seed(session_factory)
    backend = InMemoryBackend()
    backend.objects.update({"k_old": b"1", "k_recent": b"1", "k_active": b"1"})

    removed = await _cleanup_trash(session_factory=session_factory, backend=backend)
    assert removed == 1
    assert "k_old" not in backend.objects
    assert "k_recent" in backend.objects
    assert "k_active" in backend.objects

    async with session_factory() as s:
        names = sorted(f.original_name for f in (await s.execute(select(File))).scalars().all())
    assert names == ["active.txt", "recent.txt"]


async def test_delete_keys():
    backend = InMemoryBackend()
    backend.objects.update({"a": b"1", "b": b"1"})
    n = await _delete_keys(["a"], backend=backend)
    assert n == 1
    assert "a" not in backend.objects and "b" in backend.objects


async def test_delete_keys_idempotent_missing():
    backend = InMemoryBackend()
    # удаление несуществующего ключа не падает
    n = await _delete_keys([str(uuid.uuid4())], backend=backend)
    assert n == 1
