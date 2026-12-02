"""Модели прав доступа и публичных ссылок."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPKMixin


class ResourceType(str, enum.Enum):
    """Тип ресурса, на который выдаётся право доступа."""

    storage = "storage"
    folder = "folder"


class Permission(str, enum.Enum):
    """Уровень доступа. Упорядочен по возрастанию прав: read < write < full."""

    read = "read"
    write = "write"
    full = "full"

    @property
    def level(self) -> int:
        """Числовой ранг права для сравнения «достаточно ли прав»."""
        return {"read": 1, "write": 2, "full": 3}[self.value]

    def satisfies(self, required: Permission) -> bool:
        """Покрывает ли данное право требуемый уровень."""
        return self.level >= required.level


class AccessGrant(UUIDPKMixin, TimestampMixin, Base):
    """Явно выданное пользователю право на хранилище или папку."""

    __tablename__ = "access_grants"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    resource_type: Mapped[ResourceType] = mapped_column(
        Enum(ResourceType, name="resource_type"),
        nullable=False,
    )
    resource_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    permission: Mapped[Permission] = mapped_column(
        Enum(Permission, name="permission"),
        nullable=False,
    )
    granted_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )


class PublicLink(UUIDPKMixin, TimestampMixin, Base):
    """Публичная ссылка на файл. Не отзывается — только истекает по сроку."""

    __tablename__ = "public_links"

    file_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        unique=True,
        index=True,
        default=uuid.uuid4,
        nullable=False,
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )


class AuditLog(UUIDPKMixin, TimestampMixin, Base):
    """Запись аудита действий пользователей над ресурсами."""

    __tablename__ = "audit_logs"

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    resource_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
