"""Роуты аутентификации: регистрация, вход, обновление токенов."""

from __future__ import annotations

from fastapi import APIRouter, status

from app.api.deps import AuthServiceDep
from app.schemas.user import RefreshRequest, Token, UserCreate, UserLogin, UserRead

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def register(data: UserCreate, service: AuthServiceDep) -> UserRead:
    """Регистрирует пользователя и создаёт для него личное хранилище."""
    user = await service.register(data)
    return UserRead.model_validate(user)


@router.post("/login", response_model=Token)
async def login(data: UserLogin, service: AuthServiceDep) -> Token:
    """Аутентифицирует пользователя и выдаёт пару токенов."""
    user = await service.authenticate(data.email, data.password)
    return service.issue_tokens(user)


@router.post("/refresh", response_model=Token)
async def refresh(data: RefreshRequest, service: AuthServiceDep) -> Token:
    """Выдаёт новую пару токенов по refresh-токену."""
    return await service.refresh_tokens(data.refresh_token)
