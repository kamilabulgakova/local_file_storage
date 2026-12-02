"""Окружение Alembic для асинхронного движка SQLAlchemy (asyncpg)."""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config
from sqlalchemy.pool import NullPool

from alembic import context
from app.core.config import settings

# Импорт реестра моделей наполняет Base.metadata всеми таблицами проекта.
from app.models import Base  # noqa: E402

config = context.config

# Перекрываем URL из alembic.ini значением из настроек приложения (.env).
config.set_main_option("sqlalchemy.url", settings.DATABASE_URL)

# Логирование настраивается через structlog (app.core.logging), поэтому секции
# [loggers]/[handlers]/[formatters] в alembic.ini не требуются. Применяем fileConfig
# только если они присутствуют, чтобы не падать с KeyError.
if config.config_file_name is not None and config.get_section("formatters"):
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Миграции в offline-режиме: генерация SQL без подключения к БД."""
    context.configure(
        url=settings.DATABASE_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """Миграции в online-режиме через асинхронный движок."""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
