"""HTTP-контроллер каталога материалов и импорта по ссылке."""

from fastapi import APIRouter, HTTPException

from app.deps import CurrentUser, DbSession
from app.modules.catalog import service
from app.modules.catalog.models import ExtractIn, ExtractOut, ImportIn
from app.modules.files.models import FileOut
from app.services import pricing

router = APIRouter(tags=["catalog"])


@router.get("/materials")
async def materials_catalog() -> dict:
    """Справочник материалов, цветов, качества и постобработки."""
    return pricing.catalog()


@router.post("/catalog/extract", response_model=ExtractOut)
async def extract_link(payload: ExtractIn, user: CurrentUser) -> ExtractOut:
    try:
        result = await service.extract(payload.url)
    except service.CatalogError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return ExtractOut(**result)


@router.post("/catalog/import", response_model=FileOut, status_code=201)
async def import_link(payload: ImportIn, user: CurrentUser, db: DbSession) -> FileOut:
    try:
        record = await service.import_file(
            db,
            user,
            url=payload.url,
            file_url=payload.file_url,
            filename=payload.filename,
        )
    except service.CatalogError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
    return FileOut.model_validate(record)
