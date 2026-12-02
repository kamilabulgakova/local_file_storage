"""Модель папки внутри хранилища (древовидная структура)."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPKMixin

if TYPE_CHECKING:
    from app.models.file import File
    from app.models.storage import Storage


class Folder(UUIDPKMixin, TimestampMixin, Base):
    """Папка хранилища; может быть вложена в другую папку того же хранилища."""

    __tablename__ = "folders"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("storages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    parent_folder_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("folders.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    storage: Mapped[Storage] = relationship(back_populates="folders")
    parent: Mapped[Folder | None] = relationship(
        back_populates="children",
        remote_side="Folder.id",
    )
    children: Mapped[list[Folder]] = relationship(
        back_populates="parent",
        cascade="all, delete-orphan",
    )
    files: Mapped[list[File]] = relationship(back_populates="folder")
