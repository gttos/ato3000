import pytest
from app.infrastructure.config import settings

@pytest.fixture(autouse=True)
def override_settings():
    # Override settings for tests to point to the ato3000_test database
    settings.database_url = "postgresql+asyncpg://postgres:postgres@db:5432/ato3000_test"
    settings.checkpoint_db_url = "postgresql://postgres:postgres@db:5432/ato3000_test"

    # Normally we would yield and handle drop/create table operations
    # but for phase 0 we just override the URL
    yield
