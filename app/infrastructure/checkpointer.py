import asyncio
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg_pool import AsyncConnectionPool

_checkpointers = {}

def create_checkpointer(checkpoint_url: str) -> AsyncPostgresSaver:
    """Create a persistent AsyncPostgresSaver for LangGraph checkpointing."""
    # Use kwargs={'autocommit': True} so psycopg connections default to autocommit.
    # This is required for migrations (e.g. CREATE INDEX CONCURRENTLY cannot run inside a transaction block).
    pool = AsyncConnectionPool(
        conninfo=checkpoint_url,
        max_size=10,
        kwargs={"autocommit": True}
    )
    saver = AsyncPostgresSaver(pool)
    return saver

def get_checkpointer(checkpoint_url: str) -> AsyncPostgresSaver:
    """Get or create a cached checkpointer singleton for the given database URL and event loop."""
    global _checkpointers
    try:
        loop = asyncio.get_running_loop()
        cache_key = (checkpoint_url, id(loop))
    except RuntimeError:
        cache_key = (checkpoint_url, None)

    if cache_key not in _checkpointers:
        _checkpointers[cache_key] = create_checkpointer(checkpoint_url)
    return _checkpointers[cache_key]
