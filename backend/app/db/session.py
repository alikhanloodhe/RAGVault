import asyncio
import logging
from collections.abc import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import settings

logger = logging.getLogger(__name__)

engine: AsyncEngine = create_async_engine(settings.SQLALCHEMY_DATABASE_URI, echo=False)
_sessionmaker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def init_db() -> None:
    """Verifies the database is reachable, then applies pending Alembic migrations."""
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        logger.info("Database connected", extra={"backend": "postgresql"})
    except Exception as e:
        raise RuntimeError("PostgreSQL database is required and could not be reached") from e

    from app.db.migrations import run_migrations

    # Alembic's command API is synchronous and starts its own event loop in env.py
    await asyncio.to_thread(run_migrations)


def get_engine() -> AsyncEngine:
    """Returns the application's async database engine."""
    return engine


def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    """Returns the session factory, for code that runs outside a request (e.g. background jobs)."""
    return _sessionmaker


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a database session for one request."""
    async with _sessionmaker() as session:
        yield session
