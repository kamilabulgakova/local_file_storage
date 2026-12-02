"""Зависимости FastAPI: репозитории, сервисы и текущий пользователь."""

from __future__ import annotations

import uuid
from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.core.security import decode_token
from app.filebackend import get_file_backend as _backend_singleton
from app.filebackend.base import FileBackend
from app.models.user import User
from app.repositories.audit import AuditRepository
from app.repositories.file import FileRepository
from app.repositories.folder import FolderRepository
from app.repositories.grant import GrantRepository
from app.repositories.public_link import PublicLinkRepository
from app.repositories.storage import StorageRepository
from app.repositories.user import UserRepository
from app.services.access import AccessService
from app.services.auth import AuthService
from app.services.file import FileService
from app.services.folder import FolderService
from app.services.permissions import PermissionService
from app.services.public_link import PublicLinkService
from app.services.storage import StorageService
from app.services.user import UserService

# auto_error=False — сами бросаем доменное AuthenticationError для единообразного ответа.
_bearer = HTTPBearer(auto_error=False)

SessionDep = Annotated[AsyncSession, Depends(get_db)]


def get_user_repository(session: SessionDep) -> UserRepository:
    return UserRepository(session)


def get_storage_repository(session: SessionDep) -> StorageRepository:
    return StorageRepository(session)


def get_folder_repository(session: SessionDep) -> FolderRepository:
    return FolderRepository(session)


def get_file_repository(session: SessionDep) -> FileRepository:
    return FileRepository(session)


def get_grant_repository(session: SessionDep) -> GrantRepository:
    return GrantRepository(session)


def get_public_link_repository(session: SessionDep) -> PublicLinkRepository:
    return PublicLinkRepository(session)


def get_audit_repository(session: SessionDep) -> AuditRepository:
    return AuditRepository(session)


UserRepoDep = Annotated[UserRepository, Depends(get_user_repository)]
StorageRepoDep = Annotated[StorageRepository, Depends(get_storage_repository)]
FolderRepoDep = Annotated[FolderRepository, Depends(get_folder_repository)]
FileRepoDep = Annotated[FileRepository, Depends(get_file_repository)]
GrantRepoDep = Annotated[GrantRepository, Depends(get_grant_repository)]
PublicLinkRepoDep = Annotated[PublicLinkRepository, Depends(get_public_link_repository)]
AuditRepoDep = Annotated[AuditRepository, Depends(get_audit_repository)]


def get_file_backend() -> FileBackend:
    """Файловый бэкенд (MinIO). В тестах переопределяется на InMemoryBackend."""
    return _backend_singleton()


FileBackendDep = Annotated[FileBackend, Depends(get_file_backend)]


def get_auth_service(
    session: SessionDep,
    user_repo: UserRepoDep,
    storage_repo: StorageRepoDep,
) -> AuthService:
    return AuthService(session, user_repo, storage_repo)


def get_user_service(session: SessionDep, user_repo: UserRepoDep) -> UserService:
    return UserService(session, user_repo)


def get_permission_service(
    storage_repo: StorageRepoDep,
    folder_repo: FolderRepoDep,
    grant_repo: GrantRepoDep,
) -> PermissionService:
    return PermissionService(storage_repo, folder_repo, grant_repo)


PermissionServiceDep = Annotated[PermissionService, Depends(get_permission_service)]


def get_storage_service(
    session: SessionDep,
    storage_repo: StorageRepoDep,
    grant_repo: GrantRepoDep,
    permissions: PermissionServiceDep,
    file_repo: FileRepoDep,
    folder_repo: FolderRepoDep,
    public_link_repo: PublicLinkRepoDep,
    audit_repo: AuditRepoDep,
) -> StorageService:
    return StorageService(
        session,
        storage_repo,
        grant_repo,
        permissions,
        file_repo,
        folder_repo,
        public_link_repo,
        audit_repo,
    )


def get_folder_service(
    session: SessionDep,
    folder_repo: FolderRepoDep,
    permissions: PermissionServiceDep,
) -> FolderService:
    return FolderService(session, folder_repo, permissions)


def get_file_service(
    session: SessionDep,
    file_repo: FileRepoDep,
    permissions: PermissionServiceDep,
    backend: FileBackendDep,
) -> FileService:
    return FileService(session, file_repo, permissions, backend)


def get_access_service(
    session: SessionDep,
    storage_repo: StorageRepoDep,
    grant_repo: GrantRepoDep,
    user_repo: UserRepoDep,
    audit_repo: AuditRepoDep,
) -> AccessService:
    return AccessService(session, storage_repo, grant_repo, user_repo, audit_repo)


def get_public_link_service(
    session: SessionDep,
    link_repo: PublicLinkRepoDep,
    file_repo: FileRepoDep,
    permissions: PermissionServiceDep,
    backend: FileBackendDep,
    audit_repo: AuditRepoDep,
) -> PublicLinkService:
    return PublicLinkService(session, link_repo, file_repo, permissions, backend, audit_repo)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
UserServiceDep = Annotated[UserService, Depends(get_user_service)]
StorageServiceDep = Annotated[StorageService, Depends(get_storage_service)]
FolderServiceDep = Annotated[FolderService, Depends(get_folder_service)]
FileServiceDep = Annotated[FileService, Depends(get_file_service)]
AccessServiceDep = Annotated[AccessService, Depends(get_access_service)]
PublicLinkServiceDep = Annotated[PublicLinkService, Depends(get_public_link_service)]


async def get_current_user(
    user_repo: UserRepoDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)] = None,
) -> User:
    """Извлекает и проверяет access-токен, возвращает текущего пользователя."""
    if credentials is None:
        raise AuthenticationError("Требуется аутентификация")

    try:
        payload = decode_token(credentials.credentials)
    except jwt.PyJWTError as exc:
        raise AuthenticationError("Недействительный токен") from exc

    if payload.get("type") != "access":
        raise AuthenticationError("Ожидался access-токен")

    try:
        user_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError) as exc:
        raise AuthenticationError("Некорректный токен") from exc

    user = await user_repo.get_by_id(user_id)
    if user is None:
        raise AuthenticationError("Пользователь не найден")
    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]


async def get_current_admin(user: CurrentUserDep) -> User:
    """Требует роль администратора."""
    if not user.is_admin:
        raise PermissionDeniedError("Требуются права администратора")
    return user


CurrentAdminDep = Annotated[User, Depends(get_current_admin)]
