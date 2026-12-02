"""Настройки приложения, загружаемые из окружения / .env (Pydantic Settings)."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Конфигурация сервиса: БД, MinIO, Redis, JWT, логирование, лимиты."""

    # PostgreSQL
    DATABASE_URL: str = "postgresql+asyncpg://file_user:file_pass@db:5432/file_storage"

    # MinIO
    MINIO_ENDPOINT: str = "minio:9000"
    # Адрес, доступный клиенту/браузеру, для presigned URL (по умолчанию = MINIO_ENDPOINT).
    # В docker-окружении внутренний хост minio:9000 недоступен из браузера — задайте
    # localhost:9000, чтобы ссылки на скачивание открывались.
    MINIO_PUBLIC_ENDPOINT: str | None = None
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = "minioadmin"
    MINIO_BUCKET: str = "files"
    MINIO_SECURE: bool = False

    # Redis
    REDIS_URL: str = "redis://redis:6379/0"

    # JWT
    SECRET_KEY: str = "your-secret-key-here"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # App
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    DEBUG: bool = True

    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_JSON: bool = False  # True -> structured JSON logs, False -> human-readable console
    LOG_FILE: str | None = None  # if set, logs are also written to this file (rotated)
    LOG_FILE_MAX_BYTES: int = 10 * 1024 * 1024  # 10 MB per file
    LOG_FILE_BACKUP_COUNT: int = 5

    # Storage / uploads
    PRESIGNED_URL_EXPIRE_SECONDS: int = 3600
    TRASH_RETENTION_DAYS: int = 30
    # Глобальный потолок размера файла (50 ГБ) — лимит хранилища может быть строже.
    MAX_FILE_SIZE_BYTES: int = 50 * 1024**3

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
