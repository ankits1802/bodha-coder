import importlib.util
from pathlib import Path

import pytest

from app.models import Base
from app.models.upload_runs import BATCH_NAME_LENGTH, RUN_CHANNEL_LENGTH, RUN_CHANNELS, SYSTEM_RUN_DAY

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = VERSIONS / "0050_batch_names.py"
PURGE_BODY = (
    "BEGIN\n"
    "    'DELETE FROM notes WHERE practice_id = $1',\n"
    "    'DELETE FROM audit_projects WHERE practice_id = $1',\n"
    "    'DELETE FROM batches WHERE practice_id = $1',\n"
    "    'DELETE FROM users WHERE id = ANY($2)'\n"
    "END"
)


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0050", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _index(name: str):
    [index] = [item for item in Base.metadata.tables["upload_runs"].indexes if item.name == name]
    return index


def test_0050_follows_0049_and_its_table_is_the_model():
    module = _migration()
    table = Base.metadata.tables[module.RUNS]
    assert (module.revision, module.down_revision) == ("0050", "0049")
    assert set(table.columns.keys()) == set(module.WRITTEN_ONCE) | set(module.UPDATES)
    assert module.UPDATES == ("name",)
    assert (module.CHANNELS, module.NAME_LENGTH, module.CHANNEL_LENGTH) == (RUN_CHANNELS, 80, RUN_CHANNEL_LENGTH)
    assert table.columns["name"].type.length == BATCH_NAME_LENGTH == 80
    assert [table.columns[name].nullable for name in ("created_by", "project_id", "day", "name")] == [True] * 4


def test_one_system_run_a_day_is_unique_and_runs_are_listed_by_practice_and_time():
    module = _migration()
    daily = _index(module.ONE_SYSTEM_RUN_A_DAY)
    assert daily.unique
    assert [column.name for column in daily.columns] == ["practice_id", "channel", "day"]
    assert str(daily.dialect_options["postgresql"]["where"]) == module.SYSTEM_RUN_DAY == SYSTEM_RUN_DAY
    by_time = _index(module.BY_PRACTICE_AND_TIME)
    assert [column.name for column in by_time.columns] == ["practice_id", "created_at"]


def test_the_backfill_keeps_one_run_per_upload_run_of_regular_uploads_only():
    module = _migration()
    assert "DISTINCT ON (b.upload_run)" in module.BACKFILL
    assert "b.upload_run IS NOT NULL AND b.source = 'upload'" in module.BACKFILL
    assert module.BACKFILL.endswith("ORDER BY b.upload_run, b.created_at, b.id")


def test_the_runs_are_stamped_written_once_and_never_deleted_or_truncated():
    module = _migration()
    assert module.TRIGGERS == ("bodha_stamp", "bodha_no_delete", "bodha_write_once", "bodha_no_truncate")
    assert "name" not in module.WRITTEN_ONCE
    assert module.LOCK_TIMEOUT == "SET LOCAL lock_timeout = '30s'"


def test_the_purge_removes_runs_after_notes_and_before_projects_and_users():
    module = _migration()
    body = module.purge_with_runs(PURGE_BODY)
    runs = body.index("DELETE FROM upload_runs WHERE practice_id = $1")
    assert body.index("DELETE FROM notes") < runs < body.index("DELETE FROM audit_projects")
    assert runs < body.index("DELETE FROM users")
    assert module.purge_without_runs(body) == PURGE_BODY
    with pytest.raises(RuntimeError):
        module.purge_with_runs(body)
    with pytest.raises(RuntimeError):
        module.purge_without_runs(PURGE_BODY)
