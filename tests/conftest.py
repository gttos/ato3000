import asyncio
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.db.models import Base
from app.adapters.fake.fake_llm_gateway import FakeLLMGateway
from app.api.routes import get_llm_gateway
from app.infrastructure.config import settings
from app.infrastructure.db import get_db_session
from app.main import app

# Test database URL (uses ato3000_test DB setup in Docker)
TEST_DATABASE_URL = settings.database_url.replace("/ato3000", "/ato3000_test")

engine = create_async_engine(TEST_DATABASE_URL, echo=False)
TestingSessionLocal = async_sessionmaker(
    autocommit=False, autoflush=False, bind=engine, class_=AsyncSession
)


@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for each test case."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="session", autouse=True)
async def init_db():
    """Create tables for test database."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Test session with transaction rollback."""
    async with TestingSessionLocal() as session:
        yield session
        # No rollback here needed since we use isolated database per run
        # but to keep it clean:
        await session.rollback()


@pytest_asyncio.fixture
async def test_client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Test client with mocked dependencies."""

    async def override_get_db():
        yield db_session

    def override_get_llm():
        return FakeLLMGateway()

    app.dependency_overrides[get_db_session] = override_get_db
    app.dependency_overrides[get_llm_gateway] = override_get_llm

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client

    app.dependency_overrides.clear()
