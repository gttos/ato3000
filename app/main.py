from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import router as workflow_runs_router
from app.infrastructure.config import settings
from app.infrastructure.logging import setup_logging


from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import structlog

logger = structlog.get_logger("api")

@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    yield

app = FastAPI(title="Ato3000 Workflow API", lifespan=lifespan)

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception("unhandled_api_error", path=request.url.path, method=request.method)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )

app.include_router(workflow_runs_router)

@app.get("/health")
async def health_check():
    return {"status": "ok", "environment": settings.environment}
