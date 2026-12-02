"""Репозиторий папок."""

from __future__ import annotations

import uuid

from sqlalchemy import delete, select

from app.models.folder import Folder
from app.repositories.base import BaseRepository


class FolderRepository(BaseRepository):
    """Доступ к данным папок."""

    async def get_by_id(self, folder_id: uuid.UUID) -> Folder | None:
        """Возвращает папку по id или None."""
        return await self.session.get(Folder, folder_id)

    async def list_in_storage(
        self,
        storage_id: uuid.UUID,
        parent_folder_id: uuid.UUID | None = None,
    ) -> list[Folder]:
        """Список папок хранилища на уровне указанного родителя (None — корень)."""
        stmt = select(Folder).where(
            Folder.storage_id == storage_id,
            Folder.parent_folder_id == parent_folder_id,
        )
        result = await self.session.execute(stmt.order_by(Folder.name))
        return list(result.scalars().all())

    async def list_ids_in_storage(self, storage_id: uuid.UUID) -> list[uuid.UUID]:
        """Идентификаторы всех папок хранилища (любой вложенности)."""
        stmt = select(Folder.id).where(Folder.storage_id == storage_id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def delete_all_in_storage(self, storage_id: uuid.UUID) -> None:
        """Удаляет все папки хранилища одним запросом (без commit)."""
        await self.session.execute(delete(Folder).where(Folder.storage_id == storage_id))
