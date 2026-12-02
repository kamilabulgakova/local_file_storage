"""Валидация загружаемых файлов через паттерн «Стратегия».

Каждая стратегия проверяет один аспект (размер, MIME-тип, расширение) и бросает
``ValidationError`` с понятным сообщением. ``UploadValidator`` последовательно
применяет набор стратегий.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.core.config import settings
from app.core.exceptions import StorageQuotaError, ValidationError
from app.models.storage import Storage


@dataclass(frozen=True)
class UploadContext:
    """Входные данные для валидации одной загрузки."""

    storage: Storage
    filename: str
    mime_type: str
    size_bytes: int
    current_usage_bytes: int  # суммарный размер активных файлов в хранилище


class ValidationStrategy(ABC):
    """Контракт стратегии валидации загрузки."""

    @abstractmethod
    def validate(self, ctx: UploadContext) -> None:
        """Проверяет контекст; при нарушении бросает доменное исключение."""


class SizeValidationStrategy(ValidationStrategy):
    """Проверяет размер файла и квоту хранилища."""

    def validate(self, ctx: UploadContext) -> None:
        if ctx.size_bytes <= 0:
            raise ValidationError("Файл пустой")

        # Потолок размера одного файла: глобальный и (если задан) лимит хранилища.
        max_file = settings.MAX_FILE_SIZE_BYTES
        if ctx.storage.file_size_limit_bytes is not None:
            max_file = min(max_file, ctx.storage.file_size_limit_bytes)
        if ctx.size_bytes > max_file:
            raise StorageQuotaError(
                f"Размер файла {ctx.size_bytes} Б превышает допустимый предел {max_file} Б"
            )

        # Квота всего хранилища.
        limit = ctx.storage.storage_limit_bytes
        if limit is not None and ctx.current_usage_bytes + ctx.size_bytes > limit:
            available = max(limit - ctx.current_usage_bytes, 0)
            raise StorageQuotaError(
                f"Недостаточно места в хранилище: доступно {available} Б, "
                f"требуется {ctx.size_bytes} Б"
            )


class MimeValidationStrategy(ValidationStrategy):
    """Проверяет MIME-тип против белого списка хранилища (если он задан)."""

    def validate(self, ctx: UploadContext) -> None:
        allowed = ctx.storage.allowed_mime_types
        if allowed and ctx.mime_type not in allowed:
            raise ValidationError(f"MIME-тип '{ctx.mime_type}' не разрешён для этого хранилища")


class ExtensionValidationStrategy(ValidationStrategy):
    """Проверяет расширение файла против белого списка хранилища (если он задан)."""

    def validate(self, ctx: UploadContext) -> None:
        allowed = ctx.storage.allowed_extensions
        if not allowed:
            return
        ext = os.path.splitext(ctx.filename)[1].lower().lstrip(".")
        normalized = {e.lower().lstrip(".") for e in allowed}
        if ext not in normalized:
            raise ValidationError(f"Расширение '.{ext}' не разрешено для этого хранилища")


class UploadValidator:
    """Применяет набор стратегий валидации к контексту загрузки."""

    def __init__(self, strategies: list[ValidationStrategy] | None = None) -> None:
        self.strategies = strategies or [
            SizeValidationStrategy(),
            MimeValidationStrategy(),
            ExtensionValidationStrategy(),
        ]

    def validate(self, ctx: UploadContext) -> None:
        """Прогоняет все стратегии; первая нарушенная бросает исключение."""
        for strategy in self.strategies:
            strategy.validate(ctx)
