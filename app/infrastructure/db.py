from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.infrastructure.config import settings

# Create async engine for the application
engine = create_async_engine(settings.database_url, echo=False)

# Create an async session factory
async_session_maker = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)


async def get_db_session():
    """Dependency to get an async DB session."""
    async with async_session_maker() as session:
        yield session
