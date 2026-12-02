"""Декоратор проверки прав для роутов (паттерн «Декоратор»).

Оборачивает обработчик и перед его вызовом проверяет, что у текущего пользователя
есть необходимый уровень доступа к ресурсу, идентификатор которого берётся из
path-параметра. Благодаря ``functools.wraps`` сигнатура сохраняется, и FastAPI
по-прежнему внедряет зависимости ``user`` и ``permissions``.

Requre: params
``user`` (текущий пользователь), ``permissions`` (PermissionService) и path-параметр
с именем ``param``.
"""

from __future__ import annotations

import functools
import uuid
from collections.abc import Awaitable, Callable
from typing import Literal

from app.core.exceptions import AuthenticationError
from app.models.access import Permission
from app.models.user import User
from app.services.permissions import PermissionService

ResourceKind = Literal["storage", "folder"]


def require_permission(
    resource: ResourceKind,
    permission: Permission,
    *,
    param: str = "storage_id",
) -> Callable[[Callable[..., Awaitable]], Callable[..., Awaitable]]:
    """Возвращает декоратор, проверяющий ``permission`` на ресурсе ``resource``."""

    def decorator(func: Callable[..., Awaitable]) -> Callable[..., Awaitable]:
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            user: User | None = kwargs.get("user")
            permissions: PermissionService | None = kwargs.get("permissions")
            resource_id: uuid.UUID | None = kwargs.get(param)

            if user is None or permissions is None:
                # Защита от неправильного применения декоратора.
                raise AuthenticationError("Требуется аутентификация")

            if resource == "storage":
                await permissions.require_storage(user, resource_id, permission)
            else:
                await permissions.require_folder(user, resource_id, permission)

            return await func(*args, **kwargs)

        return wrapper

    return decorator
