"""Точка входа FastAPI-приложения File Storage Server."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.routers import access as access_router
from app.api.routers import auth as auth_router
from app.api.routers import files as files_router
from app.api.routers import public as public_router
from app.api.routers import storages as storages_router
from app.api.routers import trash as trash_router
from app.api.routers import users as users_router
from app.core.config import settings
from app.core.exceptions import AppError
from app.core.logging import configure_logging, get_logger
from app.filebackend import get_file_backend

configure_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Управляет жизненным циклом приложения: инициализация и освобождение ресурсов."""
    logger.info("app.startup", debug=settings.DEBUG)
    try:
        await get_file_backend().ensure_bucket()
    except Exception:
        # Не валим старт приложения, если MinIO ещё недоступен — логируем и продолжаем.
        logger.warning("startup.ensure_bucket_failed", exc_info=True)
    yield
    logger.info("app.shutdown")


app = FastAPI(
    title="File Storage Server",
    version="0.1.0",
    debug=settings.DEBUG,
    lifespan=lifespan,
)


@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    """Преобразует доменные ошибки в JSON-ответ с понятным сообщением."""
    logger.warning(
        "app.error",
        error=type(exc).__name__,
        detail=exc.detail,
        path=request.url.path,
    )
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.get("/health", tags=["system"])
async def health_check() -> dict[str, str]:
    """Проверка живости сервиса."""
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
async def root() -> RedirectResponse:
    """Редирект на демонстрационный UI."""
    return RedirectResponse(url="/ui/")


app.include_router(auth_router.router)
app.include_router(users_router.router)
app.include_router(storages_router.router)
app.include_router(access_router.router)
app.include_router(files_router.router)
app.include_router(trash_router.router)
app.include_router(public_router.router)

# Демонстрационный UI (статика). html=True отдаёт index.html на /ui/.
_STATIC_DIR = Path(__file__).parent / "static"
app.mount("/ui", StaticFiles(directory=str(_STATIC_DIR), html=True), name="ui")
