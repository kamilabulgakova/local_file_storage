"""Базовый репозиторий: общая работа с асинхронной сессией SQLAlchemy."""

from __future__ import annotations

from typing import TypeVar

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import Base

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository:
    """Хранит сессию. Репозитории добавляют сущности и делают ``flush`` без commit.

    Управление транзакцией (commit/rollback) — ответственность сервисного слоя,
    чтобы несколько операций укладывались в одну транзакцию.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, instance: ModelT) -> ModelT:
        """Добавляет сущность в сессию и выполняет flush (получаем PK/дефолты)."""
        self.session.add(instance)
        await self.session.flush()
        return instance

    async def delete(self, instance: ModelT) -> None:
        """Помечает сущность на удаление и выполняет flush."""
        await self.session.delete(instance)
        await self.session.flush()
