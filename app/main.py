"""FastAPI 应用入口。

启动： uvicorn app.main:app --reload
文档： http://127.0.0.1:8000/docs
"""
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.agent import router as agent_router
from app.api.v1.ai import router as ai_router
from app.api.v1.business import router as business_router
from app.api.v1.case import router as case_router
from app.api.v1.engine import router as engine_router
from app.api.v1.environment import router as environment_router
from app.api.v1.feishu import router as feishu_router
from app.api.v1.mcp import router as mcp_router
from app.api.v1.script import router as script_router
from app.api.v1.snapshot import router as snapshot_router
from app.api.v1.task import router as task_router
from app.api.v1.tools import router as tools_router
from app.core.config import settings
from app.schemas.common import fail, ok


def create_app() -> FastAPI:
    application = FastAPI(title=settings.APP_NAME, version="0.1.0", debug=settings.DEBUG)

    # ---- 统一异常返回格式 {code,msg,data} ----
    @application.exception_handler(StarletteHTTPException)
    async def _http_exception_handler(_request: Request, exc: StarletteHTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content=jsonable_encoder(fail(str(exc.detail), code=exc.status_code)),
        )

    @application.exception_handler(RequestValidationError)
    async def _validation_exception_handler(_request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content=jsonable_encoder(fail("参数校验失败", code=422, data=exc.errors())),
        )

    # ---- 系统 ----
    @application.get("/health", tags=["system"], summary="健康检查")
    def health():
        return ok({"status": "up"})

    # ---- 业务路由 ----
    application.include_router(environment_router, prefix="/api/v1")
    application.include_router(snapshot_router, prefix="/api/v1")
    application.include_router(business_router, prefix="/api/v1")
    application.include_router(case_router, prefix="/api/v1")
    application.include_router(ai_router, prefix="/api/v1")
    application.include_router(feishu_router, prefix="/api/v1")
    application.include_router(script_router, prefix="/api/v1")
    application.include_router(task_router, prefix="/api/v1")
    application.include_router(engine_router, prefix="/api/v1")
    application.include_router(tools_router, prefix="/api/v1")
    application.include_router(mcp_router, prefix="/api/v1")
    application.include_router(agent_router, prefix="/api/v1")
    return application


app = create_app()
