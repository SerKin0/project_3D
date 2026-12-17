"""HTTP-контроллер файлов."""

from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.connection import get_db
from app.deps import get_current_user
from app.modules.files import service
from app.modules.files.models import FileOut
from app.modules.files.orm import StoredFile
from app.modules.users.orm import User
from app.services.storage import THUMBNAIL_MAX_BYTES, storage

router = APIRouter(prefix="/files", tags=["files"])


@router.post("", response_model=FileOut, status_code=201)
async def upload_file(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FileOut:
    try:
        record = await service.save_upload(db, user, file)
    except service.FileError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return FileOut.model_validate(record)


@router.get("/staged", response_model=list[FileOut])
async def list_staged(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> list[FileOut]:
    records = await service.staged_files(db, user.id)
    return [FileOut.model_validate(record) for record in records]


@router.get("/{file_id}", response_model=FileOut)
async def get_file_meta(
    file_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> FileOut:
    record = await service.get_file(db, file_id)
    if record is None or not service.can_view(record, user):
        raise HTTPException(status_code=404, detail="Файл не найден")
    return FileOut.model_validate(record)


@router.get("/{file_id}/content")
async def download_file(
    file_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    record = await service.get_file(db, file_id)
    if record is None or not service.can_view(record, user):
        raise HTTPException(status_code=404, detail="Файл не найден")

    path: Path = storage.path(record.stored_key)
    if not path.exists():
        raise HTTPException(status_code=410, detail="Файл потерян в хранилище")

    filename = quote(record.orig_filename)
    return FileResponse(
        path,
        media_type=service.content_type(record.ext),
        headers={"Content-Disposition": f"inline; filename*=UTF-8''{filename}"},
    )


@router.get("/{file_id}/preview")
async def get_preview(
    file_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    record = await service.get_file(db, file_id)
    if record is None or not service.can_view_preview(record, user):
        raise HTTPException(status_code=404, detail="Файл не найден")
    if not record.preview_key:
        raise HTTPException(status_code=404, detail="Превью ещё не сгенерировано")

    path: Path = storage.path(record.preview_key)
    if not path.exists():
        raise HTTPException(status_code=410, detail="Превью потеряно в хранилище")

    return FileResponse(
        path,
        media_type="image/png",
        headers={"Cache-Control": "private, max-age=86400"},
    )


@router.post("/{file_id}/duplicate", response_model=FileOut, status_code=201)
async def duplicate_file(
    file_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> FileOut:
    record = await service.get_file(db, file_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Файл не найден")
    try:
        duplicate = await service.duplicate_file(db, user, record)
    except service.FileError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return FileOut.model_validate(duplicate)


@router.post("/{file_id}/preview", response_model=FileOut)
async def upload_preview(
    file_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FileOut:
    record: StoredFile | None = await service.get_file(db, file_id)
    if record is None or (record.user_id != user.id and not user.is_admin):
        raise HTTPException(status_code=404, detail="Файл не найден")

    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > THUMBNAIL_MAX_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Превью больше {THUMBNAIL_MAX_BYTES // 1024} КБ",
        )

    data = await request.body()
    try:
        record = await service.save_preview(db, user, record, data)
    except service.FileError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return FileOut.model_validate(record)


@router.delete("/{file_id}", status_code=204)
async def delete_file(
    file_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> Response:
    record: StoredFile | None = await service.get_file(db, file_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Файл не найден")
    try:
        await service.delete_staged(db, user, record)
    except service.FileError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return Response(status_code=204)
