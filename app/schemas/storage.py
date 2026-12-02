"""Pydantic-схемы хранилищ."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.storage import StorageType


class StorageCreate(BaseModel):
    """Данa для создания общего хранилища."""

    name: str = Field(min_length=1, max_length=255)
    storage_limit_bytes: int | None = Field(default=None, ge=0)
    file_size_limit_bytes: int | None = Field(default=None, ge=0)
    allowed_mime_types: list[str] | None = None
    allowed_extensions: list[str] | None = None


class StorageRead(BaseModel):
    """Представление хранилища."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    owner_id: uuid.UUID
    type: StorageType
    storage_limit_bytes: int | None
    file_size_limit_bytes: int | None
    allowed_mime_types: list[str] | None
    allowed_extensions: list[str] | None
    created_at: datetime
