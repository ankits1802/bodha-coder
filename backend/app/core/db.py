from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings, get_settings
from app.core.database_tls import tls_connect_args


def build_engine(settings: Settings) -> AsyncEngine:
    return create_async_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
        pool_timeout=settings.database_pool_timeout_seconds,
        connect_args=tls_connect_args(settings),
    )


engine = build_engine(get_settings())
SessionFactory = async_sessionmaker(engine, expire_on_commit=False)
UNBOUND = "a job lock needs a session bound to an engine"
SIDE_UNBOUND = "a side session needs a session bound to an engine"
DEADLOCK, SERIALIZATION_FAILURE, LOCK_NOT_AVAILABLE = "40P01", "40001", "55P03"
LOCK_CONFLICTS = (DEADLOCK, SERIALIZATION_FAILURE, LOCK_NOT_AVAILABLE)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionFactory() as session:
        yield session


def violated_constraint(error: IntegrityError) -> str | None:
    driver_error = getattr(error.orig, "orig", None)
    return getattr(driver_error, "constraint_name", None)


def is_lock_conflict(error: DBAPIError) -> bool:
    return getattr(error.orig, "sqlstate", None) in LOCK_CONFLICTS


async def hold_transaction_lock(db: AsyncSession, name: str) -> None:
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(name, 0))))


def side_session(db: AsyncSession) -> AsyncSession:
    return AsyncSession(_engine_of(db, SIDE_UNBOUND), expire_on_commit=False)


@asynccontextmanager
async def exclusive_job(db: AsyncSession, name: str) -> AsyncIterator[bool]:
    async with _engine_of(db, UNBOUND).connect() as guard:
        yield bool(await guard.scalar(select(func.pg_try_advisory_xact_lock(func.hashtextextended(name, 0)))))


def _engine_of(db: AsyncSession, unbound: str) -> AsyncEngine:
    bound = db.bind
    if not isinstance(bound, AsyncEngine):
        raise RuntimeError(unbound)
    return bound
