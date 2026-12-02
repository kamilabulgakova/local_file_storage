"""Репозиторий хранилищ."""

from __future__ import annotations

import uuid

from sqlalchemy import delete, select

from app.models.storage import Storage
from app.repositories.base import BaseRepository


class StorageRepository(BaseRepository):
    """Доступ к данным хранилищ."""

    async def get_by_id(self, storage_id: uuid.UUID) -> Storage | None:
        """Возвращает хранилище по id или None."""
        return await self.session.get(Storage, storage_id)

    async def list_owned_by(self, owner_id: uuid.UUID) -> list[Storage]:
        """Список хранилищ, которыми владеет пользователь."""
        stmt = select(Storage).where(Storage.owner_id == owner_id).order_by(Storage.created_at)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_all(self) -> list[Storage]:
        """Все хранилища (для администратора)."""
        result = await self.session.execute(select(Storage).order_by(Storage.created_at))
        return list(result.scalars().all())

    async def get_many(self, ids: list[uuid.UUID]) -> list[Storage]:
        """Хранилища по списку id."""
        if not ids:
            return []
        result = await self.session.execute(select(Storage).where(Storage.id.in_(ids)))
        return list(result.scalars().all())

    async def delete_by_id(self, storage_id: uuid.UUID) -> None:
        """Удаляет строку хранилища по id (без commit, без ORM-каскада)."""
        await self.session.execute(delete(Storage).where(Storage.id == storage_id))
