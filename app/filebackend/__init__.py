"""Файловый бэкенд: абстракция и провайдер singleton-экземпляра."""

from __future__ import annotations

from functools import lru_cache

from app.filebackend.base import FileBackend
from app.filebackend.minio import MinioBackend

__all__ = ["FileBackend", "MinioBackend", "get_file_backend"]


@lru_cache(maxsize=1)
def get_file_backend() -> FileBackend:
    """Возвращает singleton боевого бэкенда (MinIO). В тестах переопределяется."""
    return MinioBackend()
