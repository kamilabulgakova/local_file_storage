"""Модель пользователя."""

from __future__ import annotations

import enum
from typing import TYPE_CHECKING

from sqlalchemy import Enum, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPKMixin

if TYPE_CHECKING:
    from app.models.storage import Storage


class UserRole(str, enum.Enum):
    """Роль пользователя в системе."""

    admin = "admin"
    user = "user"


class User(UUIDPKMixin, TimestampMixin, Base):
    """Учётная запись пользователя."""

    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role"),
        default=UserRole.user,
        nullable=False,
    )

    storages: Mapped[list[Storage]] = relationship(
        back_populates="owner",
        cascade="all, delete-orphan",
    )

    @property
    def is_admin(self) -> bool:
        """Является ли пользователь администратором."""
        return self.role == UserRole.admin
