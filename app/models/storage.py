"""Модель хранилища (личного или общего)."""

from __future__ import annotations

import enum
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import JSON, BigInteger, Enum, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPKMixin

if TYPE_CHECKING:
    from app.models.file import File
    from app.models.folder import Folder
    from app.models.user import User


class StorageType(str, enum.Enum):
    """Тип хранилища: личное (создаётся при регистрации) или общее."""

    personal = "personal"
    shared = "shared"


class Storage(UUIDPKMixin, TimestampMixin, Base):
    """Хранилище файлов с лимитами и политиками допустимых типов."""

    __tablename__ = "storages"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    type: Mapped[StorageType] = mapped_column(
        Enum(StorageType, name="storage_type"),
        nullable=False,
    )
    # None трактуется как «без ограничения».
    storage_limit_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    file_size_limit_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # None / пустой список — разрешены любые MIME-типы / расширения.
    allowed_mime_types: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    allowed_extensions: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)

    owner: Mapped[User] = relationship(back_populates="storages")
    folders: Mapped[list[Folder]] = relationship(
        back_populates="storage",
        cascade="all, delete-orphan",
    )
    files: Mapped[list[File]] = relationship(
        back_populates="storage",
        cascade="all, delete-orphan",
    )
