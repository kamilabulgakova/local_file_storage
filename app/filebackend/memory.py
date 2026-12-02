"""In-memory реализация ``FileBackend`` для тестов и локальной отладки."""

from __future__ import annotations

from collections.abc import AsyncIterator

from app.filebackend.base import FileBackend


class InMemoryBackend(FileBackend):
    """Хранит объекты в словаре. Presigned-URL — фиктивный локальный адрес."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.content_types: dict[str, str] = {}

    async def ensure_bucket(self) -> None:
        """No-op: бакет не нужен."""

    async def save_stream(
        self,
        key: str,
        chunks: AsyncIterator[bytes],
        content_type: str,
    ) -> int:
        """Считывает поток в память и сохраняет как объект."""
        buffer = bytearray()
        async for chunk in chunks:
            buffer.extend(chunk)
        self.objects[key] = bytes(buffer)
        self.content_types[key] = content_type
        return len(buffer)

    async def generate_presigned_url(self, key: str, expires_in: int) -> str:
        """Возвращает фиктивный memory://-URL."""
        return f"memory://{key}?expires_in={expires_in}"

    async def delete(self, key: str) -> None:
        """Удаляет объект из словаря."""
        self.objects.pop(key, None)
        self.content_types.pop(key, None)

    async def delete_many(self, keys: list[str]) -> None:
        """Удаляет несколько объектов."""
        for key in keys:
            await self.delete(key)
