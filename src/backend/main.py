"""
FastAPI 应用入口
新能源企业 AI 分析助手 - Multi-Agent 系统
"""
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.backend.core.api_errors import ApiError
from src.backend.core.auth import has_configured_api_keys, require_user, validate_auth_configuration
from src.backend.core.config import settings
from src.backend.api import financial as financial_api
from src.backend.api import macro as macro_api
from src.backend.api import research as research_api
from src.backend.routers import (
    analysis_v2 as analysis,
    data,
    history_v2 as history,
    settings as settings_router,
    upload_v2 as upload,
)

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    debug=settings.DEBUG,
    description="面向企业经营分析与决策支持的多 Agent 系统",
)

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=settings.CORS_METHODS,
    allow_headers=settings.CORS_HEADERS,
)

# 注册路由
protected_api = [Depends(require_user)]

app.include_router(analysis.router, prefix="/api/v1", dependencies=protected_api)
app.include_router(history.router, prefix="/api/v1", dependencies=protected_api)
app.include_router(settings_router.router, prefix="/api/v1", dependencies=protected_api)
app.include_router(upload.router, prefix="/api/v1", dependencies=protected_api)
app.include_router(data.router, prefix="/api/v1", dependencies=protected_api)
app.include_router(financial_api.router, dependencies=protected_api)
app.include_router(research_api.router, dependencies=protected_api)
app.include_router(macro_api.router, dependencies=protected_api)


@app.on_event("startup")
async def startup() -> None:
    validate_auth_configuration()
    await analysis.start_analysis_workers()
    await analysis.recover_analysis_tasks()
    await upload.start_upload_parse_workers()
    await upload.recover_upload_parse_tasks()


@app.on_event("shutdown")
async def shutdown() -> None:
    await analysis.stop_analysis_workers()
    await upload.stop_upload_parse_workers()


@app.exception_handler(ApiError)
async def handle_api_error(_: Request, exc: ApiError):
    return JSONResponse(status_code=exc.status_code, content=exc.payload)


@app.get("/")
async def root():
    """根路径"""
    return {
        "message": "欢迎使用新能源企业 AI 分析助手",
        "version": settings.APP_VERSION,
        "docs": "/docs",
    }


@app.get("/health")
async def health_check():
    """健康检查"""
    return {
        "status": "healthy",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "auth_required": settings.REQUIRE_API_KEY,
        "auth_configured": (not settings.REQUIRE_API_KEY) or has_configured_api_keys(),
        "analysis_worker_concurrency": settings.ANALYSIS_WORKER_CONCURRENCY,
        "upload_parse_worker_concurrency": settings.UPLOAD_PARSE_WORKER_CONCURRENCY,
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "src.backend.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
    )
