"""Роуты хранилищ, папок и загрузки файлов."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, File, Form, Request, UploadFile, status

from app.api.deps import (
    CurrentUserDep,
    FileServiceDep,
    FolderServiceDep,
    PermissionServiceDep,
    StorageServiceDep,
)
from app.api.require_permission import require_permission
from app.models.access import Permission
from app.schemas.file import FileRead
from app.schemas.folder import FolderCreate, FolderRead
from app.schemas.storage import StorageCreate, StorageRead

router = APIRouter(prefix="/storages", tags=["storages"])


@router.post("", response_model=StorageRead, status_code=status.HTTP_201_CREATED)
async def create_storage(
    data: StorageCreate,
    user: CurrentUserDep,
    service: StorageServiceDep,
) -> StorageRead:
    """Создаёт общее хранилище."""
    storage = await service.create_shared(user, data)
    return StorageRead.model_validate(storage)


@router.get("", response_model=list[StorageRead])
async def list_storages(user: CurrentUserDep, service: StorageServiceDep) -> list[StorageRead]:
    """Список доступных пользователю хранилищ."""
    storages = await service.list_for_user(user)
    return [StorageRead.model_validate(s) for s in storages]


@router.get("/{storage_id}", response_model=StorageRead)
async def get_storage(
    storage_id: uuid.UUID,
    user: CurrentUserDep,
    service: StorageServiceDep,
) -> StorageRead:
    """Детали хранилища (нужно право чтения)."""
    storage = await service.get(user, storage_id)
    return StorageRead.model_validate(storage)


@router.delete("/{storage_id}", status_code=status.HTTP_204_NO_CONTENT)
@require_permission("storage", Permission.full, param="storage_id")
async def delete_storage(
    storage_id: uuid.UUID,
    request: Request,
    user: CurrentUserDep,
    permissions: PermissionServiceDep,
    service: StorageServiceDep,
) -> None:
    """Полностью удаляет хранилище со всем содержимым (только владелец/админ)."""
    ip_address = request.client.host if request.client else None
    await service.delete_storage(user, storage_id, ip_address)


@router.post(
    "/{storage_id}/folders",
    response_model=FolderRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_folder(
    storage_id: uuid.UUID,
    data: FolderCreate,
    user: CurrentUserDep,
    service: FolderServiceDep,
) -> FolderRead:
    """Создаёт папку в хранилище."""
    folder = await service.create(user, storage_id, data)
    return FolderRead.model_validate(folder)


@router.get("/{storage_id}/folders", response_model=list[FolderRead])
async def list_folders(
    storage_id: uuid.UUID,
    user: CurrentUserDep,
    service: FolderServiceDep,
    parent_folder_id: uuid.UUID | None = None,
) -> list[FolderRead]:
    """Список папок хранилища на уровне родителя (по умолчанию — корень)."""
    folders = await service.list_folders(user, storage_id, parent_folder_id)
    return [FolderRead.model_validate(f) for f in folders]


@router.get("/{storage_id}/files", response_model=list[FileRead])
async def list_files(
    storage_id: uuid.UUID,
    user: CurrentUserDep,
    service: FileServiceDep,
    include_deleted: bool = False,
) -> list[FileRead]:
    """Список файлов хранилища (по умолчанию без корзины)."""
    files = await service.list_files(user, storage_id, include_deleted)
    return [FileRead.model_validate(f) for f in files]


@router.post(
    "/{storage_id}/files",
    response_model=FileRead,
    status_code=status.HTTP_201_CREATED,
)
async def upload_file(
    storage_id: uuid.UUID,
    user: CurrentUserDep,
    service: FileServiceDep,
    upload: UploadFile = File(...),
    folder_id: uuid.UUID | None = Form(default=None),
) -> FileRead:
    """Загружает файл (multipart) в хранилище, опционально в папку."""
    file = await service.upload(user, storage_id, upload, folder_id)
    return FileRead.model_validate(file)
