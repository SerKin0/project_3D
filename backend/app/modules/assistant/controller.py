"""HTTP-контроллер ИИ-помощника."""

from fastapi import APIRouter, HTTPException

from app.deps import CurrentUser
from app.modules.assistant import service
from app.modules.assistant.models import SuggestIn, SuggestOut

router = APIRouter(prefix="/assistant", tags=["assistant"])


@router.post("/suggest", response_model=SuggestOut)
async def suggest_fields(payload: SuggestIn, user: CurrentUser) -> SuggestOut:
    try:
        result = await service.suggest(payload.message, payload.files)
    except service.AssistantError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return SuggestOut(**result)
