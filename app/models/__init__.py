"""Реестр моделей SQLAlchemy.

Все модели импортируются здесь, чтобы они регистрировались в ``Base.metadata``
(нужно Alembic для автогенерации) и чтобы строковые ссылки в relationship
разрешались при конфигурации мапперов.
"""

from app.core.database import Base
from app.models.access import AccessGrant, AuditLog, Permission, PublicLink, ResourceType
from app.models.file import File
from app.models.folder import Folder
from app.models.storage import Storage, StorageType
from app.models.user import User, UserRole

__all__ = [
    "Base",
    "User",
    "UserRole",
    "Storage",
    "StorageType",
    "Folder",
    "File",
    "AccessGrant",
    "AuditLog",
    "Permission",
    "PublicLink",
    "ResourceType",
]
