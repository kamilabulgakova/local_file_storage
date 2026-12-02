"""Сервис управления профилем пользователя."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.user import User
from app.repositories.user import UserRepository
from app.schemas.user import UserUpdate


class UserService:
    """Операции над собственным профилем пользователя."""

    def __init__(self, session: AsyncSession, user_repo: UserRepository) -> None:
        self.session = session
        self.user_repo = user_repo

    async def update_profile(self, user: User, data: UserUpdate) -> User:
        """Обновляет имя и/или пароль текущего пользователя."""
        if data.full_name is not None:
            user.full_name = data.full_name
        if data.password is not None:
            user.hashed_password = hash_password(data.password)

        await self.session.commit()
        await self.session.refresh(user)
        return user
