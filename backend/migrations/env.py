import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine
from sqlmodel import SQLModel

import app.models.models  # noqa: F401  (registers tables on SQLModel.metadata)
from app.core.config import settings

config = context.config

# When the app runs migrations it keeps its own logging setup.
if config.config_file_name is not None and not config.attributes.get("configured_by_app"):
    fileConfig(config.config_file_name)

target_metadata = SQLModel.metadata
DATABASE_URL = settings.SQLALCHEMY_DATABASE_URI


def run_migrations_offline() -> None:
    """Emits SQL to stdout instead of connecting (alembic upgrade head --sql)."""
    context.configure(
        url=DATABASE_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    connectable = create_async_engine(DATABASE_URL, poolclass=pool.NullPool)
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
