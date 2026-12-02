"""Роуты файлов: скачивание, мягкое удаление, восстановление."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Request, status
from fastapi.responses import RedirectResponse

from app.api.deps import CurrentUserDep, FileServiceDep, PublicLinkServiceDep
from app.schemas.access import PublicLinkCreate, PublicLinkRead
from app.schemas.file import FileRead

router = APIRouter(prefix="/files", tags=["files"])


@router.get("/{file_id}", status_code=status.HTTP_307_TEMPORARY_REDIRECT)
async def download_file(
    file_id: uuid.UUID,
    user: CurrentUserDep,
    service: FileServiceDep,
) -> RedirectResponse:
    """Редирект на presigned URL MinIO (без проксирования через приложение)."""
    url = await service.get_download_url(user, file_id)
    return RedirectResponse(url=url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)


@router.delete("/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_file(
    file_id: uuid.UUID,
    user: CurrentUserDep,
    service: FileServiceDep,
) -> None:
    """Мягкое удаление файла (перемещение в корзину)."""
    await service.soft_delete(user, file_id)


@router.post("/{file_id}/restore", response_model=FileRead)
async def restore_file(
    file_id: uuid.UUID,
    user: CurrentUserDep,
    service: FileServiceDep,
) -> FileRead:
    """Восстановление файла из корзины."""
    file = await service.restore(user, file_id)
    return FileRead.model_validate(file)


@router.post(
    "/{file_id}/link",
    response_model=PublicLinkRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_public_link(
    file_id: uuid.UUID,
    data: PublicLinkCreate,
    request: Request,
    user: CurrentUserDep,
    service: PublicLinkServiceDep,
) -> PublicLinkRead:
    """Создаёт публичную ссылку на файл."""
    ip = request.client.host if request.client else None
    link = await service.create_link(user, file_id, data.expires_in_days, ip)
    return PublicLinkRead.model_validate(link)
