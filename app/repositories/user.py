"""Репозиторий пользователей."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.models.user import User
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository):
    """Доступ к данным пользователей."""

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        """Возвращает пользователя по id или None."""
        return await self.session.get(User, user_id)

    async def get_by_email(self, email: str) -> User | None:
        """Возвращает пользователя по email (без учёта регистра) или None."""
        stmt = select(User).where(User.email == email.lower())
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
