"""Сервис управления хранилищами."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, ValidationError
from app.core.logging import get_logger
from app.models.access import Permission, ResourceType
from app.models.storage import Storage, StorageType
from app.models.user import User
from app.repositories.audit import AuditRepository
from app.repositories.file import FileRepository
from app.repositories.folder import FolderRepository
from app.repositories.grant import GrantRepository
from app.repositories.public_link import PublicLinkRepository
from app.repositories.storage import StorageRepository
from app.schemas.storage import StorageCreate
from app.services.permissions import PermissionService

logger = get_logger(__name__)


class StorageService:
    """Создание, просмотр, перечисление и полное удаление хранилищ с учётом прав."""

    def __init__(
        self,
        session: AsyncSession,
        storage_repo: StorageRepository,
        grant_repo: GrantRepository,
        permissions: PermissionService,
        file_repo: FileRepository,
        folder_repo: FolderRepository,
        public_link_repo: PublicLinkRepository,
        audit_repo: AuditRepository,
    ) -> None:
        self.session = session
        self.storage_repo = storage_repo
        self.grant_repo = grant_repo
        self.permissions = permissions
        self.file_repo = file_repo
        self.folder_repo = folder_repo
        self.public_link_repo = public_link_repo
        self.audit_repo = audit_repo

    async def create_shared(self, owner: User, data: StorageCreate) -> Storage:
        """Создаёт общее хранилище, владельцем которого становится пользователь."""
        storage = Storage(
            name=data.name,
            owner_id=owner.id,
            type=StorageType.shared,
            storage_limit_bytes=data.storage_limit_bytes,
            file_size_limit_bytes=data.file_size_limit_bytes,
            allowed_mime_types=data.allowed_mime_types,
            allowed_extensions=data.allowed_extensions,
        )
        await self.storage_repo.add(storage)
        await self.session.commit()
        await self.session.refresh(storage)
        return storage

    async def get(self, user: User, storage_id: uuid.UUID) -> Storage:
        """Возвращает хранилище, если у пользователя есть право чтения."""
        return await self.permissions.require_storage(user, storage_id, Permission.read)

    async def list_for_user(self, user: User) -> list[Storage]:
        """Список доступных пользователю хранилищ (свои + выданные грантами)."""
        if user.is_admin:
            return await self.storage_repo.list_all()

        owned = await self.storage_repo.list_owned_by(user.id)
        owned_ids = {s.id for s in owned}

        grants = await self.grant_repo.list_for_user(user.id, ResourceType.storage)
        granted_ids = {g.resource_id for g in grants} - owned_ids
        granted = await self.storage_repo.get_many(list(granted_ids))

        return owned + granted

    async def get_or_404(self, storage_id: uuid.UUID) -> Storage:
        """Возвращает хранилище или бросает NotFound (без проверки прав)."""
        storage = await self.storage_repo.get_by_id(storage_id)
        if storage is None:
            raise NotFoundError("Хранилище не найдено")
        return storage

    async def delete_storage(
        self, user: User, storage_id: uuid.UUID, ip_address: str | None = None
    ) -> None:
        """Полностью и безвозвратно удаляет хранилище со всем содержимым.

        Требуется право ``full`` (владелец или администратор). Личное хранилище
        удалить нельзя — оно привязано к учётной записи. Удаляются: публичные
        ссылки, файлы (метаданные + объекты в MinIO, включая корзину), гранты на
        хранилище и его папки, сами папки и строка хранилища. Метаданные
        удаляются в одной транзакции; объекты MinIO — фоновой Celery-задачей.
        """
        storage = await self.permissions.require_storage(user, storage_id, Permission.full)
        if storage.type == StorageType.personal:
            raise ValidationError("Личное хранилище удалить нельзя")

        # Собираем ключи объектов (вместе с корзиной) до удаления метаданных.
        s3_keys = await self.file_repo.list_s3_keys_in_storage(storage_id)
        folder_ids = await self.folder_repo.list_ids_in_storage(storage_id)

        # Удаляем «снизу вверх» по зависимостям — корректно и без опоры на
        # каскады БД (в SQLite-тестах внешние ключи не форсируются).
        await self.public_link_repo.delete_for_storage(storage_id)
        await self.file_repo.delete_all_in_storage(storage_id)
        await self.grant_repo.delete_for_resources(ResourceType.storage, [storage_id])
        await self.grant_repo.delete_for_resources(ResourceType.folder, folder_ids)
        await self.folder_repo.delete_all_in_storage(storage_id)
        await self.storage_repo.delete_by_id(storage_id)

        await self.audit_repo.record(
            user_id=user.id,
            action="storage.delete",
            resource_type="storage",
            resource_id=storage_id,
            details={"name": storage.name, "files": len(s3_keys)},
            ip_address=ip_address,
        )
        await self.session.commit()

        if s3_keys:
            self._enqueue_delete(s3_keys)
        logger.info("storage.deleted", storage_id=str(storage_id), files=len(s3_keys))

    @staticmethod
    def _enqueue_delete(keys: list[str]) -> None:
        """Ставит фоновую задачу удаления объектов из MinIO."""
        from app.tasks.jobs import delete_files_from_minio

        delete_files_from_minio.delay(keys)
