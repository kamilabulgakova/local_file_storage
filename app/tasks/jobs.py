"""Celery-задачи фоновой обработки файлов.

Задачи синхронны (требование Celery), поэтому асинхронная работа с БД и MinIO
выполняется через ``asyncio.run`` над вспомогательными корутинами. Корутины
принимают фабрику сессий и бэкенд параметрами — это упрощает тестирование.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.logging import get_logger
from app.filebackend import get_file_backend
from app.filebackend.base import FileBackend
from app.repositories.file import FileRepository
from app.tasks.celery_app import celery_app

logger = get_logger(__name__)

SessionFactory = Callable[[], AsyncSession]


# Асинхронные реализации вынесены отдельно — их удобно тестировать без Celery.
async def _delete_keys(keys: list[str], backend: FileBackend | None = None) -> int:
    backend = backend or get_file_backend()
    await backend.delete_many(keys)
    return len(keys)


async def _cleanup_trash(
    session_factory: SessionFactory = AsyncSessionLocal,
    backend: FileBackend | None = None,
) -> int:
    backend = backend or get_file_backend()
    cutoff = datetime.now(UTC) - timedelta(days=settings.TRASH_RETENTION_DAYS)

    async with session_factory() as session:
        repo = FileRepository(session)
        files = await repo.list_expired_trash(cutoff)
        keys = [f.s3_key for f in files]
        for file in files:
            await session.delete(file)
        await session.commit()

    if keys:
        await backend.delete_many(keys)
    return len(keys)


@celery_app.task(name="app.tasks.jobs.delete_files_from_minio")
def delete_files_from_minio(s3_keys: list[str]) -> int:
    """Окончательно удаляет список S3-ключей из MinIO."""
    if not s3_keys:
        return 0
    count = asyncio.run(_delete_keys(s3_keys))
    logger.info("delete_files_from_minio.done", count=count)
    return count


@celery_app.task(name="app.tasks.jobs.cleanup_trash")
def cleanup_trash() -> int:
    """Удаляет файлы, пробывшие в корзине дольше срока хранения (Celery Beat)."""
    count = asyncio.run(_cleanup_trash())
    logger.info("cleanup_trash.done", removed=count)
    return count
