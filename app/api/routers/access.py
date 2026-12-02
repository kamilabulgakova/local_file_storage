"""Роуты управления доступом к хранилищу (выдача/отзыв/список прав)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Request, status

from app.api.deps import AccessServiceDep, CurrentUserDep, PermissionServiceDep
from app.api.require_permission import require_permission
from app.models.access import Permission
from app.schemas.access import AccessGrantCreate, AccessGrantRead

router = APIRouter(prefix="/storages", tags=["access"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post(
    "/{storage_id}/access",
    response_model=AccessGrantRead,
    status_code=status.HTTP_201_CREATED,
)
@require_permission("storage", Permission.full, param="storage_id")
async def grant_access(
    storage_id: uuid.UUID,
    data: AccessGrantCreate,
    request: Request,
    user: CurrentUserDep,
    permissions: PermissionServiceDep,
    service: AccessServiceDep,
) -> AccessGrantRead:
    """Выдаёт пользователю право на хранилище (только владелец/админ)."""
    grant = await service.grant_storage_access(
        user, storage_id, data.user_id, data.permission, _client_ip(request)
    )
    return AccessGrantRead.model_validate(grant)


@router.get("/{storage_id}/access", response_model=list[AccessGrantRead])
@require_permission("storage", Permission.full, param="storage_id")
async def list_access(
    storage_id: uuid.UUID,
    user: CurrentUserDep,
    permissions: PermissionServiceDep,
    service: AccessServiceDep,
) -> list[AccessGrantRead]:
    """Список выданных прав на хранилище."""
    grants = await service.list_storage_access(user, storage_id)
    return [AccessGrantRead.model_validate(g) for g in grants]


@router.delete(
    "/{storage_id}/access/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
@require_permission("storage", Permission.full, param="storage_id")
async def revoke_access(
    storage_id: uuid.UUID,
    user_id: uuid.UUID,
    request: Request,
    user: CurrentUserDep,
    permissions: PermissionServiceDep,
    service: AccessServiceDep,
) -> None:
    """Отзывает право пользователя на хранилище (только владелец/админ)."""
    await service.revoke_storage_access(user, storage_id, user_id, _client_ip(request))
