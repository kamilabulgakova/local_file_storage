"""Сервис файлов: загрузка с компенсацией, скачивание, корзина."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import NotFoundError, StorageQuotaError, ValidationError
from app.core.logging import get_logger
from app.filebackend.base import FileBackend
from app.models.access import Permission
from app.models.file import File
from app.models.storage import Storage
from app.models.user import User
from app.repositories.file import FileRepository
from app.services.permissions import PermissionService
from app.services.validation import (
    ExtensionValidationStrategy,
    MimeValidationStrategy,
    UploadContext,
    UploadValidator,
)

logger = get_logger(__name__)

_READ_CHUNK = 1024 * 1024  # 1 МБ — размер чтения из загружаемого потока
_DEFAULT_MIME = "application/octet-stream"


class FileService:
    """Загрузка/скачивание файлов и работа с корзиной (мягкое удаление)."""

    def __init__(
        self,
        session: AsyncSession,
        file_repo: FileRepository,
        permissions: PermissionService,
        backend: FileBackend,
        validator: UploadValidator | None = None,
    ) -> None:
        self.session = session
        self.file_repo = file_repo
        self.permissions = permissions
        self.backend = backend
        self.validator = validator or UploadValidator()

    async def upload(
        self,
        user: User,
        storage_id: uuid.UUID,
        upload: UploadFile,
        folder_id: uuid.UUID | None = None,
    ) -> File:
        """Загружает файл в хранилище с компенсацией при сбое сохранения метаданных.

        Порядок: проверка прав и предвалидация → потоковая загрузка в MinIO
        (с ограничением размера на лету) → сохранение метаданных в БД. Если запись
        в БД падает после успешной загрузки, ставится компенсирующая задача на
        удаление объекта из MinIO.
        """
        storage = await self.permissions.require_storage(user, storage_id, Permission.write)

        if folder_id is not None:
            folder = await self.permissions.require_folder(user, folder_id, Permission.write)
            if folder.storage_id != storage_id:
                raise ValidationError("Папка принадлежит другому хранилищу")

        filename = upload.filename
        if not filename:
            raise ValidationError("Имя файла не указано")
        mime_type = upload.content_type or _DEFAULT_MIME

        usage = await self.file_repo.total_active_size(storage_id)

        # Предвалидация по тому, что известно до чтения тела: MIME и расширение.
        pre_ctx = UploadContext(
            storage=storage,
            filename=filename,
            mime_type=mime_type,
            size_bytes=0,
            current_usage_bytes=usage,
        )
        MimeValidationStrategy().validate(pre_ctx)
        ExtensionValidationStrategy().validate(pre_ctx)

        effective_max = self._effective_max_size(storage, usage)
        s3_key = f"{storage_id}/{uuid.uuid4().hex}"

        # Потоковая загрузка в MinIO с ограничением размера на лету.
        total = await self.backend.save_stream(
            s3_key,
            self._stream_with_limit(upload, effective_max),
            mime_type,
        )

        # Финальная валидация по фактическому размеру (пустой файл, квота).
        final_ctx = UploadContext(
            storage=storage,
            filename=filename,
            mime_type=mime_type,
            size_bytes=total,
            current_usage_bytes=usage,
        )
        try:
            self.validator.validate(final_ctx)
        except (ValidationError, StorageQuotaError):
            await self._compensate(s3_key)
            raise

        # Метаданные сохраняем после загрузки; при сбое объект из MinIO удаляется компенсацией.
        file = File(
            storage_id=storage_id,
            folder_id=folder_id,
            owner_id=user.id,
            original_name=filename,
            size_bytes=total,
            mime_type=mime_type,
            s3_key=s3_key,
        )
        try:
            await self.file_repo.add(file)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception("file.metadata_save_failed", s3_key=s3_key)
            await self._compensate(s3_key)
            raise

        await self.session.refresh(file)
        logger.info("file.uploaded", file_id=str(file.id), size=total, storage_id=str(storage_id))
        return file

    async def list_files(
        self, user: User, storage_id: uuid.UUID, include_deleted: bool = False
    ) -> list[File]:
        """Список файлов хранилища (нужно право чтения)."""
        await self.permissions.require_storage(user, storage_id, Permission.read)
        return await self.file_repo.list_all_in_storage(storage_id, include_deleted)

    async def get_download_url(self, user: User, file_id: uuid.UUID) -> str:
        """Возвращает presigned URL для скачивания активного файла."""
        file = await self.file_repo.get_by_id(file_id)
        if file is None or file.is_deleted:
            raise NotFoundError("Файл не найден")
        await self.permissions.require_file_access(user, file, Permission.read)
        return await self.backend.generate_presigned_url(
            file.s3_key, settings.PRESIGNED_URL_EXPIRE_SECONDS
        )

    async def soft_delete(self, user: User, file_id: uuid.UUID) -> None:
        """Помещает файл в корзину (мягкое удаление)."""
        file = await self.file_repo.get_by_id(file_id)
        if file is None or file.is_deleted:
            raise NotFoundError("Файл не найден")
        await self.permissions.require_file_access(user, file, Permission.write)
        file.deleted_at = datetime.now(UTC)
        await self.session.commit()
        logger.info("file.soft_deleted", file_id=str(file_id))

    async def restore(self, user: User, file_id: uuid.UUID) -> File:
        """Восстанавливает файл из корзины."""
        file = await self.file_repo.get_by_id(file_id)
        if file is None:
            raise NotFoundError("Файл не найден")
        await self.permissions.require_file_access(user, file, Permission.write)
        if file.is_deleted:
            file.deleted_at = None
            await self.session.commit()
            await self.session.refresh(file)
            logger.info("file.restored", file_id=str(file_id))
        return file

    async def purge_trash(self, user: User) -> int:
        """Окончательно удаляет файлы пользователя из корзины. Возвращает их число.

        Метаданные удаляются синхронно, объекты MinIO — фоновой Celery-задачей.
        """
        files = await self.file_repo.list_trashed_owned_by(user.id)
        keys = [f.s3_key for f in files]
        for file in files:
            await self.session.delete(file)
        await self.session.commit()
        if keys:
            self._enqueue_delete(keys)
        logger.info("trash.purged", count=len(keys), user_id=str(user.id))
        return len(keys)

    @staticmethod
    def _effective_max_size(storage: Storage, usage: int) -> int:
        """Максимально допустимый размер загружаемого файла с учётом лимитов и квоты."""
        max_size = settings.MAX_FILE_SIZE_BYTES
        if storage.file_size_limit_bytes is not None:
            max_size = min(max_size, storage.file_size_limit_bytes)
        if storage.storage_limit_bytes is not None:
            remaining = max(storage.storage_limit_bytes - usage, 0)
            max_size = min(max_size, remaining)
        return max_size

    @staticmethod
    async def _stream_with_limit(upload: UploadFile, max_bytes: int) -> AsyncIterator[bytes]:
        """Читает тело загрузки чанками, прерываясь при превышении лимита."""
        read = 0
        while True:
            chunk = await upload.read(_READ_CHUNK)
            if not chunk:
                break
            read += len(chunk)
            if read > max_bytes:
                raise StorageQuotaError(f"Размер файла превышает допустимый предел {max_bytes} Б")
            yield chunk

    async def _compensate(self, s3_key: str) -> None:
        """Компенсирующее удаление объекта из MinIO (через Celery, с фолбэком)."""
        try:
            self._enqueue_delete([s3_key])
        except Exception:
            logger.warning("compensation.enqueue_failed.direct_delete", key=s3_key)
            await self.backend.delete(s3_key)

    @staticmethod
    def _enqueue_delete(keys: list[str]) -> None:
        """Ставит фоновую задачу удаления объектов из MinIO."""
        from app.tasks.jobs import delete_files_from_minio

        delete_files_from_minio.delay(keys)
