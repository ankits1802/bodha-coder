import importlib.util
from pathlib import Path

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = VERSIONS / "0041_upload_runs.py"


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0041", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _index(name: str):
    [index] = [item for item in Base.metadata.tables["batches"].indexes if item.name == name]
    return index


def test_0041_follows_0040_and_matches_the_batch_model():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0041", "0040")
    column = Base.metadata.tables["batches"].columns[module.RUN_COLUMN]
    assert (column.nullable, column.type.length) == (True, module.RUN_LENGTH) == (True, 36)
    assert [item.name for item in _index(module.BY_PRACTICE_AND_TIME).columns] == ["practice_id", "created_at"]
    by_run = _index(module.BY_RUN)
    assert [item.name for item in by_run.columns] == ["upload_run"]
    assert str(by_run.dialect_options["postgresql"]["where"]) == module.RUN_KNOWN == "upload_run IS NOT NULL"


def test_the_practice_and_time_index_replaces_the_practice_index_it_covers():
    module = _migration()
    names = {item.name for item in Base.metadata.tables["batches"].indexes}
    assert module.BY_PRACTICE not in names
    assert {module.BY_PRACTICE_AND_TIME, module.BY_RUN} <= names
    assert module.LOCK_TIMEOUT == "SET LOCAL lock_timeout = '30s'"
