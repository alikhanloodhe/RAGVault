"""Applies Alembic migrations at startup.

Databases created before Alembic was introduced already contain the baseline
tables but no alembic_version table. Those are stamped at the baseline
revision (no DDL runs) and then upgraded normally.
"""

import asyncio
import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, pool
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import settings

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parents[2]
BASELINE_REVISION = "0001"
BASELINE_TABLES = {"user", "userdocument"}


def _alembic_config() -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.attributes["configured_by_app"] = True
    return config


async def _existing_tables() -> set[str]:
    # Separate short-lived engine: this runs in a worker thread with its own event loop.
    engine = create_async_engine(settings.SQLALCHEMY_DATABASE_URI, poolclass=pool.NullPool)
    try:
        async with engine.connect() as conn:
            return set(await conn.run_sync(lambda sync_conn: inspect(sync_conn).get_table_names()))
    finally:
        await engine.dispose()


def run_migrations() -> None:
    """Stamps pre-Alembic databases at the baseline, then upgrades to the latest revision."""
    config = _alembic_config()
    tables = asyncio.run(_existing_tables())

    if "alembic_version" not in tables and BASELINE_TABLES <= tables:
        logger.info(
            "Existing schema without migration history; stamping baseline", extra={"revision": BASELINE_REVISION}
        )
        command.stamp(config, BASELINE_REVISION)

    command.upgrade(config, "head")
    logger.info("Database migrations applied")
