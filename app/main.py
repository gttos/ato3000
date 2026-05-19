from contextlib import asynccontextmanager

from fastapi import FastAPI


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: (Ready for DB schema initialization in future phases)
    yield
    # Shutdown: (Ready for cleanup in future phases)

app = FastAPI(title="Ato3000 Workflow API", lifespan=lifespan)
