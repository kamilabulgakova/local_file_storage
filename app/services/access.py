"""Сервис управления правами доступа к хранилищам."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, PermissionDeniedError, ValidationError
from app.models.access import AccessGrant, Permission, ResourceType
from app.models.user import User
from app.repositories.audit import AuditRepository
from app.repositories.grant import GrantRepository
from app.repositories.storage import StorageRepository
from app.repositories.user import UserRepository


class AccessService:
    """Выдача и отзыв прав на хранилище.

    Управлять доступом может только владелец хранилища (или администратор):
    приглашённый пользователь не может передавать права дальше.
    """

    def __init__(
        self,
        session: AsyncSession,
        storage_repo: StorageRepository,
        grant_repo: GrantRepository,
        user_repo: UserRepository,
        audit_repo: AuditRepository,
    ) -> None:
        self.session = session
        self.storage_repo = storage_repo
        self.grant_repo = grant_repo
        self.user_repo = user_repo
        self.audit_repo = audit_repo

    async def _require_owner(self, actor: User, storage_id: uuid.UUID):
        storage = await self.storage_repo.get_by_id(storage_id)
        if storage is None:
            raise NotFoundError("Хранилище не найдено")
        if not (actor.is_admin or storage.owner_id == actor.id):
            raise PermissionDeniedError("Управлять доступом может только владелец хранилища")
        return storage

    async def grant_storage_access(
        self,
        actor: User,
        storage_id: uuid.UUID,
        target_user_id: uuid.UUID,
        permission: Permission,
        ip_address: str | None = None,
    ) -> AccessGrant:
        """Выдаёт (или обновляет) право пользователю на хранилище."""
        storage = await self._require_owner(actor, storage_id)

        if target_user_id == storage.owner_id:
            raise ValidationError("Владелец уже имеет полный доступ к хранилищу")

        target = await self.user_repo.get_by_id(target_user_id)
        if target is None:
            raise NotFoundError("Пользователь не найден")

        grant = await self.grant_repo.get_for_resource(
            target_user_id, ResourceType.storage, storage_id
        )
        if grant is None:
            grant = AccessGrant(
                user_id=target_user_id,
                resource_type=ResourceType.storage,
                resource_id=storage_id,
                permission=permission,
                granted_by=actor.id,
            )
            await self.grant_repo.add(grant)
        else:
            grant.permission = permission
            grant.granted_by = actor.id

        await self.audit_repo.record(
            user_id=actor.id,
            action="access.grant",
            resource_type="storage",
            resource_id=storage_id,
            details={"target_user_id": str(target_user_id), "permission": permission.value},
            ip_address=ip_address,
        )
        await self.session.commit()
        await self.session.refresh(grant)
        return grant

    async def revoke_storage_access(
        self,
        actor: User,
        storage_id: uuid.UUID,
        target_user_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> None:
        """Отзывает право пользователя на хранилище."""
        await self._require_owner(actor, storage_id)

        grant = await self.grant_repo.get_for_resource(
            target_user_id, ResourceType.storage, storage_id
        )
        if grant is None:
            raise NotFoundError("Право доступа не найдено")

        await self.session.delete(grant)
        await self.audit_repo.record(
            user_id=actor.id,
            action="access.revoke",
            resource_type="storage",
            resource_id=storage_id,
            details={"target_user_id": str(target_user_id)},
            ip_address=ip_address,
        )
        await self.session.commit()

    async def list_storage_access(self, actor: User, storage_id: uuid.UUID) -> list[AccessGrant]:
        """Список выданных прав на хранилище (только для владельца/админа)."""
        await self._require_owner(actor, storage_id)
        return await self.grant_repo.list_for_resource(ResourceType.storage, storage_id)
