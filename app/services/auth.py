"""Сервис аутентификации: регистрация, вход, обновление токенов."""

from __future__ import annotations

import uuid

import jwt
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthenticationError, ConflictError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models.storage import Storage, StorageType
from app.models.user import User, UserRole
from app.repositories.storage import StorageRepository
from app.repositories.user import UserRepository
from app.schemas.user import Token, UserCreate


class AuthService:
    """Бизнес-логика регистрации и аутентификации пользователей."""

    def __init__(
        self,
        session: AsyncSession,
        user_repo: UserRepository,
        storage_repo: StorageRepository,
    ) -> None:
        self.session = session
        self.user_repo = user_repo
        self.storage_repo = storage_repo

    async def register(self, data: UserCreate) -> User:
        """Регистрирует пользователя и создаёт его личное хранилище (атомарно)."""
        email = data.email.lower()
        if await self.user_repo.get_by_email(email):
            raise ConflictError("Пользователь с таким email уже существует")

        user = User(
            email=email,
            hashed_password=hash_password(data.password),
            full_name=data.full_name,
            role=UserRole.user,
        )
        await self.user_repo.add(user)

        # Бизнес-правило: ровно одно личное хранилище на пользователя.
        personal = Storage(
            name="Личное хранилище",
            owner_id=user.id,
            type=StorageType.personal,
            storage_limit_bytes=None,  # без общего лимита по умолчанию
            file_size_limit_bytes=None,  # ограничивается глобальным потолком при загрузке
            allowed_mime_types=None,  # разрешены любые типы
            allowed_extensions=None,
        )
        await self.storage_repo.add(personal)

        await self.session.commit()
        await self.session.refresh(user)
        return user

    async def authenticate(self, email: str, password: str) -> User:
        """Проверяет учётные данные и возвращает пользователя."""
        user = await self.user_repo.get_by_email(email.lower())
        if user is None or not verify_password(password, user.hashed_password):
            raise AuthenticationError("Неверный email или пароль")
        return user

    @staticmethod
    def issue_tokens(user: User) -> Token:
        """Формирует пару access/refresh токенов для пользователя."""
        return Token(
            access_token=create_access_token(user.id),
            refresh_token=create_refresh_token(user.id),
        )

    async def refresh_tokens(self, refresh_token: str) -> Token:
        """Выдаёт новую пару токенов по валидному refresh-токену."""
        try:
            payload = decode_token(refresh_token)
        except jwt.PyJWTError as exc:
            raise AuthenticationError("Недействительный refresh-токен") from exc

        if payload.get("type") != "refresh":
            raise AuthenticationError("Ожидался refresh-токен")

        try:
            user_id = uuid.UUID(payload["sub"])
        except (KeyError, ValueError) as exc:
            raise AuthenticationError("Некорректный refresh-токен") from exc

        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise AuthenticationError("Пользователь не найден")
        return self.issue_tokens(user)
