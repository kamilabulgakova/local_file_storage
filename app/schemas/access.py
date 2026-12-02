"""Pydantic-схемы прав доступа и публичных ссылок."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.access import Permission, ResourceType


class AccessGrantCreate(BaseModel):
    """Запрос на выдачу права пользователю."""

    user_id: uuid.UUID
    permission: Permission


class AccessGrantRead(BaseModel):
    """Представление выданного права."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    resource_type: ResourceType
    resource_id: uuid.UUID
    permission: Permission
    granted_by: uuid.UUID
    created_at: datetime


class PublicLinkCreate(BaseModel):
    """Запрос на создание публичной ссылки."""

    expires_in_days: int | None = Field(default=None, ge=1, le=3650)


class PublicLinkRead(BaseModel):
    """Представление публичной ссылки."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    file_id: uuid.UUID
    token: uuid.UUID
    expires_at: datetime | None
    created_at: datetime
