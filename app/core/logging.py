"""Конфигурация логирования на базе structlog с поддержкой ротации файлов.

Маршрутизирует записи structlog и stdlib-логгеры через единый pipeline процессоров,
а вывод направляет в консоль и (опционально) в файл с ротацией по размеру.
"""

from __future__ import annotations

import logging
import logging.handlers
import sys

import structlog

from app.core.config import settings

# Общие процессоры, применяемые ко всем записям (structlog и stdlib).
_SHARED_PROCESSORS: list[structlog.types.Processor] = [
    structlog.contextvars.merge_contextvars,
    structlog.stdlib.add_log_level,
    structlog.stdlib.add_logger_name,
    structlog.processors.TimeStamper(fmt="iso"),
    structlog.processors.StackInfoRenderer(),
    structlog.processors.format_exc_info,
]


def _build_renderer() -> structlog.types.Processor:
    """Возвращает рендерер итоговой записи (JSON или цветной консольный)."""
    if settings.LOG_JSON:
        return structlog.processors.JSONRenderer()
    return structlog.dev.ConsoleRenderer(colors=sys.stderr.isatty())


def _build_handlers() -> list[logging.Handler]:
    """Создаёт обработчики: консоль (stderr) и, при наличии LOG_FILE, файл с ротацией."""
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]

    if settings.LOG_FILE:
        file_handler = logging.handlers.RotatingFileHandler(
            filename=settings.LOG_FILE,
            maxBytes=settings.LOG_FILE_MAX_BYTES,
            backupCount=settings.LOG_FILE_BACKUP_COUNT,
            encoding="utf-8",
        )
        handlers.append(file_handler)

    return handlers


def configure_logging() -> None:
    """Настраивает structlog и stdlib logging. Идемпотентна — можно вызывать повторно."""
    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=_SHARED_PROCESSORS,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            _build_renderer(),
        ],
    )

    handlers = _build_handlers()
    for handler in handlers:
        handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    for handler in handlers:
        root_logger.addHandler(handler)
    root_logger.setLevel(settings.LOG_LEVEL.upper())

    structlog.configure(
        processors=[
            *_SHARED_PROCESSORS,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """Wrapper для получения именованного structlog-логгера."""
    return structlog.get_logger(name)
