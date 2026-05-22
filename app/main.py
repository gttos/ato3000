from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import router as workflow_runs_router
from app.infrastructure.config import settings
from app.infrastructure.logging import setup_logging


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    # Startup: (Ready for DB schema initialization in future phases)
    yield
    # Shutdown: (Ready for cleanup in future phases)


app = FastAPI(title="Ato3000 Workflow API", lifespan=lifespan)

app.include_router(workflow_runs_router)


@app.get("/health")
async def health_check():
    return {"status": "ok", "environment": settings.environment}
