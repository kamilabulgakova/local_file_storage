"""Публичный роут скачивания файла по токену (без аутентификации)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, status
from fastapi.responses import RedirectResponse

from app.api.deps import PublicLinkServiceDep

router = APIRouter(prefix="/public", tags=["public"])


@router.get("/{token}", status_code=status.HTTP_307_TEMPORARY_REDIRECT)
async def download_by_token(
    token: uuid.UUID,
    service: PublicLinkServiceDep,
) -> RedirectResponse:
    """Редирект на presigned URL по действующей публичной ссылке."""
    url = await service.resolve(token)
    return RedirectResponse(url=url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)
