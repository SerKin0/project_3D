"""Приём, анализ, выдача и удаление файлов моделей."""

import asyncio
import struct
from dataclasses import asdict
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.modules.files.orm import StoredFile
from app.modules.users.orm import User
from app.services import mesh
from app.services.storage import (
    ALLOWED_EXTENSIONS,
    THUMBNAIL_MAX_BYTES,
    EmptyFile,
    FileTooLarge,
    StorageError,
    storage,
)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
MAX_PREVIEW_SIDE = 480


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
        return None, f"Файл больше {settings.max_analyze_mb} МБ: объём проверит оператор"
    try:
        data = await asyncio.to_thread(path.read_bytes)
        info = await asyncio.to_thread(mesh.parse_mesh, data, ext)
        return info, None
    except mesh.MeshParseError as error:
        return None, str(error)[:250]
    except (OSError, ValueError, MemoryError):
        return None, "Не удалось разобрать модель: объём проверит оператор"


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
        colors=[asdict(color) for color in info.colors] if info and info.colors else None,
        plates=info.plates if info else 1,
        parts=[asdict(part) for part in info.parts] if info and info.parts else None,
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


def can_view_preview(file: StoredFile, user: User) -> bool:
    """Превью заказанного файла видят ещё и печатники — им нужен контекст очереди."""
    return can_view(file, user) or (file.order_id is not None and user.is_printer)


def _validate_preview(data: bytes) -> None:
    if len(data) > THUMBNAIL_MAX_BYTES:
        raise FileError(f"Превью больше {THUMBNAIL_MAX_BYTES // 1024} КБ", 413)
    if len(data) < 24 or not data.startswith(PNG_SIGNATURE):
        raise FileError("Превью должно быть PNG-файлом", 415)
    width, height = struct.unpack(">II", data[16:24])
    if not width or not height:
        raise FileError("Некорректный размер превью", 422)
    if width > MAX_PREVIEW_SIDE or height > MAX_PREVIEW_SIDE:
        raise FileError(f"Превью больше {MAX_PREVIEW_SIDE}×{MAX_PREVIEW_SIDE} пикселей", 422)


async def save_preview(db: AsyncSession, user: User, file: StoredFile, data: bytes) -> StoredFile:
    if file.user_id != user.id and not user.is_admin:
        raise FileError("Файл принадлежит другому пользователю", 403)
    _validate_preview(data)

    previous_key = file.preview_key
    try:
        key = await asyncio.to_thread(storage.save_preview, data)
    except StorageError as error:
        raise FileError(str(error), 400) from error

    file.preview_key = key
    try:
        await db.commit()
    except Exception:
        storage.delete(key)
        raise
    if previous_key and previous_key != key:
        storage.delete(previous_key)
    await db.refresh(file)
    return file


async def duplicate_file(db: AsyncSession, user: User, file: StoredFile) -> StoredFile:
    """Создать копию загруженного файла с отдельным файлом в хранилище."""
    if file.user_id != user.id:
        raise FileError("Файл принадлежит другому пользователю", 403)
    if file.order_id is not None:
        raise FileError("Файл уже прикреплён к заказу", 409)
    try:
        stored_key = await asyncio.to_thread(storage.copy_file, file.stored_key)
        preview_key = (
            await asyncio.to_thread(storage.copy_file, file.preview_key)
            if file.preview_key
            else None
        )
    except StorageError as error:
        raise FileError(str(error), 410) from error

    duplicate = StoredFile(
        user_id=user.id,
        orig_filename=file.orig_filename,
        stored_key=stored_key,
        preview_key=preview_key,
        ext=file.ext,
        size_bytes=file.size_bytes,
        sha256=file.sha256,
        quantity=file.quantity,
        material=file.material,
        color=file.color,
        quality=file.quality,
        infill_pct=file.infill_pct,
        postprocessing=list(file.postprocessing) if isinstance(file.postprocessing, list) else [],
        plates=file.plates,
        volume_mm3=file.volume_mm3,
        surface_mm2=file.surface_mm2,
        bbox=list(file.bbox) if isinstance(file.bbox, list) else None,
        triangles=file.triangles,
        watertight=file.watertight,
        parse_error=file.parse_error,
        colors=list(file.colors) if isinstance(file.colors, list) else None,
        parts=list(file.parts) if isinstance(file.parts, list) else None,
    )
    db.add(duplicate)
    try:
        await db.commit()
    except Exception:
        storage.delete(stored_key)
        if preview_key:
            storage.delete(preview_key)
        raise
    await db.refresh(duplicate)
    return duplicate


async def delete_staged(db: AsyncSession, user: User, file: StoredFile) -> None:
    if file.user_id != user.id:
        raise FileError("Файл принадлежит другому пользователю", 403)
    if file.order_id is not None:
        raise FileError("Файл уже прикреплён к заказу", 409)
    storage.delete(file.stored_key)
    if file.preview_key:
        storage.delete(file.preview_key)
    await db.delete(file)
    await db.commit()


def content_type(ext: str) -> str:
    return {
        ".stl": "model/stl",
        ".obj": "text/plain; charset=utf-8",
        ".3mf": "model/3mf",
    }.get(ext, "application/octet-stream")
