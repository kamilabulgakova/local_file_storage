"""Репозиторий журнала аудита."""

from __future__ import annotations

import uuid

from app.models.access import AuditLog
from app.repositories.base import BaseRepository


class AuditRepository(BaseRepository):
    """Запись событий аудита."""

    async def record(
        self,
        *,
        user_id: uuid.UUID | None,
        action: str,
        resource_type: str | None = None,
        resource_id: uuid.UUID | None = None,
        details: dict | None = None,
        ip_address: str | None = None,
    ) -> AuditLog:
        """Добавляет запись аудита в текущую сессию (без commit)."""
        entry = AuditLog(
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
            ip_address=ip_address,
        )
        return await self.add(entry)
