"""Доменные исключения приложения и их HTTP-семантика.

Каждое исключение несёт ``status_code`` и человекочитаемый ``detail``; единый
обработчик в ``app.main`` превращает их в JSON-ответ ``{"detail": ...}``.
"""

from __future__ import annotations


class AppError(Exception):
    """Базовая ошибка приложения с привязкой к HTTP-статусу."""

    status_code: int = 400
    default_detail: str = "Ошибка приложения"

    def __init__(self, detail: str | None = None) -> None:
        self.detail = detail or self.default_detail
        super().__init__(self.detail)


class ValidationError(AppError):
    """Некорректные входные данные / нарушение правил валидации (422)."""

    status_code = 422
    default_detail = "Ошибка валидации"


class AuthenticationError(AppError):
    """Не аутентифицирован или невалидные учётные данные (401)."""

    status_code = 401
    default_detail = "Не удалось пройти аутентификацию"


class PermissionDeniedError(AppError):
    """Недостаточно прав для выполнения операции (403)."""

    status_code = 403
    default_detail = "Недостаточно прав"


class NotFoundError(AppError):
    """Ресурс не найден (404)."""

    status_code = 404
    default_detail = "Ресурс не найден"


class ConflictError(AppError):
    """Конфликт состояния, например дублирующийся email (409)."""

    status_code = 409
    default_detail = "Конфликт состояния ресурса"


class StorageQuotaError(AppError):
    """Превышен лимит хранилища или размера файла (413)."""

    status_code = 413
    default_detail = "Превышен лимит хранилища"
