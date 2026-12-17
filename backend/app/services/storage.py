"""Локальное файловое хранилище.

Файлы лежат в UPLOAD_DIR в виде YYYY/MM/<uuid><ext>, наружу отдаются
только через авторизованный endpoint /api/files/{id}/content.
Ключ никогда не приходит от клиента — только из БД.
"""

import hashlib
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import UploadFile

from app.config import settings

ALLOWED_EXTENSIONS = {".stl", ".obj", ".3mf"}
# Превью моделей — готовые PNG-скриншоты, их отдаёт отдельный endpoint.
KEY_RE = re.compile(r"^\d{4}/\d{2}/[0-9a-f]{32}\.(stl|obj|3mf|png)$")
CHUNK_SIZE = 1024 * 1024
THUMBNAIL_MAX_BYTES = 256 * 1024


class StorageError(Exception):
    pass


class FileTooLarge(StorageError):
    pass


class EmptyFile(StorageError):
    pass


class InvalidFileKey(StorageError):
    pass


class LocalStorage:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _new_key(self, ext: str) -> str:
        now = datetime.now(timezone.utc)
        return f"{now:%Y/%m}/{uuid.uuid4().hex}{ext}"

    def validate_key(self, key: str) -> str:
        if not KEY_RE.match(key):
            raise InvalidFileKey(f"Некорректный ключ файла: {key!r}")
        return key

    def path(self, key: str) -> Path:
        self.validate_key(key)
        path = (self.root / key).resolve()
        if self.root not in path.parents:
            raise InvalidFileKey("Путь выходит за пределы хранилища")
        return path

    async def save_upload(self, upload: UploadFile, ext: str) -> tuple[str, int, str]:
        if ext not in ALLOWED_EXTENSIONS:
            raise StorageError(f"Формат {ext} не поддерживается")
        key = self._new_key(ext)
        target = self.path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = target.with_name(target.name + ".part")
        digest = hashlib.sha256()
        size = 0
        try:
            with tmp_path.open("wb") as handle:
                while True:
                    chunk = await upload.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > settings.max_upload_bytes:
                        raise FileTooLarge(
                            f"Файл больше {settings.max_upload_mb} МБ. Уменьшите модель или напишите администратору"
                        )
                    digest.update(chunk)
                    handle.write(chunk)
            if size == 0:
                raise EmptyFile("Файл пустой")
            tmp_path.replace(target)
        except BaseException:
            tmp_path.unlink(missing_ok=True)
            raise
        return key, size, digest.hexdigest()

    def save_bytes(self, data: bytes, ext: str) -> tuple[str, int, str]:
        if len(data) > settings.max_upload_bytes:
            raise FileTooLarge(f"Файл больше {settings.max_upload_mb} МБ")
        if not data:
            raise EmptyFile("Файл пустой")
        key = self._new_key(ext)
        target = self.path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = target.with_name(target.name + ".part")
        digest = hashlib.sha256(data).hexdigest()
        try:
            tmp_path.write_bytes(data)
            tmp_path.replace(target)
        except BaseException:
            tmp_path.unlink(missing_ok=True)
            raise
        return key, len(data), digest

    def save_preview(self, data: bytes) -> str:
        """Сохранить PNG-превью модели и вернуть его ключ."""
        if not data:
            raise EmptyFile("Превью пустое")
        if len(data) > THUMBNAIL_MAX_BYTES:
            raise StorageError(f"Превью больше {THUMBNAIL_MAX_BYTES // 1024} КБ")
        key = self._new_key(".png")
        target = self.path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = target.with_name(target.name + ".part")
        try:
            tmp_path.write_bytes(data)
            tmp_path.replace(target)
        except BaseException:
            tmp_path.unlink(missing_ok=True)
            raise
        return key

    def copy_file(self, key: str) -> str:
        """Скопировать существующий файл под новым ключом."""
        source = self.path(key)
        if not source.exists():
            raise StorageError("Файл потерян в хранилище")
        new_key = self._new_key(source.suffix.lower())
        target = self.path(new_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = target.with_name(target.name + ".part")
        try:
            shutil.copyfile(source, tmp_path)
            tmp_path.replace(target)
        except BaseException:
            tmp_path.unlink(missing_ok=True)
            raise
        return new_key

    def delete(self, key: str) -> None:
        try:
            self.path(key).unlink(missing_ok=True)
        except InvalidFileKey:
            return

    def exists(self, key: str) -> bool:
        return self.path(key).exists()


storage = LocalStorage(settings.upload_dir)
