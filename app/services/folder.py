"""Сервис управления папками."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ValidationError
from app.models.access import Permission
from app.models.folder import Folder
from app.models.user import User
from app.repositories.folder import FolderRepository
from app.schemas.folder import FolderCreate
from app.services.permissions import PermissionService


class FolderService:
    """Создание и перечисление папок внутри хранилища."""

    def __init__(
        self,
        session: AsyncSession,
        folder_repo: FolderRepository,
        permissions: PermissionService,
    ) -> None:
        self.session = session
        self.folder_repo = folder_repo
        self.permissions = permissions

    async def create(self, user: User, storage_id: uuid.UUID, data: FolderCreate) -> Folder:
        """Создаёт папку (нужно право записи на хранилище и на родительскую папку)."""
        await self.permissions.require_storage(user, storage_id, Permission.write)

        if data.parent_folder_id is not None:
            parent = await self.permissions.require_folder(
                user, data.parent_folder_id, Permission.write
            )
            if parent.storage_id != storage_id:
                raise ValidationError("Родительская папка принадлежит другому хранилищу")

        folder = Folder(
            name=data.name,
            storage_id=storage_id,
            parent_folder_id=data.parent_folder_id,
            created_by=user.id,
        )
        await self.folder_repo.add(folder)
        await self.session.commit()
        await self.session.refresh(folder)
        return folder

    async def list_folders(
        self,
        user: User,
        storage_id: uuid.UUID,
        parent_folder_id: uuid.UUID | None = None,
    ) -> list[Folder]:
        """Список папок хранилища на уровне родителя (нужно право чтения)."""
        await self.permissions.require_storage(user, storage_id, Permission.read)
        return await self.folder_repo.list_in_storage(storage_id, parent_folder_id)
