"""Pydantic-схемы папок."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class FolderCreate(BaseModel):
    """Данные для создания папки."""

    name: str = Field(min_length=1, max_length=255)
    parent_folder_id: uuid.UUID | None = None


class FolderRead(BaseModel):
    """Представление папки."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    storage_id: uuid.UUID
    parent_folder_id: uuid.UUID | None
    created_by: uuid.UUID
    created_at: datetime
