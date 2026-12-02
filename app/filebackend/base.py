"""Абстракция файлового бэкенда.

``FileBackend`` отделяет доменную логику от конкретного объектного хранилища.
Единственная реализация — ``MinioBackend``;
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator


class FileBackend(ABC):
    """Контракт объектного хранилища файлов."""

    @abstractmethod
    async def ensure_bucket(self) -> None:
        """Гарантирует существование бакета/контейнера."""

    @abstractmethod
    async def save_stream(
        self,
        key: str,
        chunks: AsyncIterator[bytes],
        content_type: str,
    ) -> int:
        """Сохраняет объект из потока чанков. Возвращает число записанных байт."""

    @abstractmethod
    async def generate_presigned_url(self, key: str, expires_in: int) -> str:
        """Возвращает временную ссылку на скачивание объекта."""

    @abstractmethod
    async def delete(self, key: str) -> None:
        """Удаляет один объект (идемпотентно)."""

    @abstractmethod
    async def delete_many(self, keys: list[str]) -> None:
        """Удаляет несколько объектов (идемпотентно)."""
