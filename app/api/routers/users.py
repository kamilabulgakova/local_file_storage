"""Роуты профиля текущего пользователя."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import CurrentUserDep, UserServiceDep
from app.schemas.user import UserRead, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserRead)
async def read_me(user: CurrentUserDep) -> UserRead:
    """Возвращает профиль текущего пользователя."""
    return UserRead.model_validate(user)


@router.patch("/me", response_model=UserRead)
async def update_me(
    data: UserUpdate,
    user: CurrentUserDep,
    service: UserServiceDep,
) -> UserRead:
    """Обновляет имя и/или пароль текущего пользователя."""
    updated = await service.update_profile(user, data)
    return UserRead.model_validate(updated)
