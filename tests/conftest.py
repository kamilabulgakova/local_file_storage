"""Общие фикстуры тестов: БД в памяти (SQLite), подмена MinIO, HTTP-клиент."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Достаточно длинный секрет — чтобы не сыпать предупреждениями pyjwt в тестах.
from app.core.config import settings

settings.SECRET_KEY = "test-secret-key-of-sufficient-length-0123456789"

import app.tasks.jobs as jobs  # noqa: E402
from app.api.deps import get_file_backend  # noqa: E402
from app.core.database import get_db  # noqa: E402
from app.filebackend.memory import InMemoryBackend  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402


@pytest_asyncio.fixture
async def engine():
    """Свежий движок SQLite в памяти со схемой на каждый тест."""
    eng = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    await eng.dispose()


@pytest_asyncio.fixture
async def session_factory(engine) -> async_sessionmaker[AsyncSession]:
    """Фабрика сессий, привязанная к тестовому движку."""
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture
def backend() -> InMemoryBackend:
    """Подменный файловый бэкенд в памяти."""
    return InMemoryBackend()


@pytest_asyncio.fixture
async def client(session_factory, backend, monkeypatch) -> AsyncIterator[AsyncClient]:
    """HTTP-клиент с подменёнными зависимостями БД и файлового бэкенда."""

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_file_backend] = lambda: backend
    # Celery-задачи (компенсация, очистка) используют тот же тестовый бэкенд.
    monkeypatch.setattr(jobs, "get_file_backend", lambda: backend)
    # Вместо отправки в Redis записываем поставленные на удаление ключи —
    # фактическое удаление из MinIO покрыто отдельно (tests/test_tasks.py).
    backend.enqueued = []
    monkeypatch.setattr(
        jobs.delete_files_from_minio, "delay", lambda keys: backend.enqueued.extend(keys)
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport, base_url="http://test", follow_redirects=False
    ) as http_client:
        yield http_client

    app.dependency_overrides.clear()


async def register(client: AsyncClient, email: str, password: str = "secret123") -> str:
    """Регистрирует пользователя, возвращает его id."""
    resp = await client.post("/auth/register", json={"email": email, "password": password})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def auth_headers(
    client: AsyncClient, email: str, password: str = "secret123"
) -> dict[str, str]:
    """Возвращает заголовок Authorization для пользователя (регистрирует при нужде)."""
    resp = await client.post("/auth/login", json={"email": email, "password": password})
    if resp.status_code != 200:
        await register(client, email, password)
        resp = await client.post("/auth/login", json={"email": email, "password": password})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}
