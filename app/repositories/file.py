"""Репозиторий файлов (с учётом мягкого удаления)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import delete, func, select

from app.models.file import File
from app.repositories.base import BaseRepository


class FileRepository(BaseRepository):
    """Доступ к данным файлов и их метаданным."""

    async def get_by_id(self, file_id: uuid.UUID) -> File | None:
        """Возвращает файл по id (включая находящиеся в корзине) или None."""
        return await self.session.get(File, file_id)

    async def list_in_storage(
        self,
        storage_id: uuid.UUID,
        folder_id: uuid.UUID | None = None,
        include_deleted: bool = False,
    ) -> list[File]:
        """Список файлов хранилища (по умолчанию — только активные)."""
        stmt = select(File).where(
            File.storage_id == storage_id,
            File.folder_id == folder_id,
        )
        if not include_deleted:
            stmt = stmt.where(File.deleted_at.is_(None))
        result = await self.session.execute(stmt.order_by(File.original_name))
        return list(result.scalars().all())

    async def list_all_in_storage(
        self, storage_id: uuid.UUID, include_deleted: bool = False
    ) -> list[File]:
        """Все файлы хранилища (любая папка); по умолчанию только активные."""
        stmt = select(File).where(File.storage_id == storage_id)
        if not include_deleted:
            stmt = stmt.where(File.deleted_at.is_(None))
        result = await self.session.execute(stmt.order_by(File.created_at.desc()))
        return list(result.scalars().all())

    async def total_active_size(self, storage_id: uuid.UUID) -> int:
        """Суммарный размер активных (не удалённых) файлов хранилища в байтах."""
        stmt = select(func.coalesce(func.sum(File.size_bytes), 0)).where(
            File.storage_id == storage_id,
            File.deleted_at.is_(None),
        )
        result = await self.session.execute(stmt)
        return int(result.scalar_one())

    async def list_trashed(self, storage_id: uuid.UUID) -> list[File]:
        """Список файлов хранилища в корзине."""
        stmt = select(File).where(
            File.storage_id == storage_id,
            File.deleted_at.is_not(None),
        )
        result = await self.session.execute(stmt.order_by(File.deleted_at))
        return list(result.scalars().all())

    async def list_trashed_owned_by(self, owner_id: uuid.UUID) -> list[File]:
        """Файлы в корзине, принадлежащие пользователю."""
        stmt = select(File).where(
            File.owner_id == owner_id,
            File.deleted_at.is_not(None),
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_s3_keys_in_storage(self, storage_id: uuid.UUID) -> list[str]:
        """Все S3-ключи файлов хранилища, включая корзину (для удаления из MinIO)."""
        stmt = select(File.s3_key).where(File.storage_id == storage_id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def delete_all_in_storage(self, storage_id: uuid.UUID) -> None:
        """Удаляет метаданные всех файлов хранилища одним запросом (без commit)."""
        await self.session.execute(delete(File).where(File.storage_id == storage_id))

    async def list_expired_trash(self, older_than: datetime) -> list[File]:
        """Файлы в корзине, удалённые раньше указанного момента (для очистки)."""
        stmt = select(File).where(
            File.deleted_at.is_not(None),
            File.deleted_at < older_than,
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
