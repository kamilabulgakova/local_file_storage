"""Модель файла с метаданными и мягким удалением."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPKMixin

if TYPE_CHECKING:
    from app.models.folder import Folder
    from app.models.storage import Storage


class File(UUIDPKMixin, TimestampMixin, Base):
    """Файл: метаданные в БД, содержимое — в объектном хранилище (MinIO)."""

    __tablename__ = "files"

    storage_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("storages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    folder_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("folders.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    original_name: Mapped[str] = mapped_column(String(512), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(255), nullable=False)
    s3_key: Mapped[str] = mapped_column(String(1024), unique=True, nullable=False)
    # NULL — файл активен; не-NULL — момент помещения в корзину (мягкое удаление).
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )

    storage: Mapped[Storage] = relationship(back_populates="files")
    folder: Mapped[Folder | None] = relationship(back_populates="files")

    @property
    def is_deleted(self) -> bool:
        """Находится ли файл в корзине."""
        return self.deleted_at is not None
