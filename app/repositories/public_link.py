"""Репозиторий публичных ссылок."""

from __future__ import annotations

import uuid

from sqlalchemy import delete, select

from app.models.access import PublicLink
from app.models.file import File
from app.repositories.base import BaseRepository


class PublicLinkRepository(BaseRepository):
    """Доступ к данным публичных ссылок."""

    async def get_by_token(self, token: uuid.UUID) -> PublicLink | None:
        """Возвращает ссылку по токену или None."""
        stmt = select(PublicLink).where(PublicLink.token == token)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def delete_for_storage(self, storage_id: uuid.UUID) -> None:
        """Удаляет публичные ссылки на все файлы хранилища (без commit)."""
        files_in_storage = select(File.id).where(File.storage_id == storage_id)
        await self.session.execute(
            delete(PublicLink).where(PublicLink.file_id.in_(files_in_storage))
        )
