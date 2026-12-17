"""Точка входа FastAPI: собирает модули и RPC-диспетчер."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy import text

from app.config import settings
from app.db.connection import engine
from app.db.init_db import init_db
from app.deps import CurrentUser
from app.models import RpcBatchRequest, RpcRequest
from app.modules.admin.controller import router as admin_router
from app.modules.auth.controller import router as auth_router
from app.modules.files.controller import router as files_router
from app.modules.materials.controller import router as materials_router
from app.modules.orders.controller import router as orders_router
from app.modules.printers.controller import router as printers_router
from app.modules.spools.controller import router as spools_router
from app.modules.spools.controller import workshop_router as workshop_spools_router
from app.modules.users.controller import modelers_router
from app.modules.users.controller import router as users_router
from app.modules.workshop.controller import router as workshop_router
from app.rpc import dispatcher
from app.security import csrf

_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
    await init_db()
    yield
    await engine.dispose()


def create_app() -> FastAPI:
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Заявки на 3D-печать и моделирование для ННГУ: файлы, расчёт, очередь, привилегии.",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )

    @application.middleware("http")
    async def security_middleware(request: Request, call_next):
        path = request.url.path
        is_api = path.startswith("/api")
        token = csrf.current_token(request)
        if is_api and request.method.upper() in _UNSAFE_METHODS:
            if not csrf.request_matches(request):
                return JSONResponse(
                    status_code=403,
                    content={"detail": "CSRF-токен отсутствует или неверен"},
                )
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        if is_api:
            response.headers.setdefault("Cache-Control", "no-store")
        if settings.cookie_secure:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        if token is None:
            csrf.set_csrf_cookie(response)
        return response

    # CORS добавляется последним, чтобы быть внешним слоем и добавлять
    # заголовки даже к ответам CSRF-мидлвари.
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
    )

    api = APIRouter(prefix="/api")
    api.include_router(auth_router)
    api.include_router(users_router)
    api.include_router(modelers_router)
    api.include_router(files_router)
    api.include_router(orders_router)
    api.include_router(printers_router)
    api.include_router(materials_router)
    api.include_router(spools_router)
    api.include_router(workshop_router)
    api.include_router(workshop_spools_router)
    api.include_router(admin_router)
    application.include_router(api)

    @application.get("/api/health", tags=["service"])
    async def health() -> dict:
        try:
            async with engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
        except Exception as error:  # noqa: BLE001
            raise HTTPException(status_code=503, detail="База данных недоступна") from error
        return {"status": "ok", "version": settings.app_version}

    @application.get("/api/rpc/methods", tags=["rpc"])
    async def rpc_methods(user: CurrentUser) -> dict:
        from app.rpc import registry

        return {"methods": registry.names()}

    @application.post("/api/rpc", tags=["rpc"])
    async def rpc_endpoint(request: Request, user: CurrentUser):
        body = await request.json()
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="Ожидается JSON-объект")

        if "calls" in body:
            try:
                batch = RpcBatchRequest.model_validate(body)
            except ValidationError as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
            results = []
            for call in batch.calls:
                try:
                    result = await dispatcher.dispatch(call.method, call.params)
                    results.append({"id": call.id, "result": result})
                except dispatcher.RpcError as error:
                    results.append(
                        {"id": call.id, "error": {"code": error.code, "message": error.message}}
                    )
            return {"results": results}

        try:
            payload = RpcRequest.model_validate(body)
        except ValidationError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        try:
            result = await dispatcher.dispatch(payload.method, payload.params)
        except dispatcher.RpcError as error:
            return JSONResponse(
                status_code=400,
                content={"error": {"code": error.code, "message": error.message}},
            )
        return {"result": result}

    @application.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, error: RequestValidationError):
        first = error.errors()[0] if error.errors() else {}
        location = ".".join(str(part) for part in first.get("loc", []) if part != "body")
        message = str(first.get("msg", "Некорректные данные"))
        # Pydantic добавляет этот префикс к сообщениям field_validator.
        message = message.removeprefix("Value error, ")
        detail = f"{location}: {message}" if location else message
        return JSONResponse(status_code=422, content={"detail": detail})

    @application.get("/", tags=["service"])
    async def root() -> dict:
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "docs": "/api/docs",
            "health": "/api/health",
        }

    return application


app = create_app()
