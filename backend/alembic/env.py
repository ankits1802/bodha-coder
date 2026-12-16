import asyncio

from alembic import context
from alembic.util import CommandError
from sqlalchemy import Connection, func, select
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.models import Base

MIGRATION_LOCK = "migrations"
LOCK_HELD = "another migration run holds the migration lock; this run changed nothing"


def run_with(connection: Connection) -> None:
    if not connection.scalar(select(func.pg_try_advisory_lock(func.hashtextextended(MIGRATION_LOCK, 0)))):
        raise CommandError(LOCK_HELD)
    connection.commit()
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        compare_type=True,
        transaction_per_migration=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_online() -> None:
    engine = create_async_engine(get_settings().migration_url, poolclass=NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(run_with)
    await engine.dispose()


asyncio.run(run_online())
