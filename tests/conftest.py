import asyncio
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.adapters.db.models import Base
from app.adapters.fake.fake_llm_gateway import FakeLLMGateway
from app.api.routes import get_llm_gateway
from app.infrastructure.config import settings
from app.infrastructure.db import get_db_session
from app.main import app

# Test database URL (uses ato3000_test DB setup in Docker)
TEST_DATABASE_URL = settings.database_url.replace("/ato3000", "/ato3000_test")

engine = create_async_engine(TEST_DATABASE_URL, echo=False, poolclass=NullPool)
TestingSessionLocal = async_sessionmaker(
    autocommit=False, autoflush=False, bind=engine, class_=AsyncSession
)


@pytest.fixture(scope="session")
def event_loop():
    """Create a session-scoped event loop to prevent 'loop closed' errors during teardown."""
    policy = asyncio.get_event_loop_policy()
    loop = policy.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="session", autouse=True)
async def init_db():
    """Create test database if not exists and create tables."""
    # Connect to default database to create the test database
    temp_engine = create_async_engine(
        settings.database_url, isolation_level="AUTOCOMMIT"
    )
    async with temp_engine.connect() as conn:
        try:
            await conn.execute(text("CREATE DATABASE ato3000_test"))
        except Exception:
            # Ignore if database already exists
            pass
    await temp_engine.dispose()

    # Now create tables on the test database
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def testing_session_local() -> AsyncGenerator[
    async_sessionmaker[AsyncSession], None
]:
    """Function-scoped session maker to avoid event loop conflicts in async tests."""
    test_engine = create_async_engine(TEST_DATABASE_URL, echo=False, poolclass=NullPool)
    local_sessionmaker = async_sessionmaker(
        autocommit=False, autoflush=False, bind=test_engine, class_=AsyncSession
    )
    yield local_sessionmaker
    await test_engine.dispose()


@pytest_asyncio.fixture
async def db_session(testing_session_local) -> AsyncGenerator[AsyncSession, None]:
    """Test session with clean state."""
    from sqlalchemy import delete

    from app.adapters.db.models import (
        CustomerModel,
        WorkflowEventModel,
        WorkflowJobModel,
        WorkflowRunModel,
    )

    async with testing_session_local() as session:
        await session.execute(delete(WorkflowEventModel))
        await session.execute(delete(WorkflowRunModel))
        await session.execute(delete(WorkflowJobModel))
        await session.execute(delete(CustomerModel))
        await session.commit()

    async with testing_session_local() as session:
        yield session
        try:
            await session.rollback()
        except Exception:
            pass


@pytest_asyncio.fixture
async def test_client(
    db_session: AsyncSession, testing_session_local
) -> AsyncGenerator[AsyncClient, None]:
    """Test client with mocked dependencies."""

    async def override_get_db():
        async with testing_session_local() as session:
            yield session

    def override_get_llm():
        return FakeLLMGateway()

    app.dependency_overrides[get_db_session] = override_get_db
    app.dependency_overrides[get_llm_gateway] = override_get_llm

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client

    app.dependency_overrides.clear()
