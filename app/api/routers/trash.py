"""Роут окончательной очистки корзины."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import CurrentUserDep, FileServiceDep

router = APIRouter(prefix="/trash", tags=["trash"])


@router.delete("")
async def empty_trash(user: CurrentUserDep, service: FileServiceDep) -> dict[str, int]:
    """Окончательно удаляет файлы пользователя из корзины (фоновая очистка MinIO)."""
    purged = await service.purge_trash(user)
    return {"purged": purged}
