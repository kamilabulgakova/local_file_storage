"""Pydantic-схемы файлов."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class FileRead(BaseModel):
    """Метаданные файла."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    storage_id: uuid.UUID
    folder_id: uuid.UUID | None
    owner_id: uuid.UUID
    original_name: str
    size_bytes: int
    mime_type: str
    created_at: datetime
    deleted_at: datetime | None
