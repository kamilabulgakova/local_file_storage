"""Конфигурация Celery: брокер/бэкенд на Redis, расписание Celery Beat.

Сами задачи (`delete_files_from_minio`, `cleanup_trash`) реализуются на этапе 5
в модуле `app.tasks.jobs`, который автоматически подхватывается через `include`.
"""

from __future__ import annotations

from celery import Celery
from celery.schedules import crontab

from app.core.config import settings

celery_app = Celery(
    "file_storage",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.tasks.jobs"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
)

# Периодические задачи (Celery Beat).
celery_app.conf.beat_schedule = {
    "cleanup-trash-daily": {
        "task": "app.tasks.jobs.cleanup_trash",
        # Раз в сутки в 03:00 UTC.
        "schedule": crontab(hour=3, minute=0),
    },
}
