"""Реализация ``FileBackend`` поверх MinIO (S3-совместимое) через aiobotocore."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from aiobotocore.session import AioSession, get_session
from botocore.exceptions import ClientError

from app.core.config import settings
from app.core.logging import get_logger
from app.filebackend.base import FileBackend

logger = get_logger(__name__)

# Размер части multipart-загрузки (S3 требует >= 5 МБ для всех частей, кроме последней).
_PART_SIZE = 8 * 1024 * 1024


class MinioBackend(FileBackend):
    """Хранение объектов в MinIO с потоковой multipart-загрузкой больших файлов."""

    def __init__(
        self,
        endpoint: str | None = None,
        access_key: str | None = None,
        secret_key: str | None = None,
        bucket: str | None = None,
        secure: bool | None = None,
    ) -> None:
        self._bucket = bucket or settings.MINIO_BUCKET
        self._access_key = access_key or settings.MINIO_ACCESS_KEY
        self._secret_key = secret_key or settings.MINIO_SECRET_KEY
        secure = settings.MINIO_SECURE if secure is None else secure
        scheme = "https" if secure else "http"

        def _with_scheme(value: str) -> str:
            return value if "://" in value else f"{scheme}://{value}"

        # Внутренний адрес — для загрузки/удаления; публичный — для presigned URL.
        raw_endpoint = endpoint or settings.MINIO_ENDPOINT
        self._endpoint_url = _with_scheme(raw_endpoint)
        raw_public = settings.MINIO_PUBLIC_ENDPOINT or raw_endpoint
        self._public_endpoint_url = _with_scheme(raw_public)
        self._session: AioSession = get_session()

    def _client(self) -> Any:
        """Контекстный менеджер S3-клиента aiobotocore (внутренний адрес)."""
        return self._make_client(self._endpoint_url)

    def _public_client(self) -> Any:
        """S3-клиент с публичным адресом — для генерации presigned URL."""
        return self._make_client(self._public_endpoint_url)

    def _make_client(self, endpoint_url: str) -> Any:
        return self._session.create_client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=self._access_key,
            aws_secret_access_key=self._secret_key,
            region_name="us-east-1",
        )

    async def ensure_bucket(self) -> None:
        """Создаёт бакет, если он ещё не существует."""
        async with self._client() as client:
            try:
                await client.head_bucket(Bucket=self._bucket)
            except ClientError:
                logger.info("minio.create_bucket", bucket=self._bucket)
                await client.create_bucket(Bucket=self._bucket)

    async def save_stream(
        self,
        key: str,
        chunks: AsyncIterator[bytes],
        content_type: str,
    ) -> int:
        """Загружает объект потоково через S3 multipart upload. Возвращает размер."""
        async with self._client() as client:
            created = await client.create_multipart_upload(
                Bucket=self._bucket,
                Key=key,
                ContentType=content_type,
            )
            upload_id = created["UploadId"]
            parts: list[dict[str, Any]] = []
            buffer = bytearray()
            part_number = 1
            total = 0

            async def _flush_part(data: bytes) -> None:
                nonlocal part_number
                resp = await client.upload_part(
                    Bucket=self._bucket,
                    Key=key,
                    PartNumber=part_number,
                    UploadId=upload_id,
                    Body=data,
                )
                parts.append({"ETag": resp["ETag"], "PartNumber": part_number})
                part_number += 1

            try:
                async for chunk in chunks:
                    if not chunk:
                        continue
                    buffer.extend(chunk)
                    total += len(chunk)
                    while len(buffer) >= _PART_SIZE:
                        await _flush_part(bytes(buffer[:_PART_SIZE]))
                        del buffer[:_PART_SIZE]

                # Остаток (или пустой объект) — последней частью.
                if buffer or not parts:
                    await _flush_part(bytes(buffer))

                await client.complete_multipart_upload(
                    Bucket=self._bucket,
                    Key=key,
                    UploadId=upload_id,
                    MultipartUpload={"Parts": parts},
                )
            except Exception:
                # Прерываем загрузку, чтобы не копились незавершённые части.
                await client.abort_multipart_upload(
                    Bucket=self._bucket, Key=key, UploadId=upload_id
                )
                logger.exception("minio.upload_failed", key=key)
                raise

            return total

    async def generate_presigned_url(self, key: str, expires_in: int) -> str:
        """Возвращает presigned GET-URL для скачивания объекта (публичный адрес)."""
        async with self._public_client() as client:
            return await client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self._bucket, "Key": key},
                ExpiresIn=expires_in,
            )

    async def delete(self, key: str) -> None:
        """Удаляет объект (отсутствие объекта не считается ошибкой)."""
        async with self._client() as client:
            await client.delete_object(Bucket=self._bucket, Key=key)

    async def delete_many(self, keys: list[str]) -> None:
        """Пакетно удаляет объекты."""
        if not keys:
            return
        async with self._client() as client:
            # S3 DeleteObjects ограничен 1000 ключами за запрос.
            for start in range(0, len(keys), 1000):
                batch = keys[start : start + 1000]
                await client.delete_objects(
                    Bucket=self._bucket,
                    Delete={"Objects": [{"Key": k} for k in batch], "Quiet": True},
                )
