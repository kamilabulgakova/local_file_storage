"""Сервис публичных ссылок на файлы."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import NotFoundError
from app.filebackend.base import FileBackend
from app.models.access import Permission, PublicLink
from app.models.user import User
from app.repositories.audit import AuditRepository
from app.repositories.file import FileRepository
from app.repositories.public_link import PublicLinkRepository
from app.services.permissions import PermissionService


class PublicLinkService:
    """Создание публичных ссылок и выдача по ним содержимого файла.

    Публичная ссылка не отзывается — только истекает по сроку ``expires_at``.
    """

    def __init__(
        self,
        session: AsyncSession,
        link_repo: PublicLinkRepository,
        file_repo: FileRepository,
        permissions: PermissionService,
        backend: FileBackend,
        audit_repo: AuditRepository,
    ) -> None:
        self.session = session
        self.link_repo = link_repo
        self.file_repo = file_repo
        self.permissions = permissions
        self.backend = backend
        self.audit_repo = audit_repo

    async def create_link(
        self,
        user: User,
        file_id: uuid.UUID,
        expires_in_days: int | None = None,
        ip_address: str | None = None,
    ) -> PublicLink:
        """Создаёт публичную ссылку на файл (нужно право записи на файл)."""
        file = await self.file_repo.get_by_id(file_id)
        if file is None or file.is_deleted:
            raise NotFoundError("Файл не найден")
        await self.permissions.require_file_access(user, file, Permission.write)

        expires_at: datetime | None = None
        if expires_in_days is not None:
            expires_at = datetime.now(UTC) + timedelta(days=expires_in_days)

        link = PublicLink(
            file_id=file_id,
            token=uuid.uuid4(),
            expires_at=expires_at,
            created_by=user.id,
        )
        await self.link_repo.add(link)
        await self.audit_repo.record(
            user_id=user.id,
            action="public_link.create",
            resource_type="file",
            resource_id=file_id,
            details={"expires_at": expires_at.isoformat() if expires_at else None},
            ip_address=ip_address,
        )
        await self.session.commit()
        await self.session.refresh(link)
        return link

    async def resolve(self, token: uuid.UUID) -> str:
        """Возвращает presigned URL для скачивания по действующей публичной ссылке."""
        link = await self.link_repo.get_by_token(token)
        if link is None:
            raise NotFoundError("Ссылка не найдена")

        if link.expires_at is not None:
            expires_at = link.expires_at
            # SQLite хранит datetime без tz — трактуем naive как UTC.
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=UTC)
            if expires_at < datetime.now(UTC):
                raise NotFoundError("Срок действия ссылки истёк")

        file = await self.file_repo.get_by_id(link.file_id)
        if file is None or file.is_deleted:
            raise NotFoundError("Файл не найден")

        return await self.backend.generate_presigned_url(
            file.s3_key, settings.PRESIGNED_URL_EXPIRE_SECONDS
        )
