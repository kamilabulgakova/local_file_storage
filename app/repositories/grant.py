"""Репозиторий прав доступа (access_grants)."""

from __future__ import annotations

import uuid

from sqlalchemy import delete, select

from app.models.access import AccessGrant, ResourceType
from app.repositories.base import BaseRepository


class GrantRepository(BaseRepository):
    """Доступ к данным выданных прав."""

    async def get_for_resource(
        self,
        user_id: uuid.UUID,
        resource_type: ResourceType,
        resource_id: uuid.UUID,
    ) -> AccessGrant | None:
        """Право пользователя на конкретный ресурс (или None)."""
        stmt = select(AccessGrant).where(
            AccessGrant.user_id == user_id,
            AccessGrant.resource_type == resource_type,
            AccessGrant.resource_id == resource_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_for_resource(
        self,
        resource_type: ResourceType,
        resource_id: uuid.UUID,
    ) -> list[AccessGrant]:
        """Все права, выданные на конкретный ресурс."""
        stmt = select(AccessGrant).where(
            AccessGrant.resource_type == resource_type,
            AccessGrant.resource_id == resource_id,
        )
        result = await self.session.execute(stmt.order_by(AccessGrant.created_at))
        return list(result.scalars().all())

    async def delete_for_resources(
        self,
        resource_type: ResourceType,
        resource_ids: list[uuid.UUID],
    ) -> None:
        """Удаляет все права на указанные ресурсы (без commit). Пустой список — no-op."""
        if not resource_ids:
            return
        await self.session.execute(
            delete(AccessGrant).where(
                AccessGrant.resource_type == resource_type,
                AccessGrant.resource_id.in_(resource_ids),
            )
        )

    async def list_for_user(
        self,
        user_id: uuid.UUID,
        resource_type: ResourceType | None = None,
    ) -> list[AccessGrant]:
        """Все права пользователя (опционально только для одного типа ресурса)."""
        stmt = select(AccessGrant).where(AccessGrant.user_id == user_id)
        if resource_type is not None:
            stmt = stmt.where(AccessGrant.resource_type == resource_type)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
