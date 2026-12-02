# File Storage Server

Асинхронный REST-сервис для хранения файлов и обмена ими: личные и общие хранилища,
папки, мягкое удаление (корзина), публичные ссылки, управление правами доступа.

## Технологии

- **Backend:** Python 3.12, FastAPI (async), SQLAlchemy 2.0 (async), Alembic, Pydantic v2
- **БД:** PostgreSQL 15
- **Файлы:** MinIO (S3-совместимое, через `aiobotocore`)
- **Фоновые задачи:** Celery + Redis
- **Аутентификация:** JWT (access + refresh), пароли — bcrypt
- **Логирование:** structlog (консоль + ротация файлов)
- **Тесты:** pytest + httpx

## Архитектура

```
Клиент → FastAPI (routers + Depends) → Сервисный слой → Репозитории → PostgreSQL
                                                     ↘ FileBackend → MinIO
Redis ← Celery Worker / Beat (фоновые задачи)
```

## Структура проекта

```
app/
  api/             # роутеры, зависимости (Depends), декоратор @require_permission
    routers/       # auth, users, storages, access, files, trash, public
  core/            # config, database, logging, security (JWT/bcrypt), exceptions
  filebackend/     # FileBackend (ABC) + MinioBackend + InMemoryBackend
  models/          # SQLAlchemy-модели (реестр для Alembic)
  repositories/    # репозитории (классы с методами, через Depends)
  schemas/         # Pydantic v2 схемы
  services/        # бизнес-логика: auth, storage, folder, file, access,
                   # public_link, permissions, validation (паттерн «Стратегия»)
  tasks/           # Celery app + задачи (delete_files_from_minio, cleanup_trash)
  main.py          # точка входа FastAPI
alembic/           # миграции БД (async env)
tests/             # pytest: unit + интеграционные (SQLite + InMemoryBackend)
docker/entrypoint.sh
docker-compose.yml         # dev
docker-compose.prod.yml    # prod
```

## Эндпоинты

| Метод+путь | Назначение |
|---|---|
| `POST /auth/register` | Регистрация (создаёт личное хранилище) |
| `POST /auth/login` / `POST /auth/refresh` | Вход / обновление токенов |
| `GET`/`PATCH /users/me` | Профиль |
| `POST`/`GET /storages`, `GET /storages/{id}` | Хранилища |
| `DELETE /storages/{id}` | Полное удаление хранилища со всем содержимым (владелец/админ; личное нельзя) |
| `POST`/`GET /storages/{id}/folders` | Папки |
| `POST /storages/{id}/files` | Загрузка файла (multipart, до 50 ГБ) |
| `GET /files/{id}` | Скачивание (307 → presigned URL MinIO) |
| `DELETE /files/{id}` / `POST /files/{id}/restore` | Корзина / восстановление |
| `DELETE /trash` | Очистка корзины (фоновая задача) |
| `POST /files/{id}/link` / `GET /public/{token}` | Публичные ссылки |
| `POST`/`GET /storages/{id}/access`, `DELETE /storages/{id}/access/{user_id}` | Управление доступом |

## Ключевые решения

- **Скачивание** — редирект 307 на presigned URL MinIO (без проксирования через приложение).
- **Загрузка с компенсацией** — при сбое сохранения метаданных после успешной загрузки в
  MinIO ставится компенсирующая Celery-задача на удаление объекта.
- **Права** — владелец/админ → `full`; грант на папку переопределяет грант хранилища;
  приглашённый не может передавать права дальше; декоратор `@require_permission` на роутах.
- **Валидация загрузок** — паттерн «Стратегия» (размер/квота, MIME, расширение).
- **Файловый бэкенд** — абстракция `FileBackend`; в тестах подменяется `InMemoryBackend`.

## Запуск (Docker Compose)

```bash
cp .env.example .env          # обязательно задайте надёжный SECRET_KEY
docker compose up --build     # db, minio, redis, app, celery_worker, celery_beat
# Миграции Alembic применяются автоматически (docker/entrypoint.sh сервиса app)

# Прод:
docker compose -f docker-compose.prod.yml --env-file .env up -d --build
```

Сервисы:

| Сервис        | URL / порт                     |
|---------------|--------------------------------|
| API           | http://localhost:8000          |
| Swagger UI    | http://localhost:8000/docs     |
| MinIO API     | http://localhost:9000          |
| MinIO Console | http://localhost:9001          |
| PostgreSQL    | localhost:5432                 |
| Redis         | localhost:6379                 |

Проверка живости: `GET http://localhost:8000/health`.

## Локальная разработка

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pre-commit install

# Миграции
alembic revision --autogenerate -m "message"
alembic upgrade head

# Запуск API
uvicorn app.main:app --reload

# Celery
celery -A app.tasks.celery_app worker --loglevel=info
celery -A app.tasks.celery_app beat   --loglevel=info
```

## Переменные окружения

См. `.env.example`. Ключевые группы: PostgreSQL, MinIO, Redis, JWT, логирование.

## Тесты

```bash
pytest                 # 36 тестов
pytest --cov=app       # покрытие ~89%
```

Тесты не требуют Docker: используется SQLite в памяти и `InMemoryBackend` вместо MinIO.
