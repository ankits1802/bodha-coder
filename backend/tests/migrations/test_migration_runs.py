import asyncio
import shutil
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.util import CommandError
from sqlalchemy import make_url, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

ALEMBIC = Path(__file__).resolve().parents[2] / "alembic"
SUGGESTION_INDEX = ALEMBIC / "versions" / "0058_suggestion_kind_index.py"
PROBE_DATABASE = "bodha_migration_probe"
DROP_PROBE = f"DROP DATABASE IF EXISTS {PROBE_DATABASE} WITH (FORCE)"
CREATE_PROBE = f"CREATE DATABASE {PROBE_DATABASE}"
HOLD_MIGRATION_LOCK = "SELECT pg_advisory_lock(hashtextextended('migrations', 0))"
VERSION = "SELECT version_num FROM alembic_version"
KIND_INDEX = (
    "SELECT indisvalid, indisunique, indnkeyatts, indnatts FROM pg_index "
    "WHERE indexrelid = to_regclass('ix_suggestions_analysis_kind')"
)
SUGGESTIONS = (
    "CREATE TABLE IF NOT EXISTS suggestions "
    "(id integer PRIMARY KEY, analysis_id text, kind text, code_before text, code_after text, action text)"
)
TWO_ROWS_OF_ONE_ANALYSIS = "INSERT INTO suggestions (id, analysis_id) VALUES (1, 'a'), (2, 'a')"
FAILING_UNIQUE_BUILD = "CREATE UNIQUE INDEX CONCURRENTLY ix_suggestions_analysis_kind ON suggestions (analysis_id)"
NOTHING_MIGRATED = "SELECT to_regclass('alembic_version') IS NULL, to_regclass('suggestions') IS NULL"
BEFORE_0058 = f'''from alembic import op

revision = "0057"
down_revision = None


def upgrade():
    op.execute("{SUGGESTIONS}")


def downgrade():
    op.execute("DROP TABLE suggestions")
'''
AFTER_0058 = """from alembic import op

revision = "after_0058"
down_revision = "0058"


def upgrade():
    op.execute("CREATE TABLE after_0058 (id integer)")


def downgrade():
    op.execute("DROP TABLE after_0058")
"""
FAILING = """from alembic import op

revision = "failing"
down_revision = "after_0058"


def upgrade():
    op.execute("CREATE TABLE failing (id integer)")
    raise RuntimeError("the probe migration failed")


def downgrade():
    pass
"""
PROBE_FAILED = "the probe migration failed"
LOCK_HELD = "another migration run holds the migration lock; this run changed nothing"


def _config(directory: Path, *revisions: str) -> Config:
    shutil.copy(SUGGESTION_INDEX, directory / SUGGESTION_INDEX.name)
    for number, source in enumerate(revisions):
        (directory / f"probe_{number}.py").write_text(source, encoding="utf-8")
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC))
    config.set_main_option("path_separator", "os")
    config.set_main_option("version_locations", str(directory))
    return config


async def _execute(url: str, *statements: str) -> None:
    engine = create_async_engine(url, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    async with engine.connect() as connection:
        for statement in statements:
            await connection.execute(text(statement))
    await engine.dispose()


async def _rows(url: str, statement: str) -> list[tuple]:
    engine = create_async_engine(url, poolclass=NullPool)
    async with engine.connect() as connection:
        rows = [tuple(row) for row in (await connection.execute(text(statement))).all()]
    await engine.dispose()
    return rows


async def _upgrade(config: Config) -> None:
    await asyncio.to_thread(command.upgrade, config, "head")


@pytest.fixture
async def probe(monkeypatch) -> AsyncIterator[str]:
    settings = get_settings()
    home = settings.migration_url
    url = make_url(home).set(database=PROBE_DATABASE).render_as_string(hide_password=False)
    await _execute(home, DROP_PROBE, CREATE_PROBE)
    monkeypatch.setattr(settings, "migration_database_url", url)
    yield url
    await _execute(home, DROP_PROBE)


async def test_a_failed_migration_leaves_the_version_at_the_last_migration_that_committed(probe, tmp_path):
    config = _config(tmp_path, BEFORE_0058, AFTER_0058, FAILING)

    with pytest.raises(RuntimeError, match=PROBE_FAILED):
        await _upgrade(config)

    assert await _rows(probe, VERSION) == [("after_0058",)]
    assert await _rows(probe, "SELECT to_regclass('after_0058') IS NULL, to_regclass('failing') IS NULL") == [
        (False, True)
    ]
    assert await _rows(probe, KIND_INDEX) == [(True, False, 2, 5)]


async def test_0058_drops_the_invalid_index_a_failed_build_left_and_builds_it_again(probe, tmp_path):
    await _execute(probe, SUGGESTIONS, TWO_ROWS_OF_ONE_ANALYSIS)
    with pytest.raises(IntegrityError):
        await _execute(probe, FAILING_UNIQUE_BUILD)
    assert await _rows(probe, KIND_INDEX) == [(False, True, 1, 1)]

    await _upgrade(_config(tmp_path, BEFORE_0058))

    assert await _rows(probe, KIND_INDEX) == [(True, False, 2, 5)]
    assert await _rows(probe, VERSION) == [("0058",)]


async def test_a_second_run_stops_at_once_while_another_holds_the_migration_lock(probe, tmp_path):
    config = _config(tmp_path, BEFORE_0058)
    engine = create_async_engine(probe, poolclass=NullPool)
    async with engine.connect() as holder:
        await holder.execute(text(HOLD_MIGRATION_LOCK))
        await holder.commit()
        with pytest.raises(CommandError, match=LOCK_HELD):
            await _upgrade(config)
        assert await _rows(probe, NOTHING_MIGRATED) == [(True, True)]
    await engine.dispose()

    await _upgrade(config)

    assert await _rows(probe, VERSION) == [("0058",)]
