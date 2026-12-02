"""Юнит-тесты сервисов: безопасность, валидация, разрешение прав."""

from __future__ import annotations

import uuid

import pytest

from app.core.exceptions import PermissionDeniedError, StorageQuotaError, ValidationError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models.access import Permission
from app.models.storage import Storage, StorageType
from app.services.validation import (
    ExtensionValidationStrategy,
    MimeValidationStrategy,
    SizeValidationStrategy,
    UploadContext,
    UploadValidator,
)


# --- security ----------------------------------------------------------------
def test_password_hash_roundtrip():
    h = hash_password("correct horse")
    assert h != "correct horse"
    assert verify_password("correct horse", h)
    assert not verify_password("wrong", h)


def test_password_over_72_bytes():
    # bcrypt усекает до 72 байт — функция не должна падать
    long_pw = "a" * 200
    h = hash_password(long_pw)
    assert verify_password(long_pw, h)


def test_token_type_distinction():
    uid = str(uuid.uuid4())
    access = decode_token(create_access_token(uid))
    refresh = decode_token(create_refresh_token(uid))
    assert access["type"] == "access"
    assert refresh["type"] == "refresh"
    assert access["sub"] == uid


# --- стратегии валидации -----------------------------------------------------
def _storage(**kw) -> Storage:
    defaults = dict(
        name="S",
        owner_id=uuid.uuid4(),
        type=StorageType.shared,
        storage_limit_bytes=None,
        file_size_limit_bytes=None,
        allowed_mime_types=None,
        allowed_extensions=None,
    )
    defaults.update(kw)
    return Storage(**defaults)


def _ctx(storage: Storage, *, size=10, usage=0, name="f.txt", mime="text/plain") -> UploadContext:
    return UploadContext(
        storage=storage, filename=name, mime_type=mime, size_bytes=size, current_usage_bytes=usage
    )


def test_size_strategy_rejects_empty():
    with pytest.raises(ValidationError):
        SizeValidationStrategy().validate(_ctx(_storage(), size=0))


def test_size_strategy_file_limit():
    storage = _storage(file_size_limit_bytes=5)
    with pytest.raises(StorageQuotaError):
        SizeValidationStrategy().validate(_ctx(storage, size=10))


def test_size_strategy_quota():
    storage = _storage(storage_limit_bytes=100)
    with pytest.raises(StorageQuotaError):
        SizeValidationStrategy().validate(_ctx(storage, size=50, usage=80))


def test_mime_strategy():
    storage = _storage(allowed_mime_types=["image/png"])
    with pytest.raises(ValidationError):
        MimeValidationStrategy().validate(_ctx(storage, mime="text/plain"))
    # разрешённый проходит
    MimeValidationStrategy().validate(_ctx(storage, mime="image/png"))


def test_extension_strategy_normalizes():
    storage = _storage(allowed_extensions=[".TXT"])
    ExtensionValidationStrategy().validate(_ctx(storage, name="file.txt"))
    with pytest.raises(ValidationError):
        ExtensionValidationStrategy().validate(_ctx(storage, name="file.pdf"))


def test_validator_runs_all():
    storage = _storage(allowed_extensions=["txt"], file_size_limit_bytes=5)
    validator = UploadValidator()
    with pytest.raises(StorageQuotaError):
        validator.validate(_ctx(storage, size=10, name="f.txt"))


# --- разрешение прав ---------------------------------------------------------
async def test_permission_resolution(session_factory):
    from app.models.access import AccessGrant, ResourceType
    from app.models.folder import Folder
    from app.models.user import User, UserRole
    from app.repositories.folder import FolderRepository
    from app.repositories.grant import GrantRepository
    from app.repositories.storage import StorageRepository
    from app.services.permissions import PermissionService

    async with session_factory() as s:
        owner = User(email="o@e.com", hashed_password="x", role=UserRole.user)
        other = User(email="x@e.com", hashed_password="x", role=UserRole.user)
        admin = User(email="a@e.com", hashed_password="x", role=UserRole.admin)
        s.add_all([owner, other, admin])
        await s.flush()
        storage = Storage(name="S", owner_id=owner.id, type=StorageType.shared)
        s.add(storage)
        await s.flush()
        folder = Folder(name="F", storage_id=storage.id, created_by=owner.id)
        s.add(folder)
        await s.flush()

        perms = PermissionService(StorageRepository(s), FolderRepository(s), GrantRepository(s))

        # владелец → full
        assert await perms.resolve_storage_permission(owner, storage) == Permission.full
        # админ → full
        assert await perms.resolve_storage_permission(admin, storage) == Permission.full
        # посторонний → нет доступа
        assert await perms.resolve_storage_permission(other, storage) is None

        # грант read на хранилище
        s.add(
            AccessGrant(
                user_id=other.id,
                resource_type=ResourceType.storage,
                resource_id=storage.id,
                permission=Permission.read,
                granted_by=owner.id,
            )
        )
        await s.flush()
        assert await perms.resolve_storage_permission(other, storage) == Permission.read

        # грант на папку переопределяет грант хранилища (write > read)
        s.add(
            AccessGrant(
                user_id=other.id,
                resource_type=ResourceType.folder,
                resource_id=folder.id,
                permission=Permission.write,
                granted_by=owner.id,
            )
        )
        await s.flush()
        assert await perms.resolve_folder_permission(other, folder) == Permission.write

        # require_* бросает при нехватке прав
        with pytest.raises(PermissionDeniedError):
            await perms.require_storage(other, storage.id, Permission.full)


def test_permission_satisfies_ordering():
    assert Permission.full.satisfies(Permission.read)
    assert Permission.write.satisfies(Permission.read)
    assert not Permission.read.satisfies(Permission.write)
