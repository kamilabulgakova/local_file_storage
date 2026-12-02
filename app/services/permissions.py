"""Сервис проверки прав доступа к хранилищам, папкам и файлам.

Правила (по убыванию приоритета):
1. Администратор имеет полный доступ ко всему.
2. Владелец хранилища имеет ``full`` на хранилище и все вложенные папки/файлы.
3. Явный грант на папку переопределяет грант на хранилище (сначала папка, затем
   подъём к хранилищу).
4. Иначе действует грант на хранилище, если он есть.
"""

from __future__ import annotations

import uuid

from app.core.exceptions import NotFoundError, PermissionDeniedError
from app.models.access import Permission, ResourceType
from app.models.file import File
from app.models.folder import Folder
from app.models.storage import Storage
from app.models.user import User
from app.repositories.folder import FolderRepository
from app.repositories.grant import GrantRepository
from app.repositories.storage import StorageRepository


class PermissionService:
    """Вычисление и проверка эффективных прав пользователя на ресурсы."""

    def __init__(
        self,
        storage_repo: StorageRepository,
        folder_repo: FolderRepository,
        grant_repo: GrantRepository,
    ) -> None:
        self.storage_repo = storage_repo
        self.folder_repo = folder_repo
        self.grant_repo = grant_repo

    async def resolve_storage_permission(self, user: User, storage: Storage) -> Permission | None:
        """Эффективное право пользователя на хранилище (или None, если доступа нет)."""
        if user.is_admin or storage.owner_id == user.id:
            return Permission.full
        grant = await self.grant_repo.get_for_resource(user.id, ResourceType.storage, storage.id)
        return grant.permission if grant else None

    async def resolve_folder_permission(self, user: User, folder: Folder) -> Permission | None:
        """Эффективное право на папку: грант папки переопределяет грант хранилища."""
        if user.is_admin:
            return Permission.full

        storage = await self.storage_repo.get_by_id(folder.storage_id)
        if storage is not None and storage.owner_id == user.id:
            return Permission.full

        # Сначала явный грант на саму папку.
        folder_grant = await self.grant_repo.get_for_resource(
            user.id, ResourceType.folder, folder.id
        )
        if folder_grant is not None:
            return folder_grant.permission

        # Затем подъём к хранилищу.
        if storage is None:
            return None
        return await self.resolve_storage_permission(user, storage)

    # Методы require_* бросают исключение, если права недостаточно.
    async def require_storage(
        self, user: User, storage_id: uuid.UUID, required: Permission
    ) -> Storage:
        """Гарантирует, что у пользователя есть ``required`` право на хранилище."""
        storage = await self.storage_repo.get_by_id(storage_id)
        if storage is None:
            raise NotFoundError("Хранилище не найдено")
        permission = await self.resolve_storage_permission(user, storage)
        self._ensure(permission, required)
        return storage

    async def require_folder(
        self, user: User, folder_id: uuid.UUID, required: Permission
    ) -> Folder:
        """Гарантирует, что у пользователя есть ``required`` право на папку."""
        folder = await self.folder_repo.get_by_id(folder_id)
        if folder is None:
            raise NotFoundError("Папка не найдена")
        permission = await self.resolve_folder_permission(user, folder)
        self._ensure(permission, required)
        return folder

    async def require_file_access(self, user: User, file: File, required: Permission) -> None:
        """Гарантирует право на файл через его папку (если есть) или хранилище."""
        if file.folder_id is not None:
            folder = await self.folder_repo.get_by_id(file.folder_id)
            if folder is not None:
                permission = await self.resolve_folder_permission(user, folder)
                self._ensure(permission, required)
                return
        await self.require_storage(user, file.storage_id, required)

    @staticmethod
    def _ensure(actual: Permission | None, required: Permission) -> None:
        if actual is None or not actual.satisfies(required):
            raise PermissionDeniedError("Недостаточно прав для выполнения операции")
