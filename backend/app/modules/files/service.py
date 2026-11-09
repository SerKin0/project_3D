"""Приём, анализ, выдача и удаление файлов моделей."""

import asyncio
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.modules.files.orm import StoredFile
from app.modules.users.orm import User
from app.services import mesh
from app.services.storage import ALLOWED_EXTENSIONS, EmptyFile, FileTooLarge, StorageError, storage


class FileError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _clean_filename(filename: str | None) -> str:
    name = Path(filename or "model.stl").name
    name = "".join(char for char in name if char.isprintable()).strip()
    return (name or "model.stl")[:255]


def _extension(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise FileError(f"Формат «{ext or 'без расширения'}» не поддерживается. Доступны: {allowed}", 415)
    return ext


async def _analyze(path: Path, ext: str, size: int) -> tuple[mesh.MeshInfo | None, str | None]:
    if size > settings.max_analyze_bytes:
        return None, f"Файл больше {settings.max_analyze_mb} МБ — объём проверит оператор"
    try:
        data = await asyncio.to_thread(path.read_bytes)
        info = await asyncio.to_thread(mesh.parse_mesh, data, ext)
        return info, None
    except mesh.MeshParseError as error:
        return None, str(error)[:250]
    except (OSError, ValueError, MemoryError):
        return None, "Не удалось разобрать модель — объём проверит оператор"


async def _persist(
    db: AsyncSession,
    user: User,
    *,
    filename: str,
    key: str,
    size: int,
    sha256: str,
    ext: str,
) -> StoredFile:
    info, parse_error = await _analyze(storage.path(key), ext, size)
    record = StoredFile(
        user_id=user.id,
        orig_filename=filename,
        stored_key=key,
        ext=ext,
        size_bytes=size,
        sha256=sha256,
        volume_mm3=info.volume_mm3 if info else None,
        surface_mm2=info.surface_mm2 if info else None,
        bbox=list(info.bbox) if info else None,
        triangles=info.triangles if info else None,
        watertight=info.watertight if info else None,
        parse_error=parse_error,
    )
    db.add(record)
    try:
        await db.commit()
    except Exception:
        storage.delete(key)
        raise
    await db.refresh(record)
    return record


async def save_upload(db: AsyncSession, user: User, upload: UploadFile) -> StoredFile:
    filename = _clean_filename(upload.filename)
    ext = _extension(filename)
    try:
        key, size, sha256 = await storage.save_upload(upload, ext)
    except FileTooLarge as error:
        raise FileError(str(error), 413) from error
    except EmptyFile as error:
        raise FileError(str(error), 422) from error
    except StorageError as error:
        raise FileError(str(error), 400) from error

    try:
        return await _persist(db, user, filename=filename, key=key, size=size, sha256=sha256, ext=ext)
    except Exception:
        storage.delete(key)
        raise


async def save_imported_bytes(db: AsyncSession, user: User, filename: str, data: bytes) -> StoredFile:
    filename = _clean_filename(filename)
    ext = _extension(filename)
    try:
        key, size, sha256 = storage.save_bytes(data, ext)
    except FileTooLarge as error:
        raise FileError(str(error), 413) from error
    except EmptyFile as error:
        raise FileError(str(error), 422) from error
    except StorageError as error:
        raise FileError(str(error), 400) from error
    try:
        return await _persist(db, user, filename=filename, key=key, size=size, sha256=sha256, ext=ext)
    except Exception:
        storage.delete(key)
        raise


async def get_file(db: AsyncSession, file_id: int) -> StoredFile | None:
    return await db.get(StoredFile, file_id)


async def staged_files(db: AsyncSession, user_id: int) -> list[StoredFile]:
    stmt = (
        select(StoredFile)
        .where(StoredFile.user_id == user_id, StoredFile.order_id.is_(None))
        .order_by(StoredFile.id.desc())
        .limit(100)
    )
    return list((await db.execute(stmt)).scalars().all())


def can_view(file: StoredFile, user: User) -> bool:
    return file.user_id == user.id or user.is_admin


async def delete_staged(db: AsyncSession, user: User, file: StoredFile) -> None:
    if file.user_id != user.id:
        raise FileError("Файл принадлежит другому пользователю", 403)
    if file.order_id is not None:
        raise FileError("Файл уже прикреплён к заказу", 409)
    storage.delete(file.stored_key)
    await db.delete(file)
    await db.commit()


def content_type(ext: str) -> str:
    return {
        ".stl": "model/stl",
        ".obj": "text/plain; charset=utf-8",
        ".3mf": "model/3mf",
    }.get(ext, "application/octet-stream")
